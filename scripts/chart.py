"""Chart mode: turn a source data table (categories x series) into a drawing
primitive list, with the legend derived strictly from the series, so changing
data re-renders the plot and its legend consistently.

The drawing dict is compatible with render.py (SVG/PNG/PDF + checks).
"""
from __future__ import annotations

import copy

from common import ensure_list, is_hex_color
from schematic import SCHEMA, ValidationError

SERIES_COLORS = ["#2c6fbb", "#c0392b", "#1e8449", "#7d3c98", "#b58900", "#2874a6"]


def _norm_chart(model):
    chart = model.get("chart")
    if not isinstance(chart, dict):
        raise ValidationError("chart mode requires a 'chart' object")
    series = ensure_list(chart.get("series"))
    if not series:
        raise ValidationError("chart has no series")
    cats = ensure_list(chart.get("x_axis", {}).get("categories"))
    if not cats:
        cats = list(range(len(series[0].get("values", []))))
    for s in series:
        vals = ensure_list(s.get("values"))
        if len(vals) != len(cats):
            raise ValidationError(f"series {s.get('id', '?')} has {len(vals)} values for {len(cats)} categories")
    return chart, series, cats


def chart_drawing(model):
    from common import slugify
    model = copy.deepcopy(model)
    model["schema"] = SCHEMA
    chart, series, cats = _norm_chart(model)
    font = model.get("font", {"family": "Arial", "base_pt": 8, "min_pt": 6})
    canvas = model.get("canvas", {})
    w = float(canvas.get("width_mm", 170) or 170)
    kind = chart.get("kind", "bar")
    xlab = chart.get("x_axis", {}).get("label", "")
    xunit = chart.get("x_axis", {}).get("unit", "")
    ylab = chart.get("y_axis", {}).get("label", "")
    yunit = chart.get("y_axis", {}).get("unit", "")

    left, right, top, bottom = 16.0, 8.0, 10.0, 12.0
    pw = w - left - right
    ph = 70.0
    h = top + ph + bottom

    # colors
    for i, s in enumerate(series):
        if not s.get("color") or not is_hex_color(s.get("color")):
            s["color"] = SERIES_COLORS[i % len(SERIES_COLORS)]

    def num(v):
        try:
            return float(v)
        except (TypeError, ValueError):
            return None

    rects, texts, edges, points = [], [], [], []
    ncat = len(cats)
    nser = len(series)

    # y scale
    all_vals = [num(v) for s in series for v in ensure_list(s.get("values")) if num(v) is not None]
    vmax = max(all_vals) if all_vals else 1.0
    vmin = min(all_vals) if all_vals else 0.0
    if vmin > 0:
        vmin = 0.0
    if vmax == vmin:
        vmax = vmin + 1.0
    yrange = vmax - vmin
    top_pad = yrange * 0.08
    vmax += top_pad

    def ypos(v):
        return top + ph - (v - vmin) / (vmax - vmin) * ph

    x0 = left
    plot_w = pw

    if kind == "bar":
        group_w = plot_w / ncat
        bar_gap = 1.2
        bar_w = (group_w - bar_gap) / nser
        for ci, cat in enumerate(cats):
            gx = x0 + ci * group_w
            for si, s in enumerate(series):
                v = num(ensure_list(s["values"])[ci])
                if v is None:
                    continue
                bx = gx + bar_gap / 2 + si * bar_w
                by = ypos(v)
                bh = top + ph - by
                rects.append({"id": f"bar-{slugify(s.get('id', 's'))}-{ci}", "entity": s.get("id", f"s{si}"),
                              "x": bx, "y": by, "w": bar_w * 0.92, "h": max(bh, 0.2), "rx": 0.0,
                              "fill": s["color"], "stroke": s["color"], "shape": "rect"})
                texts.append({"id": f"val-{slugify(s.get('id', 's'))}-{ci}", "entity": s.get("id"),
                              "x": bx + bar_w * 0.46, "y": by - 1.2, "text": _fmt_num(v),
                              "size_pt": font["base_pt"] - 1, "anchor": "center", "weight": "normal", "color": "#34495e"})
        # x tick labels
        for ci, cat in enumerate(cats):
            gx = x0 + ci * group_w + group_w / 2
            texts.append({"id": f"xtick-{ci}", "entity": None, "x": gx, "y": top + ph + 2.5,
                          "text": str(cat), "size_pt": font["base_pt"] - 1, "anchor": "center",
                          "weight": "normal", "color": "#1b2631"})
    elif kind == "line":
        for si, s in enumerate(series):
            vals = [num(v) for v in ensure_list(s["values"])]
            pts = []
            for ci, v in enumerate(vals):
                if v is None:
                    continue
                px = x0 + (ci / max(ncat - 1, 1)) * plot_w
                py = ypos(v)
                pts.append((px, py))
                points.append({"id": f"pt-{slugify(s.get('id', 's'))}-{ci}", "x": px, "y": py,
                               "w": 1.6, "h": 1.6, "shape": "circle", "fill": s["color"], "stroke": s["color"]})
            for k in range(len(pts) - 1):
                edges.append({"id": f"line-{slugify(s.get('id', 's'))}-{k}", "rel": s.get("id"),
                              "from": s.get("id"), "to": s.get("id"), "kind": "line", "effect": "none",
                              "x1": pts[k][0], "y1": pts[k][1], "x2": pts[k + 1][0], "y2": pts[k + 1][1],
                              "head": "none", "color": s["color"], "width_mm": 1.0, "dashed": False,
                              "label": "", "label_x": 0, "label_y": 0})
        for ci, cat in enumerate(cats):
            px = x0 + (ci / max(ncat - 1, 1)) * plot_w
            texts.append({"id": f"xtick-{ci}", "entity": None, "x": px, "y": top + ph + 2.5,
                          "text": str(cat), "size_pt": font["base_pt"] - 1, "anchor": "center",
                          "weight": "normal", "color": "#1b2631"})
    else:
        raise ValidationError(f"unsupported chart kind {kind!r}")

    # bars/points also become rects
    for p in points:
        rects.append({"id": p["id"], "entity": p.get("entity", ""), "x": p["x"] - p["w"] / 2,
                      "y": p["y"] - p["h"] / 2, "w": p["w"], "h": p["h"], "rx": p["w"] / 2,
                      "fill": p["fill"], "stroke": p["stroke"], "shape": "circle"})

    # axes
    edges.append({"id": "axis-x", "rel": "", "from": "", "to": "", "kind": "axis", "effect": "none",
                  "x1": x0, "y1": top + ph, "x2": x0 + plot_w, "y2": top + ph, "head": "none",
                  "color": "#34495e", "width_mm": 0.5, "dashed": False, "label": "", "label_x": 0, "label_y": 0})
    edges.append({"id": "axis-y", "rel": "", "from": "", "to": "", "kind": "axis", "effect": "none",
                  "x1": x0, "y1": top + ph, "x2": x0, "y2": top, "head": "none",
                  "color": "#34495e", "width_mm": 0.5, "dashed": False, "label": "", "label_x": 0, "label_y": 0})
    if xlab:
        texts.append({"id": "xlabel", "entity": None, "x": x0 + plot_w / 2, "y": top + ph + 7,
                      "text": f"{xlab}" + (f" ({xunit})" if xunit else ""), "size_pt": font["base_pt"],
                      "anchor": "center", "weight": "normal", "color": "#1b2631"})
    if ylab:
        texts.append({"id": "ylabel", "entity": None, "x": 6.0, "y": top + ph / 2,
                      "text": f"{ylab}" + (f" ({yunit})" if yunit else ""), "size_pt": font["base_pt"],
                      "anchor": "center", "weight": "normal", "color": "#1b2631", "rotate": 90})

    # y ticks
    nticks = 5
    for t in range(nticks + 1):
        v = vmin + (vmax - vmin) * t / nticks
        yy = ypos(v)
        edges.append({"id": f"ytick-{t}", "rel": "", "from": "", "to": "", "kind": "tick", "effect": "none",
                      "x1": x0 - 1.2, "y1": yy, "x2": x0, "y2": yy, "head": "none",
                      "color": "#34495e", "width_mm": 0.4, "dashed": False, "label": "", "label_x": 0, "label_y": 0})
        texts.append({"id": f"yticklabel-{t}", "entity": None, "x": x0 - 1.8, "y": yy,
                      "text": _fmt_num(v), "size_pt": font["base_pt"] - 1, "anchor": "end",
                      "weight": "normal", "color": "#34495e"})

    # legend
    explicit = ensure_list(model.get("legend"))
    legend = []
    if explicit:
        legend = [{"id": lg.get("id", f"legend-{i}"), "label": lg.get("label", ""),
                   "symbol": lg.get("symbol", "line"), "color": lg.get("color", series[i % len(series)]["color"]),
                   "maps_to": lg.get("maps_to")} for i, lg in enumerate(explicit)]
    else:
        for s in series:
            legend.append({"id": f"legend-{s.get('id', 's')}", "label": s.get("label", s.get("id", "")),
                           "symbol": "circle" if kind == "line" else "box",
                           "color": s["color"], "maps_to": f"series={s.get('id')}"})

    drawing = {
        "schema": SCHEMA,
        "canvas": {"w_mm": w, "h_mm": round(h, 2), "unit": "mm"},
        "font": font,
        "rects": rects,
        "texts": texts,
        "groups": [],
        "edges": edges,
        "legend": legend,
        "subfigures": [],
        "layout": {},
    }
    return drawing, []


def _fmt_num(v):
    if abs(v) >= 1000 or (0 < abs(v) < 0.01):
        return f"{v:.2g}"
    return f"{v:.3g}".rstrip("0").rstrip(".") if abs(v) < 100 else f"{v:g}"


def chart_diff(before, after):
    b_series = {s.get("id"): ensure_list(s.get("values")) for s in before.get("chart", {}).get("series", [])}
    a_series = {s.get("id"): ensure_list(s.get("values")) for s in after.get("chart", {}).get("series", [])}
    changed = {}
    for sid in set(b_series) | set(a_series):
        if b_series.get(sid) != a_series.get(sid):
            changed[sid] = {"before": b_series.get(sid), "after": a_series.get(sid)}
    return {"changed_series_values": changed, "changed_series_count": len(changed)}
