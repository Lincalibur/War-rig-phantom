# Printed supports (cradles + sheet posts)

3D-printed pieces that go **under** the acrylic covers (`cad/acrylic_covers`):

- **Cradles.** A low open frame around each part, glued to the case floor. It stops the part sliding,
  and the acrylic sheet stops it lifting. Each long side has a notch in the middle for your fingers or a
  cable. Where the case wall or a neighbour's cradle already holds a side, that side is left open or
  the two cradles share one wall.
- **Sheet posts.** One 22 mm post under every M3 hole in the acrylic sheet. The positions come from
  `make_covers.py`, so the posts and holes always line up.

![Placement](out/placement.png)

```
python cad/printed_supports/make_supports.py                    # planner example layout
python cad/printed_supports/make_supports.py --layout my.json   # your "Copy layout JSON" export
```

| Output | What |
|---|---|
| `out/stl/*_cradle.stl` | One per part, named `<half>_<part>_cradle.stl` |
| `out/stl/sheet_post.stl` | One file; print the quantity given in the print list |
| `out/print_list.md` | What to order: files, quantities, sizes, plastic |
| `out/placement.png` | Where each piece goes, drawn as the case looks when open flat (same orientation as the cover preview) |

Print: PLA or PETG, 0.2 mm layers, 20 % infill. Every piece prints flat side down with no supports.

## Fitting
1. **Posts first, using the sheet as the jig.** Screw every post loosely under the acrylic sheet with
   M3 self-tapping screws. Put a dab of glue (epoxy or CA) on each foot, lower the sheet into the
   case and let it set. That puts each post exactly under its hole. Then take the screws out.
2. **Then the cradles.** Sit each part in its cradle. Place them using the distances in `placement.png`,
   or with the sheet on top for reference, then glue or VHB-tape the cradles down.
3. Put Dual Lock or a strip of EVA foam inside a cradle if a part rattles.

## Settings (top of `make_supports.py`)
`CRADLE_CLEAR` sets the gap around each part (0.6 mm). `CRADLE_WALL` is 2.4 mm. Cradle height is the part's height minus 2 mm, kept between 3 and 8 mm.
`POST_PILOT_D` is 2.5 mm for M3 self-tapping screws; set it to 4.0 for heat-set inserts. The case size,
sheet thickness and layout come from `cad/acrylic_covers/make_covers.py`.

## ⚠️ Before ordering
All sizes are still the planner's **photo estimates**. Measure each part with calipers, update the planner,
export the layout JSON and rerun **both** scripts. The example layout has the charge/boost module
1.5 mm from the grey powerbank, which is too close for a cradle wall, and the script warns about it.
Also measure the real floor-to-rim depth of each half: post height is that depth minus 3 mm of acrylic.
