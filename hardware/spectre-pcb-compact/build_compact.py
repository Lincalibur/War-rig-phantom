#!/usr/bin/env python3
"""Build the compact SPECTRE carrier: placement, routing, GND pours.

Run with KiCad's python:
  "C:\\Program Files\\KiCad\\10.0\\bin\\python.exe" build_compact.py
Nets and footprints are cloned from ../spectre-pcb/spectre.kicad_pcb. This REWRITES
spectre-compact.kicad_pcb, so hand edits to that file are lost on a re-run.
"""
import os, sys, math, heapq, shutil, re, random
import pcbnew
from pcbnew import FromMM as MM, ToMM, VECTOR2I

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, "..", "spectre-pcb")
OUT = os.path.join(HERE, "spectre-compact.kicad_pcb")
LIB = os.path.join(HERE, "spectre.pretty")
G = 0.127                      # routing grid, 2.54 mm = 20 cells
OX, OY = 127.0, 101.6          # board-centre column / J3 pin-1 row, in sheet coords
L, R, T, B = -26.1, 26.1, -12.3, 38.7   # outline relative to (OX, OY)

# ref: (pad1 x, pad1 y, direction from pad 1 to last pad). All on the BACK.
P = {
    "J1": (12.7, -9.652, "d"),     # ESP32 3V3 side, antenna end up
    "J2": (-12.7, -9.652, "d"),    # ESP32 GND side; second column 2.54 further in
    "J8": (18.542, 26.67, "u"),    # expansion
    "J9": (-18.542, -1.27, "d"),   # 5 V in
    "J7": (-18.542, 14.478, "d"),  # GPS lead
    "C5": (-18.542, 5.588, "d"), "C6": (-7.366, 33.274, "r"),
    "D1": (-19.812, 29.464, "r"),
    "R3": (-7.366, 17.526, "r"), "C2": (-7.366, 12.192, "r"), "C3": (-7.366, 5.08, "r"),
    "C4": (-7.366, 23.368, "r"), "R2": (-7.366, 27.686, "r"),
    "C1": (2.032, -6.096, "r"), "R5": (2.032, 4.064, "r"), "R4": (2.032, 10.16, "r"),
    "R1": (2.032, 21.59, "r"), "C7": (3.048, 26.162, "r"), "C8": (3.048, 31.0, "r"),
}
HOLES = {"H1": (-18.542, -7.5), "H2": (18.542, -7.5), "H3": (-18.542, 34.9), "H4": (18.542, 34.9)}


def V(x, y): return VECTOR2I(MM(OX + x), MM(OY + y))
def snap(v): return round(v / G) * G


board = pcbnew.LoadBoard(os.path.join(SRC, "spectre.kicad_pcb"))
for t in list(board.GetTracks()): board.Delete(t)
for z in list(board.Zones()): board.Delete(z)
for d in list(board.GetDrawings()): board.Delete(d)
fps = {f.GetReference(): f for f in board.GetFootprints()}
board.Delete(fps.pop("ANT1"))     # mechanical only; the U.FL pigtail goes to the case wall

# --- J3: mirror the library UNO pattern so a shield plugging in FROM THE FRONT mates.
# KiCad's Arduino_UNO_R3 is a face-down UNO. Here the NC pin ends up top-left.
lib = pcbnew.FootprintLoad(r"C:\Program Files\KiCad\10.0\share\kicad\footprints\Module.pretty",
                           "Arduino_UNO_R3")
libpos = {p.GetNumber(): (ToMM(p.GetPosition().x), ToMM(p.GetPosition().y)) for p in lib.Pads()}
j3 = fps["J3"]
j3.SetOrientationDegrees(0)
j3.SetPosition(V(-24.13, 0))
for it in list(j3.GraphicalItems()): j3.Delete(it)
for p in j3.Pads():
    lx, ly = libpos[p.GetNumber()]
    p.SetPosition(V(ly - 24.13, lx))
    p.SetOrientationDegrees(0)

