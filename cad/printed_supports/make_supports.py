"""3D-printed cradles and sheet posts that go under the acrylic covers.

Each part gets a low open frame (a "cradle") that is glued to the case floor and keeps the part
from sliding. Posts glued to the floor hold up the acrylic sheet, one under every M3 hole that
cad/acrylic_covers/make_covers.py puts in the sheet, so the two scripts always agree.

    python cad/printed_supports/make_supports.py                    # planner example layout
    python cad/printed_supports/make_supports.py --layout my.json   # your "Copy layout JSON" export

Writes:
    out/stl/<half>_<part>_cradle.stl   one per part
    out/stl/sheet_post.stl             one file; print the quantity in out/print_list.md
    out/print_list.md                  what to order: files, quantities, sizes, plastic estimate
    out/placement.png                  where each piece is glued, drawn like the cover preview

Layout, case size, sheet thickness and hole positions come from make_covers.py.
Needs shapely, matplotlib, trimesh, manifold3d.
"""
import argparse
import json
import re
import sys
from pathlib import Path

import numpy as np
import trimesh
from manifold3d import CrossSection, FillRule, Manifold
from shapely.geometry import MultiPolygon, Point, box

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "acrylic_covers"))
import make_covers as mc  # noqa: E402  (shares layout, case and hole logic with the covers)

# ---------------------------------------------------------------- settings
CRADLE_CLEAR = 0.6     # gap between the part and the cradle wall, per side
CRADLE_WALL = 2.4      # wall thickness (6 perimeters at 0.4 mm nozzle)
CRADLE_H_MAX = 8.0     # cradle height = part height - 2, clamped to these
CRADLE_H_MIN = 3.0
CRADLE_R = 1.5         # outer corner radius
NOTCH_MIN_SIDE = 40.0  # sides at least this long get a finger/cable notch in the middle
NOTCH_W = 18.0         # notch width (capped at 40 % of the side)
NOTCH_FLOOR = 1.2      # wall left below a notch, so the frame stays one piece
POST_D = 8.0           # post column
POST_FOOT_D = 13.0     # glue foot
POST_FOOT_H = 1.5
POST_PILOT_D = 2.5     # M3 self-tapping screw. 4.0 for an M3 heat-set insert
POST_PILOT_DEPTH = 10.0
POST_KEEP = 0.4        # cradles are trimmed this far clear of a post foot
BED = 220.0            # print bed limit, for the size warning
DENSITY = 1.24         # g/cm3, PLA (PETG 1.27)
SEG = 48

OUT = Path(__file__).resolve().parent / "out"


def slug(name):
    return re.sub(r"[^a-z0-9]+", "_", name.lower().split("(")[0]).strip("_")[:24]


def cradle_height(it):
    return min(CRADLE_H_MAX, max(CRADLE_H_MIN, it["h"] - 2.0))


def to_cs(geom):
    """shapely (Multi)Polygon -> manifold CrossSection."""
    polys = geom.geoms if isinstance(geom, MultiPolygon) else [geom]
    rings = []
    for p in polys:
        rings.append(np.asarray(p.exterior.coords)[:-1])
        rings += [np.asarray(r.coords)[:-1] for r in p.interiors]
    return CrossSection(rings, FillRule.EvenOdd)


def to_tri(m):
    mesh = m.to_mesh()
    return trimesh.Trimesh(vertices=np.asarray(mesh.vert_properties)[:, :3],
                           faces=np.asarray(mesh.tri_verts), process=False)


def interior(case):
    """The case floor the pieces sit on, minus the handle recess."""
    W, D = case["W"], case["D"]
    g = box(0, 0, W, D).buffer(-mc.CORNER_R, join_style="mitre").buffer(mc.CORNER_R)
    if case["handleW"] > 0 and case["handleStart"] < D:
        hw = case["handleW"]
        g = g.difference(box((W - hw) / 2, case["handleStart"], (W + hw) / 2, D + 5))
    return g


def post_solid(h):
    col = Manifold.cylinder(h, POST_D / 2, POST_D / 2, SEG)
    foot = Manifold.cylinder(POST_FOOT_H, POST_FOOT_D / 2, POST_FOOT_D / 2, SEG)
    pilot = Manifold.cylinder(POST_PILOT_DEPTH + 0.01, POST_PILOT_D / 2, POST_PILOT_D / 2, SEG) \
        .translate([0, 0, h - POST_PILOT_DEPTH])
    return (col + foot) - pilot


def cradle_ring(it, W, floor, post_keepouts, log, half):
    """2D cradle wall in case coords (x from left wall, y from hinge wall)."""
    inner = mc.footprint(it, W).buffer(CRADLE_CLEAR, join_style="mitre")
    outer = inner.buffer(CRADLE_WALL - CRADLE_R, join_style="mitre").buffer(CRADLE_R)
    ring = outer.difference(inner).intersection(floor)          # open where the case wall is
    for k in post_keepouts:
        if ring.intersects(k):
            ring = ring.difference(k)
            log.append(f"  {half}: {it['name']} cradle trimmed around a sheet post")
    return ring, inner


