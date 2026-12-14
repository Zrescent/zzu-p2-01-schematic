"""Render a drawing primitive dict to layered SVG, real PNG and vector PDF,
and run geometric/export checks.

SVG is the editable source (selectable text, per-object groups). PNG and PDF
are rendered with Matplotlib from the same primitive list, so the three files
are geometrically consistent. Fonts are embedded as TrueType in the PDF.
"""
from __future__ import annotations

import math
import re
import xml.etree.ElementTree as ET
from pathlib import Path

from common import mm_to_in


def _esc(s):
    return (str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
            .replace('"', "&quot;").replace("'", "&apos;"))


def _fmt(x, nd=2):
    return f"{float(x):.{nd}f}"


def _legend_layout(legend, canvas_w, item_gap=26.0, row_gap=5.5):
    """Return [(item, x, row)] wrapping legend items within the canvas width."""
    out = []
    x = 8.0
    row = 0
    for lg in legend:
        label_w = len(str(lg.get("label", ""))) * 1.55 + 9.0
        if x + label_w > canvas_w - 6.0 and out:
            x = 8.0
            row += 1
        out.append((lg, x, row))
        x += label_w + item_gap * 0.35
    return out, row


# --------------------------------------------------------------------------- #
# SVG
# --------------------------------------------------------------------------- #

SVG_TEMPLATE_HEAD = """<?xml version="1.0" encoding="UTF-8"?>
<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink"
     width="{w}mm" height="{h}mm" viewBox="0 0 {w} {h}" font-family="{font}">
  <title>{title}</title>
  <metadata>editable-relationship-schematic/1.0; layers are named groups; text is selectable and editable</metadata>
  <defs>
    <marker id="arrowhead" markerWidth="8" markerHeight="8" refX="6" refY="3"
            orient="auto" markerUnits="strokeWidth">
      <path d="M0,0 L7,3 L0,6 Z" fill="context-stroke"/>
    </marker>
    <marker id="barhead" markerWidth="8" markerHeight="8" refX="5" refY="3"
            orient="auto" markerUnits="strokeWidth">
      <line x1="0" y1="0" x2="0" y2="6" stroke="context-stroke" stroke-width="1.6"/>
    </marker>
  </defs>
  <rect id="layer-background" x="0" y="0" width="{w}" height="{h}" fill="#ffffff"/>
"""