for ref, (x, y, d) in P.items():
    f = fps[ref]
    if not f.IsFlipped(): f.Flip(f.GetPosition(), pcbnew.FLIP_DIRECTION_LEFT_RIGHT)
    n = sorted(f.Pads(), key=lambda p: int(p.GetNumber()))
    for a in (0, 90, 180, 270):
        f.SetOrientationDegrees(a)
        a0, a1 = n[0].GetPosition(), n[-1].GetPosition()
        dx, dy = a1.x - a0.x, a1.y - a0.y
        got = ("r" if dx > 0 else "l") if abs(dx) > abs(dy) else ("d" if dy > 0 else "u")
        if got == d: break
    else:
        raise SystemExit("no orientation for " + ref)
    f.Move(V(snap(x), snap(y)) - n[0].GetPosition())

# --- J2: duplicate column so both 25.4 and 22.86 mm ESP32 boards fit
for p in list(fps["J2"].Pads()):
    q = pcbnew.PAD(p)
    fps["J2"].Add(q)
    q.SetPosition(p.GetPosition() + VECTOR2I(MM(2.54), 0))
    q.SetNet(p.GetNet())
for p in fps["J2"].Pads():      # boxed in by the dual row: one thermal spoke is not enough
    if p.GetNumber() == "1": p.SetLocalZoneConnection(pcbnew.ZONE_CONNECTION_FULL)
for ref, (x, y) in HOLES.items():
    fps[ref].SetPosition(V(x, y))
    fps[ref].SetAttributes(fps[ref].GetAttributes() | pcbnew.FP_BOARD_ONLY)
# R3-R5 were added to the old board with their two pads swapped versus the schematic
for ref in ("R3", "R4", "R5"):
    a, b = fps[ref].Pads()
    na, nb = a.GetNet(), b.GetNet()
    if a.GetNetname() == "+3V3": a.SetNet(nb); b.SetNet(na)
# values and library ids straight from the schematic, so parity checks are meaningful
for blk in re.split(r'\(symbol\s+(?=\(lib_id)', open(os.path.join(SRC, "spectre.kicad_sch"), encoding="utf-8").read())[1:]:
    prop = dict(re.findall(r'\(property "(Reference|Value|Footprint)"\s+"([^"]*)"', blk))
    f = fps.get(prop.get("Reference"))
    if f and prop.get("Footprint"):
        f.SetValue(prop["Value"]); f.SetFPID(pcbnew.LIB_ID(*prop["Footprint"].split(":")))

# --- silkscreen
CC = pcbnew.GR_TEXT_H_ALIGN_CENTER


def text(s, x, y, layer, size=0.8):
    t = pcbnew.PCB_TEXT(board)
    t.SetText(s); t.SetPosition(V(x, y)); t.SetLayer(layer)
    t.SetTextSize(VECTOR2I(MM(size), MM(size))); t.SetTextThickness(MM(0.12))
    t.SetHorizJustify(CC)
    if layer == pcbnew.B_SilkS: t.SetMirrored(True)
    board.Add(t)


def short(n): return n.replace("TFT_", "").replace("EXP_", "").replace("GPS_", "G").replace("+", "")


