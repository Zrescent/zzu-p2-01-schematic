"""Deterministic layout and validation for editable relationship schematics.

Input: a model dict (entities + relationships + provenance), see schema.json.
Output: a "drawing" dict of geometry primitives in millimetres that the SVG,
PNG and PDF renderers consume identically.

Layout is recomputed from the model. For source-preserving edits, pass the
previous layout as `frozen`: unchanged entities keep their exact position and
size, so changing one label or relation does not move any other object.
"""
from __future__ import annotations

import copy
import math

from common import ensure_list, is_hex_color

SCHEMA = "editable-relationship-schematic/1.0"

# Relationship kinds that are drawn as directed edges.
DIRECTED_KINDS = {"temporal", "upstream_downstream", "causal"}

# Effect -> arrowhead. "bar" is the inhibition T-bar (never an arrow).
EFFECT_HEAD = {
    "activation": "arrow", "leads_to": "arrow", "conversion": "arrow",
    "phosphorylation": "arrow", "binding": "arrow", "upstream": "arrow",
    "downstream": "arrow", "none": "arrow",
    "inhibition": "bar", "repression": "bar",
}
EFFECT_COLOR = {
    "activation": "#1e8449", "phosphorylation": "#1e8449", "leads_to": "#34495e",
    "conversion": "#34495e", "binding": "#2c6fbb", "upstream": "#34495e",
    "downstream": "#34495e", "none": "#34495e",
    "inhibition": "#c0392b", "repression": "#c0392b",
}
DEFAULT_EDGE_COLOR = "#34495e"

TYPE_STYLE = {
    "protein": {"fill": "#eaf2fb", "stroke": "#2c6fbb", "shape": "rounded_rect"},
    "gene": {"fill": "#eef7ea", "stroke": "#4c8c4a", "shape": "rounded_rect"},
    "compound": {"fill": "#fdf6e3", "stroke": "#b58900", "shape": "ellipse"},
    "cell": {"fill": "#fdeeee", "stroke": "#c0392b", "shape": "ellipse"},
    "process": {"fill": "#f3eefb", "stroke": "#7d3c98", "shape": "process_box"},
    "complex": {"fill": "#e8f4f8", "stroke": "#2874a6", "shape": "rect"},
    "compartment": {"fill": "#f2f3f4", "stroke": "#7f8c8d", "shape": "rect"},
    "measurement": {"fill": "#fffbea", "stroke": "#d4ac0d", "shape": "rect"},
    "group": {"fill": "none", "stroke": "#95a5a6", "shape": "rect"},
    "other": {"fill": "#f4f6f7", "stroke": "#5d6d7e", "shape": "rounded_rect"},
}


class ValidationError(Exception):
    pass


def _entity(e):
    return {
        "id": e.get("id"),
        "label": e.get("label", e.get("id", "")),
        "type": e.get("type", "other"),
        "group": e.get("group"),
        "parent": e.get("parent"),
        "role": e.get("role"),
        "value": e.get("value"),
        "units": e.get("units"),
        "proportion": e.get("proportion", 1.0),
        "color": e.get("color"),
        "shape": e.get("shape"),
        "source": ensure_list(e.get("source")),
    }


def validate_model(model):
    """Raise ValidationError on structurally invalid models; return normalized copy."""
    if not isinstance(model, dict):
        raise ValidationError("model must be a JSON object")
    if model.get("schema") and model.get("schema") != SCHEMA:
        raise ValidationError(f"unsupported schema {model.get('schema')!r}; expected {SCHEMA}")
    entities = ensure_list(model.get("entities"))
    rels = ensure_list(model.get("relationships"))
    if not entities:
        raise ValidationError("model has no entities")
    ids = []
    for e in entities:
        if not e.get("id"):
            raise ValidationError("entity without id")
        if e["id"] in ids:
            raise ValidationError(f"duplicate entity id {e['id']!r}")
        ids.append(e["id"])
    id_set = set(ids)
    for r in rels:
        if not r.get("id"):
            raise ValidationError("relationship without id")
        if r.get("from") not in id_set:
            raise ValidationError(f"relationship {r['id']!r} references unknown from {r.get('from')!r}")
        if r.get("to") not in id_set:
            raise ValidationError(f"relationship {r['id']!r} references unknown to {r.get('to')!r}")
    norm = copy.deepcopy(model)
    norm["schema"] = SCHEMA
    norm["entities"] = [_entity(e) for e in entities]
    return norm


