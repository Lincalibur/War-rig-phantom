"""Laser-cut acrylic cover sheets for the CyberDeck case (one per half).

Reads a Case Planner layout (the "Copy layout JSON" export from docs/case-planner.html) or
falls back to the planner's built-in example layout, and writes cut files:

    out/lid_cover.svg   out/lid_cover.dxf
    out/base_cover.svg  out/base_cover.dxf
    out/preview.png     (labelled, for checking only - do not send to the laser shop)

Usage:
    python cad/acrylic_covers/make_covers.py                     # example layout
    python cad/acrylic_covers/make_covers.py --layout my.json    # your exported layout

Coordinates follow the planner: x = mm from the case centre line (left negative),
z = mm from the hinge wall. In the drawings the hinge edge is at the TOP.
A flat cut part can be flipped, so the drawings don't need mirroring for the lid.

Needs shapely + matplotlib.
"""
import argparse
import json
import math
import re
import sys
from pathlib import Path

from shapely.geometry import Point, Polygon, box
from functools import reduce


def unary_union(geoms):
    # pairwise fold: shapely.union_all is broken with some numpy builds
    return reduce(lambda a, b: a.union(b), geoms)

# ---------------------------------------------------------------- settings
SHEET_T = 3.0          # acrylic thickness
RECESS = 0.0           # sheet top this far below the rim (0 = flush with rim)
EDGE_GAP = 0.5         # gap between sheet and case wall, per side
CORNER_R = 4.0         # outer corner radius (case inner corners are rounded)
WIN_CLEAR = 1.0        # window = part footprint + this per side
MIN_WEB = 6.0          # acrylic strips thinner than this are cut away (would snap)
INNER_R = 1.0          # inside-corner radius (sharp corners crack acrylic)
HOLE_D = 3.4           # M3 clearance
HOLE_INSET = 7.0       # hole centre from sheet edge
HOLE_KEEPOUT = 4.0     # min acrylic around a hole
CABLE_NOTCH = (40.0, 8.0)   # hinge-edge cable notch (width, depth), centred
VENT = dict(w=2.5, l=14.0, pitch=5.0)
FORCE_WINDOW = re.compile(r"watch|beacon", re.I)      # removable parts: always get a window
VENT_OVER = re.compile(r"charge|boost", re.I)          # parts that get vent slots above them

# Case Planner defaults + example layout (docs/case-planner.html, DEFAULT_CASE / EXAMPLE)
DEFAULT_CASE = dict(W=205, D=190, H=25, handleW=95, handleStart=165, clearance=0.5, seat="floor")
EXAMPLE = [
    dict(name="SPECTRE (carrier PCB + TFT + ESP32)", w=131.7, d=75, h=31, half="lid", x=-35, z=73, rot=0),
    dict(name='SENTINEL (C3 + UNO + 3.5" TFT)', w=88, d=56, h=24, half="lid", x=68, z=80, rot=1),
    dict(name="BEACON watch (C3 + OLED)", w=27, d=33, h=12, half="lid", x=68.5, z=161.5, rot=0),
    dict(name="USB hub in switch case", w=156, d=23, h=42.5, half="lid", x=0, z=12, rot=0),
    dict(name="Grey powerbank", w=138, d=62, h=16, half="base", x=-33, z=42, rot=0),
    dict(name="HONOR powerbank (black)", w=76, d=56, h=16, half="base", x=-61, z=115, rot=0),
    dict(name="Charge/boost module", w=25, d=21, h=6, half="base", x=21, z=85, rot=0),
    dict(name="18650 pack (3 holders glued)", w=77, d=64, h=20, half="base", x=46, z=132, rot=0),
]

OUT = Path(__file__).resolve().parent / "out"


def footprint(it, W):
    """Part footprint in drawing coords (x from left wall, y from hinge)."""
    fw, fd = (it["d"], it["w"]) if it.get("rot") else (it["w"], it["d"])
    cx = it["x"] + W / 2
    return box(cx - fw / 2, it["z"] - fd / 2, cx + fw / 2, it["z"] + fd / 2)


def rounded_box(geom, clear, r):
    """Grow a rectangle by `clear`, with convex corners rounded to r."""
    return geom.buffer(clear - r, join_style="mitre").buffer(r)