def cradle_solid(ring, inner, h):
    """Extrude the wall and cut finger / cable notches in the middle of each long-enough side."""
    solid = to_cs(ring).extrude(h)
    x0, y0, x1, y1 = inner.bounds
    t = CRADLE_WALL + 1
    for side, length in (("x", x1 - x0), ("y", y1 - y0)):
        if length < NOTCH_MIN_SIDE or h - NOTCH_FLOOR < 1.5:
            continue
        nw = min(NOTCH_W, 0.4 * length)
        if side == "x":
            c = (x0 + x1) / 2
            cuts = [box(c - nw / 2, y0 - t, c + nw / 2, y0 + 0.01), box(c - nw / 2, y1 - 0.01, c + nw / 2, y1 + t)]
        else:
            c = (y0 + y1) / 2
            cuts = [box(x0 - t, c - nw / 2, x0 + 0.01, c + nw / 2), box(x1 - 0.01, c - nw / 2, x1 + t, c + nw / 2)]
        for cut in cuts:
            solid -= to_cs(cut).extrude(h).translate([0, 0, NOTCH_FLOOR])
    return solid


def build(half, case, items, log):
    W, D = case["W"], case["D"]
    res = mc.build_sheet(half, case, items, [])
    holes = [(x, D - y) if half in mc.FLIP_V else (x, y) for x, y in res["holes"]]
    post_h = res["under"]
    keepouts = [Point(p).buffer(POST_FOOT_D / 2 + POST_KEEP) for p in holes]
    floor = interior(case)

    mine = [i for i in items if i["half"] == half]
    if case.get("seat") == "rim":
        log.append(f"  !! {half}: parts are seated at the rim - no cradles made")
        mine = []
    # biggest part first; a smaller neighbour's cradle that runs into it gives up that bit of
    # wall, so the two share one wall
    mine.sort(key=lambda i: i["w"] * i["d"], reverse=True)
    pieces, placed = [], []
    for it in mine:
        ring, inner = cradle_ring(it, W, floor, keepouts, log, half)
        part = mc.footprint(it, W)
        for o in pieces:
            if ring.intersection(o["ring"]).area > 0.01:
                ring = ring.difference(o["ring"].buffer(0.01))
                log.append(f"  {half}: {it['name']} shares a wall with {o['name']}")
            if o["ring"].intersection(part).area > 0.01 or o["part"].intersects(part):
                log.append(f"  !! {half}: {it['name']} runs into {o['name']} or its cradle wall - "
                           f"move a part in the planner")
        h = cradle_height(it)
        solid = cradle_solid(ring, inner, h) if not ring.is_empty else None
        if solid is None or solid.is_empty():
            log.append(f"  !! {half}: no room for a cradle around {it['name']}")
            continue
        n = len(solid.decompose())
        if n > 1:
            log.append(f"  {half}: {it['name']} cradle prints as {n} separate pieces "
                       f"(case wall / recess / posts / neighbours split it) - glue each")
        bx0, by0, _, _ = ring.bounds
        pieces.append(dict(name=it["name"], file=f"{half}_{slug(it['name'])}_cradle.stl",
                           ring=ring, solid=solid.translate([-bx0, -by0, 0]), h=h, part=part))
    return dict(pieces=pieces, holes=holes, post_h=post_h)