# --------------------------------------------------------------------------- #
# Geometry helpers
# --------------------------------------------------------------------------- #

def _char_width_mm(font):
    return font["base_pt"] * 0.55 * 0.3528


def _text_width_mm(text, font):
    return max(1.0, len(str(text)) * _char_width_mm(font))


def _proportion(e):
    p = e.get("proportion")
    try:
        p = float(p)
    except (TypeError, ValueError):
        p = 1.0
    return min(max(p, 0.3), 4.0)


def _style_of(e):
    style = TYPE_STYLE.get(e["type"], TYPE_STYLE["other"])
    fill = e.get("color") or style["fill"]
    if not is_hex_color(fill):
        fill = style["fill"]
    shape = e.get("shape") or style["shape"]
    return {"fill": fill, "stroke": style["stroke"], "shape": shape}


def _node_size(e, font):
    pad = 2.0
    min_w, min_h = 12.0, 7.5
    w = _text_width_mm(e["label"], font) + 2 * pad
    h = max(font["base_pt"] * 0.3528 * 1.6, min_h)
    prop = _proportion(e)
    return max(w * prop, min_w), max(h * prop, min_h)


def _compute_layers(entities, edges):
    ids = [e["id"] for e in entities]
    layer = {i: 0 for i in ids}
    adj = {i: [] for i in ids}
    indeg = {i: 0 for i in ids}
    seen = set()
    for u, v in edges:
        if (u, v) in seen:
            continue
        seen.add((u, v))
        adj[u].append(v)
        indeg[v] += 1
    from collections import deque
    q = deque(i for i in ids if indeg[i] == 0)
    while q:
        u = q.popleft()
        for v in adj[u]:
            indeg[v] -= 1
            if indeg[v] == 0:
                q.append(v)
    cyclic = [i for i in ids if indeg[i] > 0]
    for _ in range(len(ids) + 2):
        changed = False
        for u, v in seen:
            if layer[v] < layer[u] + 1:
                layer[v] = layer[u] + 1
                changed = True
        if not changed:
            break
    for i, cid in enumerate(cyclic):
        layer[cid] = layer.get(cid, 0) + i
    return layer, cyclic


def _trim_rect(cx, cy, w, h, dx, dy):
    if dx == 0 and dy == 0:
        return (cx, cy)
    tx = (w / 2) / abs(dx) if dx != 0 else float("inf")
    ty = (h / 2) / abs(dy) if dy != 0 else float("inf")
    t = min(tx, ty)
    return (cx + dx * t, cy + dy * t)


# --------------------------------------------------------------------------- #
# Position computation (fresh layout)
# --------------------------------------------------------------------------- #

