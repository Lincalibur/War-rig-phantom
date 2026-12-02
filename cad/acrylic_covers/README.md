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
- Sheet = case interior (205 × 190) minus 0.5 mm per side, rounded corners, and a notch for the
  handle recess (it sticks into both halves, so the sheet can't go over it).
- **Lid:** windows only the size of the screens (visible area + 1 mm per side): SPECTRE and SENTINEL
  3.5" TFT (75.4 × 51.0 mm), BEACON 0.96" OLED (23.7 × 12.9 mm). Everything else, including the
  USB hub, is covered. Antennas are routed by hand. Screen sizes and offsets are the `SCREENS` setting.
- **Orientation:** drawn as seen with the case open flat. Base: hinge at the top, handle at the bottom.
  Lid: handle at the top, hinge at the bottom.
- **Base:** a full cover with no windows. The cable cut (top right) and charger-insert cut (bottom right)
  are done by hand after cutting.
- Strips of acrylic under 6 mm would snap, so they're opened into notches instead.
- All inside corners rounded 1 mm (sharp corners start cracks).
- M3 holes (3.4 mm) at the corners and edge midpoints wherever there's enough acrylic and no part underneath.
  Each needs a support underneath: a standoff or a glued corner block.
- Warns when a covered part is taller than the 22 mm under the sheet, and lists unmeasured parts.

Printed cradles and sheet posts that go under these sheets are in `cad/printed_supports`.

Which parts get windows is the `WINDOWS` setting; a hinge cable notch (`CABLE_NOTCH`) and vent slots
(`VENT_OVER`) are available but switched off. Tunables (thickness, recess below the rim, clearances, hole size) are at the top of `make_covers.py`.

## ⚠️ Before cutting
Every part size and position is still the planner's **photo estimate**. Measure with calipers, update the
planner, export the layout JSON and rerun. Screen windows are centred on each part; if a screen
sits off-centre on its board, measure the offset and set it in `SCREENS`. In the example layout the USB hub is listed at 42.5 mm tall,
which won't fit under the lid sheet (22 mm), so check its real height.
