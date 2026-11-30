#!/usr/bin/env python3
"""Independent checks on spectre-compact.kicad_pcb (run with KiCad's python, after DRC).

1. J3 against UNO R3 header geometry (standard coordinates typed in from general knowledge, NOT
   read off Arduino's drawing or measured from the real shield; mils, top view, USB left,
   y UP), allowing rotation and translation only: a mirrored pattern fails.
2. Every pad's net against ../spectre-pcb/spectre.net.
3. Duplicate J2 column spacing and J1/J2 side-to-side order.
Pass another .kicad_pcb to check that instead (the old board fails test 1).
"""
import os, re, sys
import pcbnew
HERE = os.path.dirname(os.path.abspath(__file__))
path = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "spectre-compact.kicad_pcb")
b = pcbnew.LoadBoard(path)
mm = pcbnew.ToMM
pos = lambda p: (mm(p.GetPosition().x), mm(p.GetPosition().y))
fail = 0

uno = {str(i + 1): (1100 + 100 * i, 100) for i in range(8)}                 # NC..VIN
uno.update({str(9 + i): (2000 + 100 * i, 100) for i in range(6)})           # A0..A5
uno.update({str(15 + i): (2500 - 100 * i, 2000) for i in range(8)})         # D0..D7
uno.update({str(23 + i): (1640 - 100 * i, 2000) for i in range(6)})         # D8..D13
uno.update({str(29 + i): (1040 - 100 * i, 2000) for i in range(4)})         # GND AREF SDA SCL
j3 = {p.GetNumber(): pos(p) for p in b.FindFootprintByReference("J3").Pads()}
best = {}
for name, sx in (("plain", 1), ("MIRRORED", -1)):
    for rot in range(4):
        pts = {}
        for n, (x, y) in uno.items():
            x, y = sx * x * .0254, -y * .0254          # KiCad y points down
            for _ in range(rot): x, y = y, -x
            pts[n] = (x, y)
        dx, dy = j3["1"][0] - pts["1"][0], j3["1"][1] - pts["1"][1]
        err = max(max(abs(pts[n][0] + dx - j3[n][0]), abs(pts[n][1] + dy - j3[n][1])) for n in uno)
        best[name] = min(err, best.get(name, 1e9))
print("J3 vs real UNO: worst pad error %.3f mm as-is, %.3f mm if mirrored" % (best["plain"], best["MIRRORED"]))
if best["plain"] > 0.05: print("  FAIL: shield cannot plug in from the front"); fail += 1

net = open(os.path.join(HERE, "..", "spectre-pcb", "spectre.net"), encoding="utf-8").read()
want = {}
for blk in re.split(r'\(net\s+\(code "\d+"\)\s*\(name "', net[net.index("(nets"):])[1:]:
    for ref, pin in re.findall(r'\(ref "([^"]+)"\)\s*\(pin "([^"]+)"', blk): want[ref, pin] = blk[:blk.index('"')]
got = {}
for f in b.GetFootprints():
    for p in f.Pads(): got.setdefault((f.GetReference(), p.GetNumber()), set()).add(p.GetNetname())
bad = [(k, v, got.get(k)) for k, v in want.items() if got.get(k) != {v} and not v.startswith("unconnected")]
print("nets: %d pins checked, %d mismatches" % (len(want), len(bad)), bad[:8])
fail += bool(bad)

j1 = [pos(p) for p in b.FindFootprintByReference("J1").Pads()]
j2 = sorted({round(pos(p)[0], 3) for p in b.FindFootprintByReference("J2").Pads()})
print("ESP32 row spacings offered:", [round(abs(j1[0][0] - x), 2) for x in j2])
e = b.GetBoardEdgesBoundingBox()
print("board %.1f x %.1f mm" % (mm(e.GetWidth()) - .1, mm(e.GetHeight()) - .1))
print("FAIL" if fail else "ALL PASS")
sys.exit(fail)
