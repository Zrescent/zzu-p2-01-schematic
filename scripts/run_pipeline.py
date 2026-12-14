#!/usr/bin/env python3
"""Pipeline entry point for the editable relationship schematic Skill.

Usage (evaluation environment paths):
  python scripts/run_pipeline.py --input /input --work /app/work --output /app/output
  python scripts/run_pipeline.py --input /input --work /app/work --output /app/output --edit /app/work/edits.json

The model (entity/relationship extraction) is produced by the Agent following
SKILL.md and written to <work>/model.json; this script does the deterministic
layout, rendering, export checks, provenance summary and result.json assembly.
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from common import load_json, save_json  # noqa: E402
import schematic  # noqa: E402
import chart  # noqa: E402
import render  # noqa: E402

RESULT_VERSION = "1.0"


def discover_input(input_dir):
    """Return (case_json_path, task_md_path, material_paths)."""
    root = Path(input_dir)
    case = root / "case.json"
    task = root / "task.md"
    materials = []
    if root.exists():
        for p in sorted(root.iterdir()):
            if p.name in ("case.json", "task.md", "result.json"):
                continue
            if p.is_file():
                materials.append(p)
    return (case if case.exists() else None,
            task if task.exists() else None,
            materials)


def read_case(case_path):
    if not case_path:
        return {}, {}
    try:
        data = load_json(case_path)
    except Exception as exc:  # noqa: BLE001
        return {"_case_read_error": str(exc)}, {}
    contract = data.get("output_contract", {})
    return data, contract


def read_text(path):
    try:
        return Path(path).read_text(encoding="utf-8-sig", errors="replace")
    except Exception:  # noqa: BLE001
        return ""


def file_inventory(paths):
    out = []
    for p in paths:
        p = Path(p)
        try:
            data = p.read_bytes()
            out.append({"name": p.name, "bytes": len(data),
                        "sha256": hashlib.sha256(data).hexdigest()[:16]})
        except Exception as exc:  # noqa: BLE001
            out.append({"name": p.name, "error": str(exc)})
    return out


def _compute_drawing(model, task_type, frozen=None):
    if task_type == "chart":
        return chart.chart_drawing(model)
    return schematic.layout_schematic(model, frozen=frozen)


def _render_drawing(drawing, output_dir, task_type, title, result, suffix=""):
    tag = "" if not suffix else f".{suffix}"
    svg_path = output_dir / f"{task_type}{tag}.svg"
    png_path = output_dir / f"{task_type}{tag}.png"
    pdf_path = output_dir / f"{task_type}{tag}.pdf"
    layout_path = output_dir / f"layout{tag}.json"
    render.write_svg(drawing, svg_path, title=title)
    render.render_png(drawing, png_path, dpi=300)
    render.render_pdf(drawing, pdf_path)
    svg_check = render.validate_svg(svg_path)
    if drawing.get("layout"):
        save_json(drawing["layout"], layout_path)
    key = "" if not suffix else f"_{suffix}"
    result["artifacts"][f"editable_svg{key}"] = str(svg_path)
    result["artifacts"][f"preview_png{key}"] = str(png_path)
    result["artifacts"][f"vector_pdf{key}"] = str(pdf_path)
    if drawing.get("layout"):
        result["artifacts"][f"layout{key}"] = str(layout_path)
    result[f"svg_valid{key}"] = svg_check
    return svg_path


def _run_checks(drawing, model, output_dir, suffix=""):
    checks = render.run_checks(drawing, model)
    name = "checks.json" if not suffix else f"checks.{suffix}.json"
    save_json(checks, output_dir / name)
    return checks, output_dir / name


def _provenance(model, output_dir, suffix=""):
    items = []
    for e in model.get("entities", []):
        items.append({"object": f"entity:{e['id']}", "label": e.get("label"),
                      "type": e.get("type"), "units": e.get("units"),
                      "source": e.get("source", [])})
    for r in model.get("relationships", []):
        items.append({"object": f"relation:{r['id']}",
                      "from": r.get("from"), "to": r.get("to"),
                      "kind": r.get("kind"), "effect": r.get("effect"),
                      "source": r.get("source", [])})
    for s in model.get("chart", {}).get("series", []):
        items.append({"object": f"series:{s.get('id')}", "label": s.get("label"),
                      "units": s.get("units"), "source": s.get("source", [])})
    name = "provenance.json" if not suffix else f"provenance.{suffix}.json"
    save_json(items, output_dir / name)
    return items, output_dir / name


def build_task(args):
    input_dir = Path(args.input)
    work_dir = Path(args.work)
    output_dir = Path(args.output)
    work_dir.mkdir(parents=True, exist_ok=True)
    output_dir.mkdir(parents=True, exist_ok=True)

    case_path, task_path, materials = discover_input(input_dir)
    case_data, contract = read_case(case_path)
    case_id = case_data.get("case_id", args.case_id or (case_path.stem if case_path else "unknown"))
    task_text = read_text(task_path) if task_path else ""

    result = {
        "case_id": case_id,
        "output_contract": contract,
        "version": RESULT_VERSION,
        "status": "running",
        "task_type": None,
        "artifacts": {},
        "sources": [],
        "uncertainty": [],
        "changes": [],
        "checks": None,
        "checks_summary": None,
        "limitations": [],
    }

    try:
        result["input_files"] = file_inventory([p for p in [case_path, task_path] + materials if p])

        model_path = Path(args.model) if args.model else (work_dir / "model.json")
        if not model_path.exists():
            scaffold = {
                "schema": schematic.SCHEMA,
                "task_type": "schematic",
                "title": "untitled",
                "entities": [],
                "relationships": [],
                "notes": ["fill this model following SKILL.md after reading the material"],
            }
            save_json(scaffold, model_path)
            result["status"] = "needs_extraction"
            result["limitations"].append(
                "model.json was empty; the Agent must complete entity/relationship extraction before re-running")
            save_json(result, output_dir / "result.json")
            return 0

        model = load_json(model_path)
        task_type = (model.get("task_type") or "schematic").lower()
        result["task_type"] = task_type
        title = model.get("title") or "schematic"

        edits_path = Path(args.edit) if args.edit else None
        if edits_path and edits_path.exists():
            edits = load_json(edits_path)
            if isinstance(edits, dict):
                edits = edits.get("edits", [])
            before = copy.deepcopy(model)
            after, edit_log = schematic.apply_edits(before, edits)
            result["changes"] = edit_log
            diff = chart.chart_diff(before, after) if task_type == "chart" else schematic.diff_models(before, after)

            save_json(before, output_dir / "model.before.json")
            save_json(after, output_dir / "model.after.json")
            save_json(diff, output_dir / "diff.json")
            result["artifacts"]["diff"] = str(output_dir / "diff.json")
            result["artifacts"]["model_before"] = str(output_dir / "model.before.json")
            result["artifacts"]["model_after"] = str(output_dir / "model.after.json")
            result["changes_summary"] = diff

            # Original (before) render, preserved for comparison.
            draw_b, warn_b = _compute_drawing(before, task_type)
            result["uncertainty"].extend(warn_b)
            _render_drawing(draw_b, output_dir, task_type, title, result, suffix="original")
            checks_b, cb_path = _run_checks(draw_b, before, output_dir, suffix="original")
            result["artifacts"]["checks_original"] = str(cb_path)
            prov_b, _ = _provenance(before, output_dir, suffix="original")

            # Edited (after) render as the main deliverable, reusing the original
            # layout so unchanged objects keep their exact position and size.
            frozen = draw_b.get("layout") if task_type == "schematic" else None
            draw_a, warn_a = _compute_drawing(after, task_type, frozen=frozen)
            result["uncertainty"].extend(warn_a)
            _render_drawing(draw_a, output_dir, task_type, title, result, suffix="")
            checks_a, ca_path = _run_checks(draw_a, after, output_dir, suffix="")
            result["checks"] = checks_a
            result["checks_summary"] = checks_a.get("summary")
            result["artifacts"]["checks"] = str(ca_path)
            prov_a, _ = _provenance(after, output_dir, suffix="")
            result["sources"] = prov_a

            ok_edits = sum(1 for c in edit_log if c.get("ok"))
            result["status"] = "success" if (ok_edits == len(edit_log) and checks_a["summary"]["fail"] == 0) else "partial"
            if ok_edits < len(edit_log):
                result["limitations"].append("some edit operations failed; see changes[]")
        else:
            drawing, warnings = _compute_drawing(model, task_type)
            result["uncertainty"].extend(warnings)
            _render_drawing(drawing, output_dir, task_type, title, result, suffix="")
            checks, cpath = _run_checks(drawing, model, output_dir, suffix="")
            result["checks"] = checks
            result["checks_summary"] = checks.get("summary")
            result["artifacts"]["checks"] = str(cpath)
            save_json(model, output_dir / "model.json")
            result["artifacts"]["model"] = str(output_dir / "model.json")
            prov, _ = _provenance(model, output_dir, suffix="")
            result["sources"] = prov
            result["status"] = "success" if checks["summary"]["fail"] == 0 else "partial"
    except Exception as exc:  # noqa: BLE001 - honest failure record
        result["status"] = "failed"
        result["limitations"].append(f"pipeline error: {type(exc).__name__}: {exc}")

    save_json(result, output_dir / "result.json")
    return 0 if result["status"] != "failed" else 1


def main(argv=None):
    ap = argparse.ArgumentParser(description="Editable relationship schematic pipeline")
    ap.add_argument("--input", default=os.environ.get("SKILL_INPUT", "/input"))
    ap.add_argument("--work", default=os.environ.get("SKILL_WORK", "/app/work"))
    ap.add_argument("--output", default=os.environ.get("SKILL_OUTPUT", "/app/output"))
    ap.add_argument("--model", default=None, help="path to model.json (default: <work>/model.json)")
    ap.add_argument("--edit", default=None, help="path to edits.json; triggers edit mode")
    ap.add_argument("--case-id", default=None)
    args = ap.parse_args(argv)
    return build_task(args)


if __name__ == "__main__":
    sys.exit(main())
