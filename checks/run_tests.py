#!/usr/bin/env python3
"""Self-tests for the editable-relationship-schematic Skill.

Runs three paths against clearly synthetic fixtures (never formal cases):
  1. normal: build a nested + branched schematic -> SVG/PNG/PDF + checks.
  2. edit:   change one label + one relation, verify only those objects change
             and unchanged entities keep their exact position/size.
  3. exception: missing model, invalid reference, bidirectional conflict.

Usage:  python checks/run_tests.py
Exit code 0 = all assertions passed.
"""
from __future__ import annotations

import argparse
import json
import sys
import tempfile
from pathlib import Path

SKILL_SCRIPTS = Path(__file__).resolve().parent.parent / "scripts"
sys.path.insert(0, str(SKILL_SCRIPTS))

import run_pipeline  # noqa: E402
import schematic  # noqa: E402
import chart  # noqa: E402


SYNTHETIC_MODEL = {
    "schema": "editable-relationship-schematic/1.0",
    "task_type": "schematic",
    "title": "synthetic signaling pathway (test fixture, not real data)",
    "entities": [
        {"id": "rec", "label": "Receptor", "type": "complex", "source": ["synthetic:fixture"]},
        {"id": "egfr", "label": "EGFR", "type": "protein", "parent": "rec", "group": "rtk", "source": ["synthetic:fixture"]},
        {"id": "cmet", "label": "c-MET", "type": "protein", "parent": "rec", "group": "rtk", "source": ["synthetic:fixture"]},
        {"id": "mek", "label": "MEK", "type": "protein", "source": ["synthetic:fixture"]},
        {"id": "erk", "label": "ERK", "type": "protein", "source": ["synthetic:fixture"]},
        {"id": "tf", "label": "Transcription complex", "type": "complex", "source": ["synthetic:fixture"]},
        {"id": "fos", "label": "c-FOS", "type": "protein", "parent": "tf", "group": "tf_members", "source": ["synthetic:fixture"]},
        {"id": "jun", "label": "c-JUN", "type": "protein", "parent": "tf", "group": "tf_members", "source": ["synthetic:fixture"]},
        {"id": "apop", "label": "Apoptosis", "type": "process", "source": ["synthetic:fixture"]},
        {"id": "t0", "label": "T0 (stimulus)", "type": "measurement", "units": "min", "value": 0, "source": ["synthetic:fixture"]},
        {"id": "t1", "label": "T1", "type": "measurement", "units": "min", "value": 5, "source": ["synthetic:fixture"]},
        {"id": "t2", "label": "T2", "type": "measurement", "units": "min", "value": 30, "source": ["synthetic:fixture"]},
    ],
    "relationships": [
        {"id": "r1", "from": "rec", "to": "mek", "kind": "upstream_downstream", "effect": "leads_to", "label": "signals", "source": ["synthetic:fixture"]},
        {"id": "r2", "from": "mek", "to": "erk", "kind": "upstream_downstream", "effect": "phosphorylation", "label": "phosphorylates", "source": ["synthetic:fixture"]},
        {"id": "r3", "from": "erk", "to": "tf", "kind": "causal", "effect": "activation", "label": "activates", "source": ["synthetic:fixture"]},
        {"id": "r4", "from": "erk", "to": "apop", "kind": "causal", "effect": "inhibition", "label": "inhibits", "source": ["synthetic:fixture"]},
        {"id": "r5", "from": "rec", "to": "egfr", "kind": "containment", "source": ["synthetic:fixture"]},
        {"id": "r6", "from": "rec", "to": "cmet", "kind": "containment", "source": ["synthetic:fixture"]},
        {"id": "r7", "from": "egfr", "to": "cmet", "kind": "parallel", "source": ["synthetic:fixture"]},
        {"id": "r8", "from": "tf", "to": "fos", "kind": "containment", "source": ["synthetic:fixture"]},
        {"id": "r9", "from": "tf", "to": "jun", "kind": "containment", "source": ["synthetic:fixture"]},
        {"id": "r10", "from": "fos", "to": "jun", "kind": "parallel", "source": ["synthetic:fixture"]},
        {"id": "r11", "from": "t0", "to": "t1", "kind": "temporal", "effect": "leads_to", "source": ["synthetic:fixture"]},
        {"id": "r12", "from": "t1", "to": "t2", "kind": "temporal", "effect": "leads_to", "source": ["synthetic:fixture"]},
    ],
    "subfigures": [
        {"id": "panel_a", "label": "A", "title": "pathway", "entity_ids": ["rec", "egfr", "cmet", "mek", "erk", "tf", "fos", "jun", "apop"]},
        {"id": "panel_b", "label": "B", "title": "timeline", "entity_ids": ["t0", "t1", "t2"]},
    ],
}