for f in fps.values():
    ref = f.GetReference()
    f.Value().SetVisible(False)
    f.Reference().SetVisible(ref[0] in "RC")
    f.Reference().SetTextSize(VECTOR2I(MM(0.8), MM(0.8)))
    f.Reference().SetTextThickness(MM(0.12))
    if ref[0] in "RC":
        ps = [p.GetPosition() for p in f.Pads()]
        dy = MM({"C5": 3.6, "C6": -3.2, "C8": -3.1}.get(ref, 0))
        f.Reference().SetPosition(VECTOR2I(sum(p.x for p in ps) // len(ps), sum(p.y for p in ps) // len(ps) + dy))
for ref in ("J3", "J7", "J8", "J9"):
    for p in fps[ref].Pads():
        n = p.GetNetname()
        if not n or n.startswith("unc"): continue
        x, y = ToMM(p.GetPosition().x) - OX, ToMM(p.GetPosition().y) - OY
        off = 2.3 if ref == "J3" else 3.0
        text(short(n), x + (-off if x > 0 else off), y, pcbnew.F_SilkS if ref == "J3" else pcbnew.B_SilkS)
text("SPECTRE compact", 0, -8.2, pcbnew.F_SilkS, 1.2)
text("TFT THIS SIDE", 0, -1.5, pcbnew.F_SilkS, 1.0)
text("ESP32 antenna end", 0, -10.6, pcbnew.B_SilkS)
text("ESP32 USB end", 0, 36.6, pcbnew.B_SilkS)


# --- outline (2 mm corner radius)
def edge(shape):
    shape.SetLayer(pcbnew.Edge_Cuts); shape.SetWidth(MM(0.1)); board.Add(shape)


def seg(x1, y1, x2, y2):
    s = pcbnew.PCB_SHAPE(board); s.SetShape(pcbnew.SHAPE_T_SEGMENT)
    s.SetStart(V(x1, y1)); s.SetEnd(V(x2, y2)); edge(s)


def arc(a, m, b):
    s = pcbnew.PCB_SHAPE(board); s.SetShape(pcbnew.SHAPE_T_ARC)
    s.SetArcGeometry(V(*a), V(*m), V(*b)); edge(s)


r = 2.0
k = r * (1 - math.sqrt(.5))
seg(L+r, T, R-r, T); seg(R, T+r, R, B-r); seg(R-r, B, L+r, B); seg(L, B-r, L, T+r)
arc((L, T+r), (L+k, T+k), (L+r, T)); arc((R-r, T), (R-k, T+k), (R, T+r))
arc((R, B-r), (R-k, B-k), (R-r, B)); arc((L+r, B), (L+k, B-k), (L, B-r))

# ================= router: negotiated-congestion A* on a 2-layer grid =================
X0, Y0 = math.floor(L/G), math.floor(T/G)
W, H = math.ceil(R/G) - X0 + 1, math.ceil(B/G) - Y0 + 1
N = W * H
CLR, EDGE = 0.25, 0.5
HS, HP, VR = 0.125, 0.4, 0.4           # signal half-width, power half-width, via radius


def cell(x, y): return (round(y/G) - Y0) * W + (round(x/G) - X0)
def xy(i): return ((i % W) + X0) * G, ((i // W) + Y0) * G


pads = []
for f in board.GetFootprints():
    for p in f.Pads():
        s = p.GetSize()
        pads.append((ToMM(p.GetPosition().x)-OX, ToMM(p.GetPosition().y)-OY, ToMM(s.x)/2, ToMM(s.y)/2,
                     p.GetNetname(), f.GetReference(), p.GetOrientation().AsDegrees(), p.GetShape()))


def build_static(rad):
    """cell -> set of pad nets that block it ('' blocks every net)"""
    out = [None] * N
    for i in range(N):
        x, y = xy(i)
        if min(x-L, R-x, y-T, B-y) < EDGE+rad: out[i] = {""}
        elif (x < L+r or x > R-r) and (y < T+r or y > B-r):
            cx, cy = (L+r if x < 0 else R-r), (T+r if y < 10 else B-r)
            if math.hypot(x-cx, y-cy) > r-EDGE-rad: out[i] = {""}
    for (x, y, a, b, net, ref, ang, sh) in pads:
        if round(ang) % 180 == 90: a, b = b, a
        hole = ref.startswith("H")
        c = CLR
        if hole: a = b = 3.3; c = 0     # keep copper out from under the screw head
        m = max(a, b) + rad + c + G
        for gy in range(int((y-m)/G)-1, int((y+m)/G)+2):
            for gx in range(int((x-m)/G)-1, int((x+m)/G)+2):
                ux, uy = gx-X0, gy-Y0
                if not (0 <= ux < W and 0 <= uy < H): continue
                px, py = abs(gx*G-x), abs(gy*G-y)
                q = 0 if (sh in (pcbnew.PAD_SHAPE_RECTANGLE, pcbnew.PAD_SHAPE_ROUNDRECT) and not hole) else min(a, b)
                d = math.hypot(max(px-(a-q), 0), max(py-(b-q), 0)) - q
                if d < rad + c - 1e-3:
                    i = uy*W+ux
                    if out[i] is None: out[i] = set()
                    out[i].add("" if hole else net)
    return out


ST = {"S": build_static(HS), "P": build_static(HP)}
PADCELL = {i for i in range(N) if ST["P"][i]}      # vias stay off every pad, own net included


def disc(rad):
    k = int(rad/G)+1
    return [(dx, dy) for dx in range(-k, k+1) for dy in range(-k, k+1) if math.hypot(dx, dy)*G < rad-1e-3]


DISC = {(h, w): disc(h + CLR + w) for h in (HS, HP) for w in (HS, HP)}
occ = {"S": [0]*(2*N), "P": [0]*(2*N)}
hist = [0.0]*(2*N)
POWER = {"+5V", "+3V3"}


def stamps(net):
    hw = HP if net in POWER else HS
    out = {"S": set(), "P": set()}
    for c in route[net]["cells"]:
        l, i = divmod(c, N); x, y = i % W, i // W
        for k, w in (("S", HS), ("P", HP)):
            for dx, dy in DISC[(hw, w)]:
                if 0 <= x+dx < W and 0 <= y+dy < H: out[k].add(l*N + (y+dy)*W + x+dx)
    for i in route[net]["vias"]:
        x, y = i % W, i // W
        for k, w in (("S", HS), ("P", HP)):
            for dx, dy in DISC[(VR, w)]:
                if 0 <= x+dx < W and 0 <= y+dy < H:
                    j = (y+dy)*W+x+dx
                    out[k].add(j); out[k].add(N+j)
    return out


def stamp(net, s):
    for k in "SP":
        o = occ[k]
        for c in route[net]["stamp"][k]: o[c] += s


nets = {}
for p in pads:
    if p[4] and not p[5].startswith("H"): nets.setdefault(p[4], []).append(cell(p[0], p[1]))
nets = {n: c for n, c in nets.items() if len(set(c)) > 1}
route = {n: dict(cells=set(), vias=set(), segs=[], stamp={"S": set(), "P": set()}) for n in nets}
SQ = [(dx, dy, dy*W+dx, 1.414 if dx and dy else 1.0)
      for dx in (-1, 0, 1) for dy in (-1, 0, 1) if dx or dy]


def route_net(net, pf):
    kind = "P" if net in POWER else "S"
    st, o, ocp = ST[kind], occ[kind], occ["P"]
    todo = sorted(set(nets[net])); tree = {todo[0], todo[0]+N}; todo = set(todo[1:])
    res = dict(cells=set(), vias=set(), segs=[])
    own = {net}
    while todo:
        bx0, bx1 = min(t % W for t in todo), max(t % W for t in todo)
        by0, by1 = min(t // W for t in todo), max(t // W for t in todo)

        def h(i):
            x, y = i % W, i // W
            ax = bx0-x if x < bx0 else (x-bx1 if x > bx1 else 0)
            ay = by0-y if y < by0 else (y-by1 if y > by1 else 0)
            return (ax+ay) - 0.586*min(ax, ay)
        g = {c: 0.0 for c in tree}; par = {c: -1 for c in tree}; done = set()
        pq = [(h(c % N), c) for c in tree]; heapq.heapify(pq); end = None
        while pq:
            _, c = heapq.heappop(pq)
            if c in done: continue
            done.add(c); l, i = divmod(c, N)
            if i in todo: end = c; break
            gc = g[c]; x, y = i % W, i // W
            for dx, dy, di, cst in SQ:
                if not (0 <= x+dx < W and 0 <= y+dy < H): continue
                j = i+di; s = st[j]
                if s and s != own: continue
                n = l*N+j
                if n in done: continue
                q = gc + cst*(1+hist[n]) + o[n]*pf
                if q < g.get(n, 1e18): g[n] = q; par[n] = c; heapq.heappush(pq, (q+h(j), n))
            if i not in PADCELL:
                n = (1-l)*N+i
                if n not in done:
                    q = gc + 12 + (ocp[i]+ocp[N+i])*pf*2
                    if q < g.get(n, 1e18): g[n] = q; par[n] = c; heapq.heappush(pq, (q+h(i), n))
        if end is None:
            print("UNROUTABLE", net, [xy(t) for t in todo]); return None
        path = [end]
        while par[path[-1]] != -1: path.append(par[path[-1]])
        for a, b in zip(path, path[1:]):
            if a % N == b % N: res["vias"].add(a % N)
            else: res["segs"].append((a, b))
        res["cells"].update(path); tree.update(path)
        for c in path:                      # every pad of the net the path touched is connected
            if c % N in todo: todo.discard(c % N); tree.update((c % N, c % N+N))
    return res


def conflicts(net):
    kind = "P" if net in POWER else "S"; bad = 0
    for c in route[net]["cells"]:
        if occ[kind][c] > 0: bad += 1; hist[c] += 0.4
    for i in route[net]["vias"]:
        if occ["P"][i] + occ["P"][N+i] > 0: bad += 1; hist[i] += 0.4; hist[N+i] += 0.4
    return bad


order = sorted(nets, key=lambda n: (not n.startswith("unc"), n not in POWER, n))
todo = list(order); random.seed(1); ok = False
for it in range(40):
    pf = min(0.4 * 1.35**it, 400)
    for n in todo:
        stamp(n, -1); res = route_net(n, pf)
        if res is None: sys.exit(1)
        route[n].update(res); route[n]["stamp"] = stamps(n); stamp(n, 1)
    bad = {}
    for n in order:
        stamp(n, -1); b = conflicts(n); stamp(n, 1)
        if b: bad[n] = b
    print("iter", it, "conflicting nets", len(bad), sum(bad.values()), sorted(bad)[:8], flush=True)
    if not bad: ok = True; break
    todo = list(bad); random.shuffle(todo)
print("ROUTED" if ok else "NOT CONVERGED")

for n in nets:
    w = MM(2*HP if n in POWER else 2*HS); code = board.FindNet(n); runs = []
    for a, b in route[n]["segs"]:           # merge collinear steps
        l = a // N; pa, pb = (a % N % W, a % N // W), (b % N % W, b % N // W)
        d = (pb[0]-pa[0], pb[1]-pa[1])
        if runs and runs[-1][0] == l and runs[-1][2] == pa and runs[-1][3] == d: runs[-1][2] = pb
        else: runs.append([l, pa, pb, d])
    for l, a, b, _ in runs:
        t = pcbnew.PCB_TRACK(board); t.SetWidth(w); t.SetLayer(pcbnew.F_Cu if l == 0 else pcbnew.B_Cu)
        t.SetStart(V((a[0]+X0)*G, (a[1]+Y0)*G)); t.SetEnd(V((b[0]+X0)*G, (b[1]+Y0)*G))
        t.SetNet(code); board.Add(t)
    for i in route[n]["vias"]:
        v = pcbnew.PCB_VIA(board); v.SetPosition(V(*xy(i))); v.SetWidth(MM(0.8)); v.SetDrill(MM(0.4))
        v.SetNet(code); board.Add(v)

# --- GND pours + stitching vias wherever both layers are free
gnd = board.FindNet("GND"); pos = []
for i in range(N):
    if i in PADCELL or occ["P"][i] or occ["P"][N+i]: continue
    x, y = xy(i)
    if all(math.hypot(x-a, y-b) >= 4.0 for a, b in pos): pos.append((x, y))
for x, y in pos:
    v = pcbnew.PCB_VIA(board); v.SetPosition(V(x, y)); v.SetWidth(MM(0.8)); v.SetDrill(MM(0.4))
    v.SetNet(gnd); board.Add(v)
for layer in (pcbnew.F_Cu, pcbnew.B_Cu):
    z = pcbnew.ZONE(board); z.SetLayer(layer); z.SetNet(gnd)
    z.SetLocalClearance(MM(0.3)); z.SetMinThickness(MM(0.25))
    z.SetThermalReliefGap(MM(0.3)); z.SetThermalReliefSpokeWidth(MM(0.5))
    z.SetIslandRemovalMode(pcbnew.ISLAND_REMOVAL_MODE_ALWAYS)
    z.AddPolygon(pcbnew.VECTOR_VECTOR2I([V(L+.5, T+.5), V(R-.5, T+.5), V(R-.5, B-.5), V(L+.5, B-.5)]))
    board.Add(z)

# --- custom footprints -> project library, schematic copy pointing at them
shutil.rmtree(LIB, ignore_errors=True); os.makedirs(LIB)
for ref, name in (("J3", "TFT_UNO_Shield_FromFront"), ("J2", "ESP32_Row_Dual_1x19")):
    f = fps[ref]; f.SetFPID(pcbnew.LIB_ID("spectre", name))
    c = pcbnew.FOOTPRINT(f)
    if c.IsFlipped(): c.Flip(c.GetPosition(), pcbnew.FLIP_DIRECTION_LEFT_RIGHT)
    c.SetOrientationDegrees(0); c.SetPosition(VECTOR2I(0, 0)); c.SetReference("REF**")
    for p in c.Pads(): p.SetNetCode(0)
    pcbnew.PCB_IO_MGR.FindPlugin(pcbnew.PCB_IO_MGR.KICAD_SEXP).FootprintSave(LIB, c)
with open(os.path.join(HERE, "fp-lib-table"), "w") as fh:
    fh.write('(fp_lib_table\n  (version 7)\n  (lib (name "spectre")(type "KiCad")'
             '(uri "${KIPRJMOD}/spectre.pretty")(options "")(descr ""))\n)\n')
sch = open(os.path.join(SRC, "spectre.kicad_sch"), encoding="utf-8").read()
sch = sch.replace('(project "spectre"', '(project "spectre-compact"')


def fix_fp(m):
    s = m.group(0)
    if '"Reference" "J3"' in s:
        return s.replace('"Module:Arduino_UNO_R3"', '"spectre:TFT_UNO_Shield_FromFront"')
    if '"Reference" "J2"' in s:
        return s.replace("Connector_PinSocket_2.54mm:PinSocket_1x19_P2.54mm_Vertical", "spectre:ESP32_Row_Dual_1x19")
    return s


sch = re.sub(r'\(symbol\s+\(lib_id.*?(?=\(symbol\s+\(lib_id|\Z)', fix_fp, sch, flags=re.S)
with open(os.path.join(HERE, "spectre-compact.kicad_sch"), "w", encoding="utf-8") as fh: fh.write(sch)

pro = open(os.path.join(SRC, "spectre.kicad_pro"), encoding="utf-8").read()
pro = pro.replace('"spectre.kicad_pro"', '"spectre-compact.kicad_pro"').replace('"spectre"', '"spectre-compact"')
PRO = os.path.join(HERE, "spectre-compact.kicad_pro")


def save(b):                                # SaveBoard rewrites the .kicad_pro, so restore it
    pcbnew.SaveBoard(OUT, b)
    with open(PRO, "w", encoding="utf-8") as fh: fh.write(pro)


save(board)
board = pcbnew.LoadBoard(OUT)
pcbnew.ZONE_FILLER(board).Fill(board.Zones())
zones = {z.GetLayer(): z for z in board.Zones()}
keep = {(MM(OX + x), MM(OY + y)) for x, y in pos}; gone = 0
for v in list(board.GetTracks()):           # drop stitching vias that miss the pour on a layer
    if v.Type() == pcbnew.PCB_VIA_T and v.GetNetname() == "GND" and (v.GetX(), v.GetY()) in keep:
        if not all(z.HitTestFilledArea(l, v.GetPosition(), 0) for l, z in zones.items()): board.Delete(v); gone += 1
pcbnew.ZONE_FILLER(board).Fill(board.Zones())
save(board)
print("size %.1f x %.1f mm, stitching vias %d" % (R-L, B-T, len(pos) - gone))
sys.exit(0 if ok else 2)