def drawing_to_svg(drawing, title="schematic"):
    w = drawing["canvas"]["w_mm"]
    h = drawing["canvas"]["h_mm"]
    font = drawing["font"]["family"]
    parts = [SVG_TEMPLATE_HEAD.format(w=_fmt(w), h=_fmt(h), font=font, title=_esc(title))]
    parts.append('  <g id="layer-subfigures" data-layer="subfigures">\n')
    for sf in drawing["subfigures"]:
        lab = sf.get("label") or ""
        parts.append(f'    <g id="{_esc(sf["id"])}" data-panel-label="{_esc(lab)}">\n')
        parts.append(f'      <rect x="{_fmt(sf["x"])}" y="{_fmt(sf["y"])}" width="{_fmt(sf["w"])}" height="{_fmt(sf["h"])}" '
                     f'fill="none" stroke="#b0b0b0" stroke-dasharray="3,2" stroke-width="0.3"/>\n')
        if lab:
            parts.append(f'      <text x="{_fmt(sf["x"])}" y="{_fmt(sf["y"] + 4.5)}" font-size="9" font-weight="bold" '
                         f'fill="#1b2631">{_esc(lab)}</text>\n')
        if sf.get("title"):
            parts.append(f'      <text x="{_fmt(sf["x"])}" y="{_fmt(sf["y"] - 1.5)}" font-size="7" '
                         f'fill="#566573">{_esc(sf["title"])}</text>\n')
        parts.append('    </g>\n')
    parts.append('  </g>\n')

    parts.append('  <g id="layer-groups" data-layer="groups">\n')
    for g in drawing["groups"]:
        parts.append(f'    <g id="{_esc(g["id"])}">\n')
        parts.append(f'      <rect x="{_fmt(g["x"])}" y="{_fmt(g["y"])}" width="{_fmt(g["w"])}" height="{_fmt(g["h"])}" '
                     f'fill="none" stroke="#aab7b8" stroke-width="0.4" rx="1.5"/>\n')
        parts.append(f'      <text x="{_fmt(g["x"] + 1)}" y="{_fmt(g["y"] + 3.5)}" font-size="6.5" '
                     f'fill="#566573">{_esc(g["label"])}</text>\n')
        parts.append('    </g>\n')
    parts.append('  </g>\n')

    parts.append('  <g id="layer-edges" data-layer="edges">\n')
    for e in drawing["edges"]:
        marker = f' marker-end="url(#{"barhead" if e["head"] == "bar" else "arrowhead"})"' if e["head"] in ("arrow", "bar") else ""
        dash = ' stroke-dasharray="3,2"' if e.get("dashed") else ""
        parts.append(f'    <g id="{_esc(e["id"])}" data-from="{_esc(e["from"])}" data-to="{_esc(e["to"])}" '
                     f'data-kind="{_esc(e.get("kind", ""))}" data-effect="{_esc(e.get("effect", ""))}">\n')
        parts.append(f'      <line x1="{_fmt(e["x1"])}" y1="{_fmt(e["y1"])}" x2="{_fmt(e["x2"])}" y2="{_fmt(e["y2"])}" '
                     f'stroke="{e["color"]}" stroke-width="{_fmt(e["width_mm"])}"{marker}{dash}/>\n')
        if e.get("label"):
            parts.append(f'      <text x="{_fmt(e["label_x"])}" y="{_fmt(e["label_y"] - 1.2)}" font-size="6" '
                         f'text-anchor="middle" fill="{e["color"]}">{_esc(e["label"])}</text>\n')
        parts.append('    </g>\n')
    parts.append('  </g>\n')

    parts.append('  <g id="layer-entities" data-layer="entities">\n')
    for r in drawing["rects"]:
        shape = r.get("shape", "rect")
        if shape == "ellipse" or shape == "circle":
            tag = "ellipse"
            attrs = f'cx="{_fmt(r["x"] + r["w"] / 2)}" cy="{_fmt(r["y"] + r["h"] / 2)}" rx="{_fmt(r["w"] / 2)}" ry="{_fmt(r["h"] / 2)}"'
        elif shape == "process_box":
            tag = "rect"
            attrs = f'x="{_fmt(r["x"])}" y="{_fmt(r["y"])}" width="{_fmt(r["w"])}" height="{_fmt(r["h"])}" rx="{_fmt(r["rx"])}"'
        else:
            tag = "rect"
            attrs = f'x="{_fmt(r["x"])}" y="{_fmt(r["y"])}" width="{_fmt(r["w"])}" height="{_fmt(r["h"])}" rx="{_fmt(r["rx"])}"'
        parts.append(f'    <g id="{_esc(r["id"])}" data-entity="{_esc(r["entity"])}">\n')
        parts.append(f'      <{tag} {attrs} fill="{r["fill"]}" stroke="{r["stroke"]}" stroke-width="0.5"/>\n')
        parts.append('    </g>\n')
    parts.append('  </g>\n')

    parts.append('  <g id="layer-labels" data-layer="labels">\n')
    for t in drawing["texts"]:
        weight = ' font-weight="bold"' if t.get("weight") == "bold" else ""
        parts.append(f'    <text id="{_esc(t["id"])}" x="{_fmt(t["x"])}" y="{_fmt(t["y"] + 0.8)}" '
                     f'font-size="{_fmt(t["size_pt"], 1)}" text-anchor="{t["anchor"]}"{weight} '
                     f'fill="{t["color"]}">{_esc(t["text"])}</text>\n')
    parts.append('  </g>\n')

    parts.append('  <g id="layer-legend" data-layer="legend">\n')
    legend_rows, nrows = _legend_layout(drawing["legend"], w)
    base_y = h - 3.0
    if drawing["legend"]:
        box_h = nrows * 5.5 + 4.0
        box_w = min(w - 12, 8.0 + sum(len(str(lg["label"])) * 1.55 + 9.0 for lg in drawing["legend"]) + 20.0)
        parts.append(f'    <g id="legend-box">\n'
                     f'      <rect x="6" y="{_fmt(base_y - 2.5 - nrows * 5.5)}" width="{_fmt(box_w)}" '
                     f'height="{_fmt(box_h)}" fill="none" stroke="#cccccc" stroke-width="0.3"/>\n'
                     f'    </g>\n')
    for lg, x, row in legend_rows:
        ly = base_y - row * 5.5
        parts.append(f'    <g id="{_esc(lg["id"])}" data-maps-to="{_esc(lg.get("maps_to", ""))}">\n')
        if lg.get("symbol") == "bar":
            parts.append(f'      <line x1="{_fmt(x)}" y1="{_fmt(ly - 1)}" x2="{_fmt(x + 5)}" y2="{_fmt(ly - 1)}" '
                         f'stroke="{lg["color"]}" stroke-width="1"/>\n'
                         f'      <line x1="{_fmt(x + 5)}" y1="{_fmt(ly - 3)}" x2="{_fmt(x + 5)}" y2="{_fmt(ly + 1)}" '
                         f'stroke="{lg["color"]}" stroke-width="0.8"/>\n')
        elif lg.get("symbol") == "box":
            parts.append(f'      <rect x="{_fmt(x)}" y="{_fmt(ly - 3)}" width="5" height="5" fill="none" '
                         f'stroke="{lg["color"]}" stroke-width="0.6"/>\n')
        else:
            parts.append(f'      <line x1="{_fmt(x)}" y1="{_fmt(ly - 1)}" x2="{_fmt(x + 5)}" y2="{_fmt(ly - 1)}" '
                         f'stroke="{lg["color"]}" stroke-width="1" marker-end="url(#arrowhead)"/>\n')
        parts.append(f'      <text x="{_fmt(x + 6.5)}" y="{_fmt(ly)}" font-size="6.5" fill="#34495e">{_esc(lg["label"])}</text>\n')
        parts.append('    </g>\n')
    parts.append('  </g>\n')
    parts.append('</svg>\n')
    return "".join(parts)