CHART_MODEL = {
    "schema": "editable-relationship-schematic/1.0",
    "task_type": "chart",
    "title": "synthetic dose-response (test fixture, not real data)",
    "chart": {
        "kind": "bar",
        "x_axis": {"label": "Time", "unit": "h", "categories": ["0h", "1h", "2h", "3h"]},
        "y_axis": {"label": "Concentration", "unit": "µM"},
        "series": [
            {"id": "s1", "label": "WT", "values": [1.0, 2.5, 3.1, 2.8], "source": ["synthetic:fixture"]},
            {"id": "s2", "label": "KO", "values": [1.0, 1.2, 1.1, 1.3], "source": ["synthetic:fixture"]},
        ],
    },
}


def make_case(tmp, name, case_id, model=None, edit=None, task_text="synthetic"):
    case_dir = tmp / name
    input_dir = case_dir / "input"
    work_dir = case_dir / "work"
    output_dir = case_dir / "output"
    input_dir.mkdir(parents=True)
    work_dir.mkdir(parents=True)
    (input_dir / "case.json").write_text(json.dumps({
        "case_id": case_id, "output_contract": {"formats": ["svg", "png", "pdf"]},
    }), encoding="utf-8")
    (input_dir / "task.md").write_text(task_text, encoding="utf-8")
    (input_dir / "material.txt").write_text("synthetic material: MEK phosphorylates ERK; ERK activates transcription and inhibits apoptosis.\n", encoding="utf-8")
    if model is not None:
        (work_dir / "model.json").write_text(json.dumps(model), encoding="utf-8")
    if edit is not None:
        (work_dir / "edits.json").write_text(json.dumps(edit), encoding="utf-8")
    return input_dir, work_dir, output_dir


def run(input_dir, work_dir, output_dir, edit=None):
    ns = argparse.Namespace(input=str(input_dir), work=str(work_dir), output=str(output_dir),
                            model=None, edit=edit, case_id=None)
    return run_pipeline.build_task(ns)


def read_json(p):
    return json.loads(Path(p).read_text(encoding="utf-8"))


def test_normal(tmp):
    input_dir, work_dir, output_dir = make_case(tmp, "normal", "case-normal", model=SYNTHETIC_MODEL)
    rc = run(input_dir, work_dir, output_dir)
    assert rc == 0, f"normal build returned {rc}"
    result = read_json(output_dir / "result.json")
    assert result["case_id"] == "case-normal"
    assert result["output_contract"]["formats"] == ["svg", "png", "pdf"]
    assert result["status"] in ("success", "partial"), result["status"]
    for name in ("schematic.svg", "schematic.png", "schematic.pdf", "checks.json", "provenance.json", "model.json"):
        assert (output_dir / name).exists(), f"missing {name}"
        assert (output_dir / name).stat().st_size > 0, f"empty {name}"
    checks = read_json(output_dir / "checks.json")
    assert checks["summary"]["fail"] == 0, json.dumps(checks, ensure_ascii=False)
    assert result["svg_valid"]["valid"] is True, result["svg_valid"]
    svg = (output_dir / "schematic.svg").read_text(encoding="utf-8")
    for layer in ("layer-edges", "layer-entities", "layer-labels", "layer-legend"):
        assert layer in svg, f"missing {layer}"
    assert "barhead" in svg, "inhibition T-bar marker missing from defs"
    # The inhibition edge r4 must use the bar marker, never an arrow.
    assert 'data-effect="inhibition"' in svg
    return result


