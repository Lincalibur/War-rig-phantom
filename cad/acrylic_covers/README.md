# Acrylic cover sheets (laser cut)

Two 3 mm perspex sheets, one per case half, that sit at the rim and hold the parts underneath.
This replaces the full 3D-printed filler. The parts under each sheet are held by standoffs,
Dual Lock / Velcro, EVA foam or small printed clips.

![Preview](out/preview.png)

| File | What |
|---|---|
| `out/lid_cover.svg`, `out/base_cover.svg` | Cut files. 1:1 mm, red 0.1 mm hairline = cut |
| `out/lid_cover.dxf`, `out/base_cover.dxf` | Same, as R12 DXF (layer `CUT`) for shops that want DXF |
| `out/preview.png` | Labelled check drawing. **Don't send it to the cutter** |

```
python cad/acrylic_covers/make_covers.py                    # planner example layout
python cad/acrylic_covers/make_covers.py --layout my.json   # your "Copy layout JSON" export
```

## What the script does
- Sheet = case interior (205 × 190) minus 0.5 mm per side, rounded corners, handle-recess notch,
  40 × 8 mm cable notch on the hinge edge.
- **Window** (footprint + 1 mm per side) over any part too tall for the headroom under the sheet
  (25 mm half − 3 mm sheet = 22 mm), over the removable BEACON watch, and over any part from the
  *other* half that reaches past the rim when the case is closed.
- Strips of acrylic under 6 mm would snap, so they're opened into notches instead.
- All inside corners rounded 1 mm (sharp corners start cracks).
- M3 holes (3.4 mm) at the corners and edge midpoints wherever there's enough acrylic around them.
  Each needs a support underneath: a standoff or a glued corner block.
- Vent slots over the charge/boost module, unless it's already under a window.
- Prints warnings for clashes when the case is closed and for unmeasured parts.

Tunables (thickness, recess below the rim, clearances, hole size) are at the top of `make_covers.py`.

## ⚠️ Before cutting
Every part size is still the planner's **photo estimate**. Measure with calipers, update the planner,
export the layout JSON and rerun. The example layout also has two closed-lid clashes the script reports:
USB hub vs. grey powerbank (8.5 mm) and SPECTRE vs. the 18650 pack (1 mm).