# --------------------------------------------------------------------------- #
# Matplotlib PNG / PDF
# --------------------------------------------------------------------------- #

def _matplotlib_figure(drawing):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.patches import FancyBboxPatch, Ellipse
    w = drawing["canvas"]["w_mm"]
    h = drawing["canvas"]["h_mm"]
    fig, ax = plt.subplots(figsize=(mm_to_in(w), mm_to_in(h)))
    ax.set_xlim(0, w)
    ax.set_ylim(h, 0)  # y inverted to match SVG
    ax.set_aspect("equal")
    ax.axis("off")

    for sf in drawing["subfigures"]:
        ax.add_patch(plt.Rectangle((sf["x"], sf["y"]), sf["w"], sf["h"], fill=False,
                                   edgecolor="#b0b0b0", linestyle=(0, (3, 2)), linewidth=0.4))
        if sf.get("label"):
            ax.text(sf["x"], sf["y"] + 4.0, sf["label"], fontsize=9, fontweight="bold",
                    va="top", ha="left", color="#1b2631")
        if sf.get("title"):
            ax.text(sf["x"], sf["y"] - 1.0, sf["title"], fontsize=6, va="top", ha="left", color="#566573")

    for g in drawing["groups"]:
        ax.add_patch(plt.Rectangle((g["x"], g["y"]), g["w"], g["h"], fill=False,
                                   edgecolor="#aab7b8", linewidth=0.5))
        ax.text(g["x"] + 1, g["y"] + 2.5, g["label"], fontsize=6.5, va="top", color="#566573")

    for e in drawing["edges"]:
        _draw_edge(ax, e)

    for r in drawing["rects"]:
        shape = r.get("shape", "rect")
        if shape in ("ellipse", "circle"):
            ax.add_patch(Ellipse((r["x"] + r["w"] / 2, r["y"] + r["h"] / 2), r["w"], r["h"],
                                 facecolor=r["fill"], edgecolor=r["stroke"], linewidth=0.6))
        elif shape == "process_box":
            ax.add_patch(FancyBboxPatch((r["x"], r["y"]), r["w"], r["h"],
                                        boxstyle=f"round,pad=0,rounding_size={r['rx'] * 0.35}",
                                        facecolor=r["fill"], edgecolor=r["stroke"], linewidth=0.6))
        else:
            ax.add_patch(FancyBboxPatch((r["x"], r["y"]), r["w"], r["h"],
                                        boxstyle=f"round,pad=0,rounding_size={r['rx'] * 0.35}",
                                        facecolor=r["fill"], edgecolor=r["stroke"], linewidth=0.6))

    ha_map = {"start": "left", "end": "right", "middle": "center", "center": "center"}
    for t in drawing["texts"]:
        lines = str(t["text"]).split("\n")
        dy = 0.0
        ha = ha_map.get(t.get("anchor", "center"), "center")
        rot = t.get("rotate", 0)
        for ln in lines:
            ax.text(t["x"], t["y"] + dy, ln, fontsize=t["size_pt"],
                    ha=ha, va="center", rotation=rot,
                    fontweight=t.get("weight", "normal"), color=t["color"])
            dy += t["size_pt"] * 0.42

    for lg in drawing["legend"]:
        pass  # legend is part of SVG; for PNG/PDF draw a compact strip below.
    _draw_legend(ax, drawing)

    return fig, ax