def _fresh_positions(model, font, col_gap, row_gap, edges, warnings):
    entities = model["entities"]
    by_id = {e["id"]: e for e in entities}
    layers, cyclic = _compute_layers(entities, edges)
    if cyclic:
        warnings.append(f"directed cycle detected among: {', '.join(cyclic)}; feedback arrows may be drawn")

    children_of = {}
    for e in entities:
        children_of.setdefault(e.get("parent"), []).append(e)

    size = {e["id"]: _node_size(e, font) for e in entities}

    def container_size(eid):
        ch = [c for c in children_of.get(eid, [])]
        if not ch:
            return
        pad = 2.0
        cw = [size[c["id"]][0] for c in ch]
        ch_h = max((size[c["id"]][1] for c in ch), default=0)
        title_h = font["base_pt"] * 0.3528 * 1.6 + pad
        w = sum(cw) + (len(ch) - 1) * 4.0 + 2 * pad
        w = max(w, _text_width_mm(by_id[eid]["label"], font) + 2 * pad)
        h = title_h + ch_h + 2 * pad
        size[eid] = (w, h)

    for e in entities:
        container_size(e["id"])

    # Partition into subfigures (panels) for compact stacking.
    subfigs = ensure_list(model.get("subfigures"))
    panels = []
    if subfigs:
        assigned = set()
        for sf in subfigs:
            members = [by_id[i] for i in ensure_list(sf.get("entity_ids")) if i in by_id]
            assigned.update(m["id"] for m in members)
            panels.append({"id": sf.get("id", "panel"), "label": sf.get("label", ""),
                           "title": sf.get("title", ""), "members": members})
        rest = [e for e in entities if e["id"] not in assigned]
        if rest:
            panels.append({"id": "panel-extra", "label": "", "title": "", "members": rest})
    else:
        panels = [{"id": "panel", "label": "", "title": "", "members": list(entities)}]

    pos = {}
    y_global = 12.0
    for panel in panels:
        members = panel["members"]
        if not members:
            continue
        local_ids = {m["id"] for m in members}
        local_edges = [(u, v) for u, v in edges if u in local_ids and v in local_ids]
        llayers, _ = _compute_layers(members, local_edges)
        lper = {}
        for m in members:
            lper.setdefault(llayers[m["id"]], []).append(m)
        for k in lper:
            lper[k].sort(key=lambda e: (e.get("group") or "", members.index(e)))
        max_lw = {k: max(size[m["id"]][0] for m in lper[k]) for k in lper}
        lx = 8.0
        lcol = {}
        for k in sorted(lper):
            lcol[k] = lx
            lx += max_lw[k] + col_gap
        max_y = y_global
        for k in sorted(lper):
            yy = y_global
            for m in lper[k]:
                pos[m["id"]] = (lcol[k], yy)
                yy += size[m["id"]][1] + row_gap
            max_y = max(max_y, yy)
        y_global = max_y + 8.0

    # Place children inside containers (a second pass; containers already sized).
    for e in entities:
        parent = e.get("parent")
        if parent and parent in by_id and parent in pos and e["id"] in pos:
            px, py = pos[parent]
            ch = children_of.get(parent, [])
            if ch:
                title_h = font["base_pt"] * 0.3528 * 1.6 + 2.0
                pad = 2.0
                x = px + pad
                y = py + title_h
                for c in ch:
                    pos[c["id"]] = (x, y)
                    x += size[c["id"]][0] + 4.0

    # Recompute container boxes from child extremes (authoritative).
    for pid, ch in children_of.items():
        if not ch or pid not in by_id or pid not in pos:
            continue
        title_h = font["base_pt"] * 0.3528 * 1.6 + 2.0
        pad = 2.0
        xs = [pos[c["id"]][0] for c in ch]
        ys = [pos[c["id"]][1] for c in ch]
        ws = [size[c["id"]][0] for c in ch]
        hs = [size[c["id"]][1] for c in ch]
        left = min(xs) - pad
        top = min(ys) - title_h - pad
        right = max(x + w for x, w in zip(xs, ws)) + pad
        bottom = max(y + h for y, h in zip(ys, hs)) + pad
        size[pid] = (right - left, bottom - top)
        pos[pid] = (left, top)

    return pos, size


def _frozen_positions(model, frozen, font, row_gap):
    """Reuse saved positions/sizes for existing entities; place new ones below."""
    entities = model["entities"]
    size = {e["id"]: _node_size(e, font) for e in entities}
    pos = {}
    for e in entities:
        f = frozen.get(e["id"])
        if f and all(k in f for k in ("x", "y", "w", "h")):
            pos[e["id"]] = (float(f["x"]), float(f["y"]))
            size[e["id"]] = (float(f["w"]), float(f["h"]))
    # New entities: stack horizontally below the deepest existing object.
    new = [e for e in entities if e["id"] not in pos]
    if new:
        max_bottom = max((pos[i][1] + size[i][1] for i in pos), default=0.0)
        max_right = max((pos[i][0] + size[i][0] for i in pos), default=0.0)
        x = 8.0
        y = max_bottom + 14.0
        for e in new:
            w, h = size[e["id"]]
            if x + w > max_right + 60.0:
                x = 8.0
                y += h + row_gap + 8.0
            pos[e["id"]] = (x, y)
            x += w + 8.0
    return pos, size


# --------------------------------------------------------------------------- #
# Drawing primitive construction
# --------------------------------------------------------------------------- #