def write_preview(path, results, case):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    W, D = case["W"], case["D"]
    fig, axes = plt.subplots(1, 2, figsize=(16, 8.6))
    for ax, (half, r) in zip(axes, results.items()):
        flip = half in mc.FLIP_V
        fy = (lambda y: D - y) if flip else (lambda y: y)
        fl = interior(case)
        for g in (fl.geoms if isinstance(fl, MultiPolygon) else [fl]):
            xs, ys = g.exterior.xy
            ax.fill(xs, [fy(y) for y in ys], fc="#f3f3f3", ec="#999", lw=1)
        for p in r["pieces"]:
            x0, y0, x1, y1 = p["part"].bounds
            for g in (p["ring"].geoms if isinstance(p["ring"], MultiPolygon) else [p["ring"]]):
                xs, ys = g.exterior.xy
                ax.fill(xs, [fy(y) for y in ys], fc="#f0a040", ec="#a05000", lw=0.6)
                for hole in g.interiors:
                    xs, ys = hole.xy
                    ax.fill(xs, [fy(y) for y in ys], fc="white", ec="#a05000", lw=0.6)
            ax.add_patch(plt.Rectangle((x0, min(fy(y0), fy(y1))), x1 - x0, y1 - y0,
                                       fill=False, ls="--", lw=0.8, ec="#666"))
            dist = lambda v: "against the" if v <= 0.05 else f"{v:.1f} mm from"
            ax.text((x0 + x1) / 2, fy((y0 + y1) / 2),
                    f"{p['name']}\ncradle {p['h']:g} mm tall\n"
                    f"inside edge {dist(x0 - CRADLE_CLEAR)} left wall,\n"
                    f"{dist(y0 - CRADLE_CLEAR)} hinge wall",
                    ha="center", va="center", fontsize=6.5)
        for n, (x, y) in enumerate(r["holes"], 1):
            ax.add_patch(plt.Circle((x, fy(y)), POST_FOOT_D / 2, fc="#5aa0e0", ec="#1060a0", lw=0.8))
            ax.text(x, fy(y), f"P{n}", ha="center", va="center", fontsize=6.5, color="white", weight="bold")
        ax.text(W / 2, D + 4 if flip else -6, "HINGE EDGE", ha="center", va="center", fontsize=8, weight="bold")
        ax.set_title(f"{half.upper()}: {len(r['pieces'])} cradles (orange), {len(r['holes'])} sheet posts "
                     f"(blue, {r['post_h']:g} mm tall)", fontsize=10)
        ax.set_xlim(-5, W + 5)
        ax.set_ylim(D + 8, -12)
        ax.set_aspect("equal")
        ax.set_xticks(range(0, int(W) + 1, 25))
        ax.set_yticks(range(0, int(D) + 1, 25))
        ax.grid(alpha=0.25)
    fig.suptitle("CyberDeck printed supports - placement (as seen with the case open flat). "
                 "Dashed = part. Distances in mm, measured inside the case.", fontsize=11)
    fig.tight_layout()
    fig.savefig(path, dpi=110)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--layout", help="Case Planner 'Copy layout JSON' export")
    a = ap.parse_args()

    case, items = dict(mc.DEFAULT_CASE), [dict(i) for i in mc.EXAMPLE]
    source = "planner example layout (all sizes ESTIMATED)"
    if a.layout:
        data = json.loads(Path(a.layout).read_text(encoding="utf-8"))
        case.update(data.get("caseDims", {}))
        items = data["items"]
        source = a.layout

    stl = OUT / "stl"
    stl.mkdir(parents=True, exist_ok=True)
    for f in stl.glob("*.stl"):
        f.unlink()
    log = [f"Layout: {source}"]
    results = {h: build(h, case, items, log) for h in ("lid", "base")}

    rows = []   # (file, qty, size, volume cm3)
    for half, r in results.items():
        for p in r["pieces"]:
            to_tri(p["solid"]).export(stl / p["file"])
            (x0, y0, z0), (x1, y1, z1) = p["solid"].bounding_box()[:3], p["solid"].bounding_box()[3:]
            rows.append((p["file"], 1, (x1 - x0, y1 - y0, z1 - z0), p["solid"].volume() / 1000))
            if max(x1 - x0, y1 - y0) > BED:
                log.append(f"  !! {p['file']} is {max(x1 - x0, y1 - y0):.0f} mm long - bigger than a {BED:g} mm bed")
    n_posts = sum(len(r["holes"]) for r in results.values())
    post_hs = {r["post_h"] for r in results.values() if r["holes"]}
    if n_posts:
        h = post_hs.pop()   # both halves have the same headroom
        post = post_solid(h)
        to_tri(post).export(stl / "sheet_post.stl")
        rows.append(("sheet_post.stl", n_posts, (POST_FOOT_D, POST_FOOT_D, h), post.volume() / 1000))

    total = sum(q * v for _, q, _, v in rows)
    md = ["# Printed supports - print list", "",
          f"Generated from: {source}. Material: PLA or PETG, 0.2 mm layers, 20 % infill, no supports needed.", "",
          "| File | Qty | Size (mm) | Plastic each |", "|---|---|---|---|"]
    for f, q, (sx, sy, sz), v in rows:
        md.append(f"| `stl/{f}` | {q} | {sx:.1f} × {sy:.1f} × {sz:.1f} | {v:.1f} cm³ (~{v * DENSITY:.0f} g solid) |")
    md += ["", f"Total if printed solid: {total:.0f} cm³, about {total * DENSITY:.0f} g. "
               "At 20 % infill the real weight is lower.", "",
           f"Posts: {POST_PILOT_D:g} mm pilot hole, {POST_PILOT_DEPTH:g} mm deep, for M3 self-tapping screws "
           "through the acrylic sheet."]
    (OUT / "print_list.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    write_preview(OUT / "placement.png", results, case)

    for half, r in results.items():
        log.append(f"  {half}: {len(r['pieces'])} cradles, {len(r['holes'])} posts ({r['post_h']:g} mm)")
    unmeasured = [i["name"] for i in items if not i.get("measured")]
    if unmeasured:
        log.append(f"  !! not measured yet: {', '.join(unmeasured)}")
    print("\n".join(log))
    print(f"Wrote {OUT}")


if __name__ == "__main__":
    sys.exit(main())