def _draw_edge(ax, e):
    x1, y1, x2, y2 = e["x1"], e["y1"], e["x2"], e["y2"]
    color = e["color"]
    lw = max(e["width_mm"], 0.5)
    ls = (0, (3, 2)) if e.get("dashed") else "-"
    ax.plot([x1, x2], [y1, y2], color=color, linewidth=lw, linestyle=ls, solid_capstyle="round")
    if e["head"] == "arrow":
        _arrowhead(ax, x1, y1, x2, y2, color)
    elif e["head"] == "bar":
        _barhead(ax, x1, y1, x2, y2, color)
    if e.get("label"):
        ax.text(e["label_x"], e["label_y"] - 1.0, e["label"], fontsize=6, ha="center",
                va="bottom", color=color)


def _arrowhead(ax, x1, y1, x2, y2, color):
    dx, dy = x2 - x1, y2 - y1
    L = math.hypot(dx, dy) or 1.0
    ux, uy = dx / L, dy / L
    s = 1.8
    px, py = -uy, ux
    tip = (x2, y2)
    base = (x2 - ux * s * 2.0, y2 - uy * s * 2.0)
    w = s
    ax.fill([tip[0], base[0] + px * w, base[0] - px * w],
            [tip[1], base[1] + py * w, base[1] - py * w], color=color, lw=0)


def _barhead(ax, x1, y1, x2, y2, color):
    dx, dy = x2 - x1, y2 - y1
    L = math.hypot(dx, dy) or 1.0
    ux, uy = dx / L, dy / L
    px, py = -uy, ux
    s = 1.4
    ax.plot([x2 - px * s, x2 + px * s], [y2 - py * s, y2 + py * s], color=color, linewidth=1.2)


def _draw_legend(ax, drawing):
    if not drawing["legend"]:
        return
    w = drawing["canvas"]["w_mm"]
    h = drawing["canvas"]["h_mm"]
    from matplotlib.patches import Rectangle
    legend_rows, nrows = _legend_layout(drawing["legend"], w)
    base_y = h - 2.5
    for lg, x, row in legend_rows:
        ly = base_y - row * 5.5
        ax.plot([x, x + 5], [ly, ly], color=lg["color"], linewidth=1)
        if lg.get("symbol") == "bar":
            ax.plot([x + 5, x + 5], [ly - 1.2, ly + 1.2], color=lg["color"], linewidth=0.8)
        elif lg.get("symbol") == "box":
            ax.add_patch(Rectangle((x, ly - 1.2), 5, 2.4, fill=False, edgecolor=lg["color"], linewidth=0.5))
        ax.text(x + 6.5, ly, lg["label"], fontsize=6.5, va="center", color="#34495e")