def layout_schematic(model, frozen=None):
    """Return (drawing, warnings). `frozen` preserves positions across edits."""
    model = validate_model(model)
    entities = model["entities"]
    rels = model["relationships"]
    font = model.get("font", {"family": "Arial", "base_pt": 8, "min_pt": 6})
    canvas = model.get("canvas", {})
    width_mm = float(canvas.get("width_mm", 170) or 170)
    col_gap = float((model.get("layout") or {}).get("column_gap_mm", 14))
    row_gap = float((model.get("layout") or {}).get("row_gap_mm", 7))
    warnings = []

    directed = [r for r in rels if r.get("kind") in DIRECTED_KINDS and r.get("directed", True) is not False]
    edges = [(r["from"], r["to"]) for r in directed]

    if frozen:
        pos, size = _frozen_positions(model, frozen, font, row_gap)
    else:
        pos, size = _fresh_positions(model, font, col_gap, row_gap, edges, warnings)

    # Group boundaries (parallel co-membership).
    group_ids = {}
    for e in entities:
        if e.get("group"):
            group_ids.setdefault(e["group"], []).append(e["id"])
    group_boxes = []
    for gid, member_ids in group_ids.items():
        member_ids = [m for m in member_ids if m in pos]
        if len(member_ids) < 2:
            continue
        pad = 3.0
        xs = [pos[m][0] for m in member_ids]
        ys = [pos[m][1] for m in member_ids]
        ws = [size[m][0] for m in member_ids]
        hs = [size[m][1] for m in member_ids]
        group_boxes.append({"id": f"group-{gid}", "label": gid,
                            "x": min(xs) - pad, "y": min(ys) - pad - 4.0,
                            "w": max(x + w for x, w in zip(xs, ws)) - min(xs) + 2 * pad,
                            "h": max(y + h for y, h in zip(ys, hs)) - min(ys) + 2 * pad + 4.0})

    # Containers (entities with children) get their title at the top strip.
    children_of = {}
    for e in entities:
        children_of.setdefault(e.get("parent"), []).append(e["id"])

    # Entity rects and labels.
    rects, texts = [], []
    for e in entities:
        x, y = pos[e["id"]]
        w, h = size[e["id"]]
        st = _style_of(e)
        rx = 1.6 if st["shape"] in ("rounded_rect", "process_box") else 0.0
        rects.append({"id": f"entity-{e['id']}", "entity": e["id"], "x": x, "y": y, "w": w, "h": h,
                      "rx": rx, "fill": st["fill"], "stroke": st["stroke"], "shape": st["shape"]})
        label = e["label"]
        if e.get("units"):
            val = e.get("value")
            label = f"{label}\n{'' if val is None else val} {e['units']}".strip()
        if children_of.get(e["id"]):
            label_y = y + 2.5  # title strip above the children
        else:
            label_y = y + h / 2
        texts.append({"id": f"label-{e['id']}", "entity": e["id"], "x": x + w / 2, "y": label_y,
                      "text": label, "size_pt": font["base_pt"], "anchor": "center",
                      "weight": "bold" if e.get("type") in ("group", "complex") else "normal",
                      "color": "#1b2631"})

    # Directed edges with endpoints trimmed to node boundaries.
    edge_prims = []
    for r in directed:
        u, v = r["from"], r["to"]
        x1, y1 = pos[u]
        w1, h1 = size[u]
        x2, y2 = pos[v]
        w2, h2 = size[v]
        cx1, cy1 = x1 + w1 / 2, y1 + h1 / 2
        cx2, cy2 = x2 + w2 / 2, y2 + h2 / 2
        dx, dy = cx2 - cx1, cy2 - cy1
        if abs(dx) < 1e-6 and abs(dy) < 1e-6:
            p1, p2 = (cx1, cy1), (cx2, cy2)
        else:
            p1 = _trim_rect(cx1, cy1, w1, h1, dx, dy)
            p2 = _trim_rect(cx2, cy2, w2, h2, -dx, -dy)
        eff = (r.get("effect") or "none").lower()
        head = EFFECT_HEAD.get(eff, "arrow")
        color = EFFECT_COLOR.get(eff, DEFAULT_EDGE_COLOR)
        edge_prims.append({
            "id": f"edge-{r['id']}", "rel": r["id"], "from": u, "to": v, "kind": r.get("kind"),
            "effect": eff, "x1": p1[0], "y1": p1[1], "x2": p2[0], "y2": p2[1], "head": head,
            "color": color, "width_mm": float(r.get("width_mm", 1.0) or 1.0),
            "dashed": bool(r.get("reversible")),
            "label": r.get("label") or "",
            "label_x": (p1[0] + p2[0]) / 2, "label_y": (p1[1] + p2[1]) / 2,
        })

    legend = _build_legend(model, directed)

    # Subfigure boxes.
    subfigs = ensure_list(model.get("subfigures"))
    panels = []
    if subfigs:
        by_id = {e["id"]: e for e in entities}
        assigned = set()
        for sf in subfigs:
            members = [by_id[i] for i in ensure_list(sf.get("entity_ids")) if i in by_id]
            assigned.update(m["id"] for m in members)
            panels.append({"id": sf.get("id", "panel"), "label": sf.get("label", ""),
                           "title": sf.get("title", ""), "members": members})
        rest = [e for e in entities if e["id"] not in assigned]
        if rest:
            panels.append({"id": "panel-extra", "label": "", "title": "", "members": rest})
    else:
        panels = [{"id": "panel", "label": "", "title": "", "members": list(entities)}]

    subfig_prims = []
    for panel in panels:
        if not panel["members"]:
            continue
        member_ids = [m["id"] for m in panel["members"] if m["id"] in pos]
        if not member_ids:
            continue
        xs = [pos[m][0] for m in member_ids]
        ys = [pos[m][1] for m in member_ids]
        ws = [size[m][0] for m in member_ids]
        hs = [size[m][1] for m in member_ids]
        left = min(xs) - 4.0
        top = min(ys) - 6.0
        right = max(x + w for x, w in zip(xs, ws)) + 4.0
        bottom = max(y + h for y, h in zip(ys, hs)) + 4.0
        subfig_prims.append({"id": f"panel-{panel['id']}", "label": panel["label"],
                             "title": panel["title"], "x": left, "y": top,
                             "w": right - left, "h": bottom - top})

    max_bottom = max((pos[e["id"]][1] + size[e["id"]][1] for e in entities), default=20.0)
    canvas_h = max(max_bottom + 14.0, 40.0)

    drawing = {
        "schema": SCHEMA,
        "canvas": {"w_mm": width_mm, "h_mm": round(canvas_h, 2), "unit": "mm"},
        "font": font,
        "rects": rects,
        "texts": texts,
        "groups": group_boxes,
        "edges": edge_prims,
        "legend": legend,
        "subfigures": subfig_prims,
        "layout": {e["id"]: {"x": round(pos[e["id"]][0], 2), "y": round(pos[e["id"]][1], 2),
                              "w": round(size[e["id"]][0], 2), "h": round(size[e["id"]][1], 2)}
                   for e in entities},
    }
    return drawing, warnings