def seat_bottom(it, case):
    return max(0.0, case["H"] - it["h"]) if case.get("seat") == "rim" else 0.0


def build_sheet(half, case, items, log):
    W, D, H = case["W"], case["D"], case["H"]
    under = H - RECESS - SHEET_T                 # headroom under this sheet
    outline = box(EDGE_GAP, EDGE_GAP, W - EDGE_GAP, D - EDGE_GAP)
    outline = outline.buffer(-CORNER_R, join_style="mitre").buffer(CORNER_R)

    cuts, labels = [], []

    # handle recess (sticks into the front of both halves)
    if case["handleW"] > 0 and case["handleStart"] < D:
        hw = case["handleW"] + 2 * EDGE_GAP
        cuts.append(box((W - hw) / 2, case["handleStart"] - EDGE_GAP, (W + hw) / 2, D + 5))
        labels.append(("handle recess", W / 2, (case["handleStart"] + D) / 2))

    # cable notch on the hinge edge
    cw, cd = CABLE_NOTCH
    cuts.append(box(W / 2 - cw / 2, -5, W / 2 + cw / 2, EDGE_GAP + cd))

    mine = [i for i in items if i["half"] == half]
    other = [i for i in items if i["half"] != half]

    for it in mine:
        top = seat_bottom(it, case) + it["h"]
        why = None
        if top > under + 1e-6:
            why = f"{it['h']:g} mm tall, {under:g} mm under sheet"
        elif FORCE_WINDOW.search(it["name"]):
            why = "removable"
        if why:
            cuts.append(rounded_box(footprint(it, W), WIN_CLEAR, INNER_R))
            c = footprint(it, W).centroid
            labels.append((f"{it['name']}\n(window: {why})", c.x, c.y))
            log.append(f"  {half}: window for {it['name']} - {why}")

    # parts from the other half that reach past the rim into this half
    for it in other:
        intrude = seat_bottom(it, case) + it["h"] - H
        if intrude > RECESS + 1e-6:
            cuts.append(rounded_box(footprint(it, W), WIN_CLEAR, INNER_R))
            c = footprint(it, W).centroid
            labels.append((f"{it['name']} from {it['half']}\n(pokes {intrude:g} mm past rim)", c.x, c.y))
            log.append(f"  {half}: window for {it['name']} ({it['half']}) - reaches {intrude:g} mm past the rim")
            for mine_it in mine:
                if footprint(mine_it, W).intersects(footprint(it, W)):
                    gap = 2 * H - (seat_bottom(it, case) + it["h"]) - (seat_bottom(mine_it, case) + mine_it["h"])
                    if gap < 0:
                        log.append(f"  !! CLASH: {it['name']} hits {mine_it['name']} by {-gap:g} mm when closed")

    # All cuts are axis-aligned boxes. Any acrylic strip thinner than MIN_WEB would snap,
    # so open it up: extend a cut to the sheet edge, or bridge two cuts that nearly touch.
    sx0, sy0, sx1, sy1 = outline.bounds
    B = [list(c.bounds) for c in cuts]
    for b in B:
        if b[0] - sx0 < MIN_WEB: b[0] = sx0 - 5
        if b[1] - sy0 < MIN_WEB: b[1] = sy0 - 5
        if sx1 - b[2] < MIN_WEB: b[2] = sx1 + 5
        if sy1 - b[3] < MIN_WEB: b[3] = sy1 + 5
    bridges = []
    for i, a in enumerate(B):
        for b in B[i + 1:]:
            lo, hi = max(a[1], b[1]), min(a[3], b[3])           # shared y range -> horizontal gap
            if hi > lo:
                g0, g1 = min(a[2], b[2]), max(a[0], b[0])
                if 0 < g1 - g0 < MIN_WEB:
                    bridges.append([g0 - 0.01, lo, g1 + 0.01, hi])
            lo, hi = max(a[0], b[0]), min(a[2], b[2])           # shared x range -> vertical gap
            if hi > lo:
                g0, g1 = min(a[3], b[3]), max(a[1], b[1])
                if 0 < g1 - g0 < MIN_WEB:
                    bridges.append([lo, g0 - 0.01, hi, g1 + 0.01])
    sheet = outline.difference(unary_union([box(*b) for b in B + bridges]))
    # round inside corners (sharp ones start cracks) and the tips of notches
    sheet = sheet.buffer(INNER_R, join_style="round").buffer(-INNER_R, join_style="round")
    sheet = sheet.buffer(-INNER_R, join_style="round").buffer(INNER_R, join_style="round")
    sheet = sheet.intersection(outline)
    if sheet.geom_type == "MultiPolygon":
        parts = sorted(sheet.geoms, key=lambda g: g.area, reverse=True)
        log.append(f"  !! {half}: sheet splits into {len(parts)} pieces; keeping the biggest")
        sheet = parts[0]

    # vent slots
    vents = []
    for it in mine:
        if not VENT_OVER.search(it["name"]):
            continue
        fp = footprint(it, W)
        x0, y0, x1, y1 = fp.bounds
        n = max(1, int((x1 - x0) // VENT["pitch"]))
        start = (x0 + x1) / 2 - (n - 1) * VENT["pitch"] / 2
        yc = (y0 + y1) / 2
        for k in range(n):
            xc = start + k * VENT["pitch"]
            slot = box(xc - VENT["w"] / 2, yc - VENT["l"] / 2, xc + VENT["w"] / 2, yc + VENT["l"] / 2)
            slot = slot.buffer(-VENT["w"] / 2 + 0.01).buffer(VENT["w"] / 2 - 0.01)
            if sheet.buffer(-2).contains(slot):
                vents.append(slot)
        if vents:
            labels.append((f"vents over {it['name']}", fp.centroid.x, y1 + 4))
        else:
            log.append(f"  {half}: no vents over {it['name']} (it sits under a window already)")

    # mounting holes: corners + edge midpoints, keep those with enough acrylic around
    i = EDGE_GAP + HOLE_INSET
    cand = [(i, i), (W - i, i), (i, D - i), (W - i, D - i),
            (i, D / 2), (W - i, D / 2), (W / 4, i), (3 * W / 4, i),
            (W / 4, D - i), (3 * W / 4, D - i)]
    holes = []
    for x, y in cand:
        p = Point(x, y)
        if sheet.contains(p.buffer(HOLE_D / 2 + HOLE_KEEPOUT)) and all(p.distance(Point(h)) > 20 for h in holes):
            holes.append((x, y))
    if len(holes) < 4:
        log.append(f"  !! {half}: only {len(holes)} mounting holes fit - add supports by hand")

    vents_u = unary_union(vents) if vents else None
    return dict(sheet=sheet, holes=holes, vents=vents, labels=labels, under=under,
                bounds=outline.bounds, vents_u=vents_u)


# ---------------------------------------------------------------- writers
def rings(res):
    """All closed cut paths as lists of (x, y)."""
    out = [list(res["sheet"].exterior.coords)]
    out += [list(r.coords) for r in res["sheet"].interiors]
    out += [list(v.exterior.coords) for v in res["vents"]]
    for x, y in res["holes"]:
        out.append(list(Point(x, y).buffer(HOLE_D / 2, quad_segs=16).exterior.coords))
    return out


def write_svg(path, res, W, D):
    paths = []
    for ring in rings(res):
        d = "M " + " L ".join(f"{x:.3f},{y:.3f}" for x, y in ring[:-1]) + " Z"
        paths.append(f'  <path d="{d}"/>')
    svg = (f'<?xml version="1.0" encoding="UTF-8"?>\n'
           f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}mm" height="{D}mm" viewBox="0 0 {W} {D}">\n'
           f'<!-- CyberDeck acrylic cover, {SHEET_T:g} mm. Units mm, 1:1. Red hairline = cut. -->\n'
           f'<g fill="none" stroke="#FF0000" stroke-width="0.1">\n' + "\n".join(paths) + "\n</g>\n</svg>\n")
    path.write_text(svg, encoding="utf-8")


def write_dxf(path, res, D):
    """Minimal R12 DXF, closed POLYLINEs on layer CUT. Y flipped so hinge is at the top."""
    L = ["0", "SECTION", "2", "ENTITIES"]
    for ring in rings(res):
        L += ["0", "POLYLINE", "8", "CUT", "66", "1", "70", "1"]
        for x, y in ring[:-1]:
            L += ["0", "VERTEX", "8", "CUT", "10", f"{x:.3f}", "20", f"{D - y:.3f}"]
        L += ["0", "SEQEND", "8", "CUT"]
    L += ["0", "ENDSEC", "0", "EOF"]
    path.write_text("\n".join(L) + "\n", encoding="ascii")


def write_preview(path, results, case, items):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.patches import PathPatch
    from matplotlib.path import Path as MPath

    W, D = case["W"], case["D"]
    fig, axes = plt.subplots(1, 2, figsize=(16, 8.6))
    for ax, (half, res) in zip(axes, results.items()):
        # parts underneath (dashed)
        for it in items:
            if it["half"] != half:
                continue
            x0, y0, x1, y1 = footprint(it, W).bounds
            ax.add_patch(plt.Rectangle((x0, y0), x1 - x0, y1 - y0, fill=False, ls="--", lw=0.8, ec="#888"))
        verts, codes = [], []
        for ring in [res["sheet"].exterior] + list(res["sheet"].interiors):
            c = list(ring.coords)
            verts += c
            codes += [MPath.MOVETO] + [MPath.LINETO] * (len(c) - 2) + [MPath.CLOSEPOLY]
        ax.add_patch(PathPatch(MPath(verts, codes), fc="#cfe6f5", ec="#d00", lw=1))
        for v in res["vents"]:
            ax.fill(*v.exterior.xy, fc="white", ec="#d00", lw=0.6)
        for x, y in res["holes"]:
            ax.add_patch(plt.Circle((x, y), HOLE_D / 2, fc="white", ec="#d00", lw=0.8))
        for text, x, y in res["labels"]:
            ax.text(x, y, text, ha="center", va="center", fontsize=7)
        ax.text(W / 2, -6, "HINGE EDGE", ha="center", fontsize=8, weight="bold")
        ax.set_title(f"{half.upper()} cover - {SHEET_T:g} mm acrylic, "
                     f"{W - 2 * EDGE_GAP:g} x {D - 2 * EDGE_GAP:g} mm, {len(res['holes'])} x M3, "
                     f"{res['under']:g} mm headroom", fontsize=10)
        ax.set_xlim(-5, W + 5)
        ax.set_ylim(D + 5, -12)
        ax.set_aspect("equal")
        ax.set_xticks(range(0, int(W) + 1, 25))
        ax.set_yticks(range(0, int(D) + 1, 25))
        ax.grid(alpha=0.25)
    fig.suptitle("CyberDeck acrylic covers - PREVIEW ONLY (send the .svg/.dxf to the cutter). "
                 "Dashed = parts underneath.", fontsize=11)
    fig.tight_layout()
    fig.savefig(path, dpi=110)


# ---------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--layout", help="Case Planner 'Copy layout JSON' export")
    a = ap.parse_args()

    case, items = dict(DEFAULT_CASE), [dict(i) for i in EXAMPLE]
    source = "planner example layout (all sizes ESTIMATED)"
    if a.layout:
        data = json.loads(Path(a.layout).read_text(encoding="utf-8"))
        case.update(data.get("caseDims", {}))
        items = data["items"]
        source = a.layout

    OUT.mkdir(exist_ok=True)
    log = [f"Layout: {source}",
           f"Case inner {case['W']} x {case['D']} x {case['H']} per half; "
           f"sheet {SHEET_T} mm, top {RECESS} mm below rim"]
    results = {}
    for half in ("lid", "base"):
        res = build_sheet(half, case, items, log)
        results[half] = res
        write_svg(OUT / f"{half}_cover.svg", res, case["W"], case["D"])
        write_dxf(OUT / f"{half}_cover.dxf", res, case["D"])
        log.append(f"  {half}: {len(res['holes'])} M3 holes, {len(res['vents'])} vent slots, "
                   f"{len(res['sheet'].interiors)} windows, {res['under']:g} mm headroom")
    unmeasured = [i["name"] for i in items if not i.get("measured")]
    if unmeasured:
        log.append(f"  !! not measured yet: {', '.join(unmeasured)}")
    write_preview(OUT / "preview.png", results, case, items)
    print("\n".join(log))
    print(f"Wrote {OUT}")


if __name__ == "__main__":
    sys.exit(main())