def render_png(drawing, path, dpi=300):
    fig, ax = _matplotlib_figure(drawing)
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=dpi, bbox_inches="tight", facecolor="white", pad_inches=0.02)
    import matplotlib.pyplot as plt
    plt.close(fig)
    return str(path)


def render_pdf(drawing, path):
    import matplotlib
    matplotlib.rcParams["pdf.fonttype"] = 42  # embed TrueType fonts
    fig, ax = _matplotlib_figure(drawing)
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, format="pdf", bbox_inches="tight", facecolor="white", pad_inches=0.02)
    import matplotlib.pyplot as plt
    plt.close(fig)
    return str(path)


def write_svg(drawing, path, title="schematic"):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    svg = drawing_to_svg(drawing, title=title)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(svg)
    return str(path)


# --------------------------------------------------------------------------- #
# Checks
# --------------------------------------------------------------------------- #

def _seg_intersect(p1, p2, p3, p4):
    """Return True if segments p1-p2 and p3-p4 cross (excluding shared endpoints)."""
    def cross(o, a, b):
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])
    def onseg(a, b, p):
        return (min(a[0], b[0]) - 1e-6 <= p[0] <= max(a[0], b[0]) + 1e-6 and
                min(a[1], b[1]) - 1e-6 <= p[1] <= max(a[1], b[1]) + 1e-6)
    d1 = cross(p3, p4, p1)
    d2 = cross(p3, p4, p2)
    d3 = cross(p1, p2, p3)
    d4 = cross(p1, p2, p4)
    if ((d1 > 0 and d2 < 0) or (d1 < 0 and d2 > 0)) and ((d3 > 0 and d4 < 0) or (d3 < 0 and d4 > 0)):
        return True
    if abs(d1) < 1e-9 and onseg(p3, p4, p1):
        return True
    if abs(d2) < 1e-9 and onseg(p3, p4, p2):
        return True
    if abs(d3) < 1e-9 and onseg(p1, p2, p3):
        return True
    if abs(d4) < 1e-9 and onseg(p1, p2, p4):
        return True
    return False


