# SPECTRE compact carrier: UNPROVEN PROTOTYPE

52.2 x 51.0 mm, 2 layers. Passes DRC/ERC/netlist checks, **never built or fitted to real parts**.
Not a replacement for anything until the list below is done. No fab files on purpose.

Still unverified:
1. TFT shield fit: print 1:1 and push the shield's pins through. J3 is mirrored relative to
   `../spectre-pcb` (whose J3 looks wrong for a shield fitted from the front).
2. ESP32 row spacing (22.86 or 25.4 mm) and its pin order against the DevKitC-V4 labels.
3. Height: parts under the ESP32 (C6/C8 worst), socket tails and screw heads under the TFT.
4. GPS on a lead: cable and where the antenna sits.
5. Autorouted: 0.25 mm signals, 0.8 mm power; display bus signal quality and 5 V drop untested.
6. Screen overhang and case covers (`cad/acrylic_covers` still assume 131.7 x 75 mm).

`build_compact.py` rebuilds (and overwrites) the board; `verify.py` runs the checks.