def test_edit(tmp):
    input_dir, work_dir, output_dir = make_case(tmp, "edit", "case-edit", model=SYNTHETIC_MODEL)
    edits = {"edits": [
        {"op": "relabel", "target": "entity:erk", "new_label": "ERK2"},
        {"op": "set_effect", "target": "relation:r4", "new_effect": "activation", "new_label": "activates"},
    ]}
    (work_dir / "edits.json").write_text(json.dumps(edits), encoding="utf-8")
    rc = run(input_dir, work_dir, output_dir, edit=str(work_dir / "edits.json"))
    assert rc == 0, f"edit build returned {rc}"
    result = read_json(output_dir / "result.json")
    diff = read_json(output_dir / "diff.json")
    assert diff["changed_labels"] == {"erk": {"before": "ERK", "after": "ERK2"}}, diff["changed_labels"]
    assert len(diff["added_edges"]) == 1 and len(diff["removed_edges"]) == 1, diff
    assert diff["unchanged_edge_count"] == 11, diff["unchanged_edge_count"]  # 12 rels - 1 changed
    assert diff["added_entities"] == [] and diff["removed_entities"] == []
    # Unchanged objects keep exact position and size.
    layout_before = read_json(output_dir / "layout.original.json")
    layout_after = read_json(output_dir / "layout.json")
    for eid, box in layout_before.items():
        assert layout_after.get(eid) == box, f"position changed for {eid}: {box} -> {layout_after.get(eid)}"
    for name in ("schematic.original.svg", "schematic.svg", "schematic.original.png", "schematic.png"):
        assert (output_dir / name).exists(), f"missing {name}"
    return result


def test_exception(tmp):
    # a) missing model -> needs_extraction, no crash
    input_dir, work_dir, output_dir = make_case(tmp, "missing", "case-missing", model=None)
    rc = run(input_dir, work_dir, output_dir)
    assert rc == 0
    assert read_json(output_dir / "result.json")["status"] == "needs_extraction"

    # b) invalid reference -> failed status recorded, not silent
    bad = json.loads(json.dumps(SYNTHETIC_MODEL))
    bad["relationships"].append({"id": "bad", "from": "erk", "to": "nope", "kind": "causal", "effect": "activation", "source": ["synthetic"]})
    input_dir, work_dir, output_dir = make_case(tmp, "invalid", "case-invalid", model=bad)
    rc = run(input_dir, work_dir, output_dir)
    assert rc == 1, f"invalid model should return 1, got {rc}"
    assert read_json(output_dir / "result.json")["status"] == "failed"

    # c) bidirectional conflict -> warning recorded in checks
    conflict = json.loads(json.dumps(SYNTHETIC_MODEL))
    conflict["relationships"].append({"id": "back", "from": "erk", "to": "mek", "kind": "causal",
                                      "effect": "inhibition", "source": ["synthetic"]})
    input_dir, work_dir, output_dir = make_case(tmp, "conflict", "case-conflict", model=conflict)
    rc = run(input_dir, work_dir, output_dir)
    assert rc == 0
    checks = read_json(output_dir / "checks.json")
    assert any("bidirectional" in w for w in checks["warn"]), json.dumps(checks, ensure_ascii=False)
    return True


def test_chart(tmp):
    input_dir, work_dir, output_dir = make_case(tmp, "chart", "case-chart", model=CHART_MODEL)
    rc = run(input_dir, work_dir, output_dir)
    assert rc == 0
    result = read_json(output_dir / "result.json")
    assert result["status"] in ("success", "partial")
    assert result["svg_valid"]["valid"] is True, result["svg_valid"]
    for name in ("chart.svg", "chart.png", "chart.pdf"):
        assert (output_dir / name).exists() and (output_dir / name).stat().st_size > 0
    # Chart data edit through the --edit path: change one series value.
    edits = {"edits": [{"op": "update_series", "target": "series:s1", "index": 2, "new_value": 99.0}]}
    (work_dir / "edits.json").write_text(json.dumps(edits), encoding="utf-8")
    rc2 = run(input_dir, work_dir, output_dir, edit=str(work_dir / "edits.json"))
    assert rc2 == 0, f"chart edit returned {rc2}"
    diff = read_json(output_dir / "diff.json")
    assert diff["changed_series_count"] == 1 and "s1" in diff["changed_series_values"], diff
    return result


def main():
    tmp = Path(tempfile.mkdtemp(prefix="schematic-skill-tests-"))
    print(f"test workspace: {tmp}")
    results = {}
    for name, fn in [("normal", test_normal), ("edit", test_edit),
                     ("exception", test_exception), ("chart", test_chart)]:
        try:
            fn(tmp)
            results[name] = "PASS"
        except AssertionError as exc:
            results[name] = f"FAIL: {exc}"
        except Exception as exc:  # noqa: BLE001
            results[name] = f"ERROR: {type(exc).__name__}: {exc}"
    ok = True
    for name, status in results.items():
        print(f"  [{status}] {name}")
        if not status.startswith("PASS"):
            ok = False
    print("ALL PASSED" if ok else "SOME TESTS FAILED")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