def _build_legend(model, directed_rels):
    explicit = ensure_list(model.get("legend"))
    if explicit:
        return [{"id": it.get("id", f"legend-{i}"), "label": it.get("label", ""),
                 "symbol": it.get("symbol", "line"), "color": it.get("color", "#34495e"),
                 "maps_to": it.get("maps_to")} for i, it in enumerate(explicit)]
    used = {}
    for r in directed_rels:
        eff = (r.get("effect") or "none").lower()
        used.setdefault(eff, EFFECT_COLOR.get(eff, DEFAULT_EDGE_COLOR))
    legend = []
    for eff, color in used.items():
        head = EFFECT_HEAD.get(eff, "arrow")
        label = eff.replace("_", " ").title() if eff != "none" else "leads to"
        legend.append({"id": f"legend-{eff}", "label": label,
                       "symbol": "bar" if head == "bar" else "arrow",
                       "color": color, "maps_to": f"effect={eff}"})
    types = {}
    for e in model["entities"]:
        types.setdefault(e["type"], TYPE_STYLE.get(e["type"], TYPE_STYLE["other"]))
    for t, st in types.items():
        legend.append({"id": f"legend-type-{t}", "label": t, "symbol": "box",
                       "color": st["stroke"], "maps_to": f"type={t}"})
    return legend