def run_checks(drawing, model):
    checks = {"pass": [], "warn": [], "fail": []}
    w = drawing["canvas"]["w_mm"]
    h = drawing["canvas"]["h_mm"]
    min_pt = drawing["font"].get("min_pt", 6)

    # 1. reverse arrows / cycles / self-loops
    rel_by_key = {}
    for e in drawing["edges"]:
        key = frozenset((e["from"], e["to"]))
        rel_by_key.setdefault(key, []).append(e)
    for key, es in rel_by_key.items():
        if len(es) > 1:
            kinds = {(e["from"], e["to"]) for e in es}
            if len(kinds) > 1:
                checks["warn"].append(f"bidirectional pair {sorted(key)}: possible accidental reversed arrow")
    for e in drawing["edges"]:
        if e["from"] == e["to"]:
            checks["fail"].append(f"self-loop edge {e['id']}")
        if e["effect"] == "inhibition" and e["head"] != "bar":
            checks["fail"].append(f"inhibition edge {e['id']} rendered as arrow, not T-bar")
        if e["effect"] in ("activation", "phosphorylation", "leads_to") and e["head"] != "arrow":
            checks["fail"].append(f"activating edge {e['id']} rendered without arrowhead")

    # 2. crossings
    edges = drawing["edges"]
    crossings = []
    for i in range(len(edges)):
        for j in range(i + 1, len(edges)):
            a, b = edges[i], edges[j]
            ends = {a["from"], a["to"], b["from"], b["to"]}
            if len(ends) < 4:
                continue  # share an endpoint; not counted
            if _seg_intersect((a["x1"], a["y1"]), (a["x2"], a["y2"]),
                              (b["x1"], b["y1"]), (b["x2"], b["y2"])):
                crossings.append((a["id"], b["id"]))
    if crossings:
        checks["warn"].append(f"{len(crossings)} edge crossing(s): {crossings[:6]}")
    else:
        checks["pass"].append("no edge crossings")

    # 3. out of frame
    oob = []
    for r in drawing["rects"]:
        if r["x"] < 0 or r["y"] < 0 or r["x"] + r["w"] > w or r["y"] + r["h"] > h:
            oob.append(r["id"])
    for e in drawing["edges"]:
        if any(v < 0 or (idx % 2 == 0 and v > w) or (idx % 2 == 1 and v > h)
               for idx, v in enumerate([e["x1"], e["y1"], e["x2"], e["y2"]])):
            oob.append(e["id"])
    if oob:
        checks["fail"].append(f"out-of-frame objects: {oob[:8]}")
    else:
        checks["pass"].append("all objects within canvas")

    # 4. readability (font size, label fit)
    small = []
    for t in drawing["texts"]:
        if t["size_pt"] < min_pt:
            small.append(t["id"])
    if small:
        checks["warn"].append(f"labels below min_pt={min_pt}: {small[:8]}")
    for r in drawing["rects"]:
        if r["w"] < 4 or r["h"] < 3:
            checks["warn"].append(f"entity box too small: {r['id']} {r['w']:.1f}x{r['h']:.1f} mm")
    # overlap of entity boxes (skip containment pairs: child is inside its parent)
    containment = set()
    for r in model.get("relationships", []):
        if r.get("kind") == "containment":
            containment.add((r["from"], r["to"]))
    for e in model.get("entities", []):
        if e.get("parent"):
            containment.add((e["parent"], e["id"]))
    rects = drawing["rects"]
    overlaps = []
    for i in range(len(rects)):
        for j in range(i + 1, len(rects)):
            a, b = rects[i], rects[j]
            if (a.get("entity"), b.get("entity")) in containment or \
               (b.get("entity"), a.get("entity")) in containment:
                continue
            if _overlap(a, b):
                overlaps.append((a["id"], b["id"]))
    if overlaps:
        checks["warn"].append(f"{len(overlaps)} overlapping entity box(es): {overlaps[:6]}")
    else:
        checks["pass"].append("no entity overlap")

    # 5. legend/source mapping
    legend_maps = [lg.get("maps_to", "") for lg in drawing["legend"]]
    for e in drawing["edges"]:
        eff = f"effect={e['effect']}"
        if e["effect"] != "none" and eff not in legend_maps and not any(lg.startswith("effect=") for lg in legend_maps):
            checks["warn"].append(f"edge {e['id']} effect '{e['effect']}' has no legend item")
    missing_src = []
    for ent in model.get("entities", []):
        if not ent.get("source"):
            missing_src.append(f"entity:{ent['id']}")
    for rel in model.get("relationships", []):
        if not rel.get("source"):
            missing_src.append(f"relation:{rel['id']}")
    if missing_src:
        checks["warn"].append(f"missing provenance for: {missing_src[:8]}")
    else:
        checks["pass"].append("all entities/relationships carry provenance")

    summary = {"pass": len(checks["pass"]), "warn": len(checks["warn"]), "fail": len(checks["fail"])}
    checks["summary"] = summary
    return checks


def _overlap(a, b):
    return not (a["x"] + a["w"] <= b["x"] or b["x"] + b["w"] <= a["x"] or
                a["y"] + a["h"] <= b["y"] or b["y"] + b["h"] <= a["y"])


def validate_svg(path):
    try:
        tree = ET.parse(path)
        root = tree.getroot()
        tag = root.tag
        if not (tag.endswith("svg") or tag == "{http://www.w3.org/2000/svg}svg"):
            return {"valid": False, "error": f"root tag is {tag}"}
        return {"valid": True, "layers": len(root.findall(".//{http://www.w3.org/2000/svg}g"))}
    except ET.ParseError as exc:
        return {"valid": False, "error": str(exc)}