# --------------------------------------------------------------------------- #
# Edge-set and object diff (for source-preserving edits)
# --------------------------------------------------------------------------- #

def edge_set(model):
    out = set()
    for r in model.get("relationships", []):
        out.add((r["from"], r["to"], r.get("kind", ""), (r.get("effect") or "none").lower(),
                 bool(r.get("directed", True) is not False)))
    return out


def label_map(model):
    return {e["id"]: e["label"] for e in model.get("entities", [])}


def diff_models(before, after):
    eb, ea = edge_set(before), edge_set(after)
    lb, la = label_map(before), label_map(after)
    changes = {
        "added_edges": sorted(list(ea - eb), key=str),
        "removed_edges": sorted(list(eb - ea), key=str),
        "changed_labels": {k: {"before": lb.get(k), "after": la.get(k)}
                           for k in set(lb) | set(la) if lb.get(k) != la.get(k)},
        "added_entities": sorted(set(la) - set(lb)),
        "removed_entities": sorted(set(lb) - set(la)),
        "unchanged_edge_count": len(eb & ea),
        "unchanged_label_count": sum(1 for k in set(lb) & set(la) if lb.get(k) == la.get(k)),
    }
    return changes


def apply_edits(model, edits):
    out = copy.deepcopy(model)
    log = []
    by_id = {e["id"]: e for e in out.get("entities", [])}
    for i, op in enumerate(edits):
        try:
            _apply_one(out, by_id, op)
            log.append({"index": i, "op": op.get("op"), "target": op.get("target"), "ok": True})
        except Exception as exc:  # noqa: BLE001 - reported to caller
            log.append({"index": i, "op": op.get("op"), "target": op.get("target"),
                        "ok": False, "error": str(exc)})
    return out, log


def _apply_one(model, by_id, op):
    op_name = op.get("op")
    target = op.get("target", "")
    eid = target.partition(":")[2] if isinstance(target, str) and ":" in target else target
    if op_name == "relabel":
        if eid not in by_id:
            raise ValidationError(f"unknown entity {eid}")
        by_id[eid]["label"] = op["new_label"]
    elif op_name == "set_effect":
        rel = next((r for r in model["relationships"] if r["id"] == eid), None)
        if rel is None:
            raise ValidationError(f"unknown relation {eid}")
        rel["effect"] = op["new_effect"]
        if "new_label" in op:
            rel["label"] = op["new_label"]
    elif op_name == "set_label":
        rel = next((r for r in model["relationships"] if r["id"] == eid), None)
        if rel is None:
            raise ValidationError(f"unknown relation {eid}")
        rel["label"] = op["new_label"]
    elif op_name == "remove_relation":
        before = len(model["relationships"])
        model["relationships"] = [r for r in model["relationships"] if r["id"] != eid]
        if len(model["relationships"]) == before:
            raise ValidationError(f"unknown relation {eid}")
    elif op_name == "add_relation":
        new = {k: op.get(k) for k in ("from", "to", "kind", "effect", "label", "directed", "reversible")}
        new["id"] = op.get("id") or f"r-{len(model['relationships']) + 1}"
        if new.get("from") not in by_id or new.get("to") not in by_id:
            raise ValidationError("add_relation references unknown entity")
        new.setdefault("kind", "causal")
        new.setdefault("source", ensure_list(op.get("source")))
        model["relationships"].append(new)
    elif op_name == "update_value":
        if eid not in by_id:
            raise ValidationError(f"unknown entity {eid}")
        by_id[eid]["value"] = op["new_value"]
        if "new_units" in op:
            by_id[eid]["units"] = op["new_units"]
    elif op_name == "update_series":
        series = ensure_list(model.get("chart", {}).get("series"))
        s = next((x for x in series if x.get("id") == eid), None)
        if s is None:
            raise ValidationError(f"unknown series {eid}")
        idx = int(op.get("index", 0))
        values = ensure_list(s.get("values"))
        while len(values) <= idx:
            values.append(None)
        values[idx] = op["new_value"]
        s["values"] = values
    else:
        raise ValidationError(f"unknown op {op_name!r}")
