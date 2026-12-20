# Classic Warrior Double-Headed Toy Sword — v4.3 (4yo Kid-Safe, Pure-PLA Flat-Split Dovetail Blade, 100% Glue-Free)

## Verified Specs (v4.3 — Full 3D Audit Passed)
- Assembled length: 416.4 mm | Grip OD: 25.0 mm | 100% glue-free mechanical lock.
- Symmetrical circular-arc split cantilever snap-lock pins (4.00 mm exact 20 layers, Ø5.85 mm barb OD, 3.04 mm^2 symmetrical bearing area on standard Ø5.00 mm holes):
  passes smoothly through even a worst-case Ø4.70 mm shrunk hole (compressed Ø4.56 mm) with zero corner jamming; 100% recessed >= 2.37 mm inside crossguard.
- Flat-lying split-midplane blade (01_blade_red_half_x4.stl, 3,566 mm^2 bed contact) + internal 109.3 mm 39.3-deg Double-Dovetail Spine Key (10_blade_spine_key_x2.stl, 0.0 mm^2 overhang):
  continuous lengthwise PLA filaments for maximum drop/impact durability, axially blocked by the blade snap-lock pin (0.40 mm gap).
- All 17 grip rings are exact 0.20 mm layer-height multiples (100.20 mm stack in 100.00 mm span = +0.20 mm 1-layer preload).
- Blind handle socket has +0.80 mm ceiling bridge-sag clearance; grip core peg tip wall = 3.00 mm.

## 15-Minute 4-Part Fit Test Kit (PRINT FIRST!)
Print fit_test_kit/ (0.20 mm Standard, 0.4 mm nozzle, PLA Basic / PLA+):
  1. 00_snap_fit_test_block.stl (x1) — NO supports
  2. 01_test_snap_pin_blade.stl (x1) — FLAT on XY bed, 6 walls / 100% infill (NO Silk/Matte PLA!)
  3. 02_test_tenon_stub_half_x2.stl (x2) — FLAT on XY bed, NO supports
  4. 03_test_spine_key_stub.stl (x1) — FLAT on XY bed, 4 walls / 100% infill, NO supports
  ALL pieces: Brim = Inner + Outer, 5 mm — TESTED 2026-12-19: with brim type on
  Auto these small flat pieces detached from the textured PEI plate mid-print.
  Wipe the plate with IPA before printing. Ready-to-print plate with all params
  preset: fit_test_kit/fit_test_kit_plate_v1.3mf (see fit_test_kit/PRINT_LOG.md).
Test order:
  - Slide 03_test_spine_key_stub into the two 02 stubs (if slightly tight from bridge sag, scale key Z to 95-96% or lightly sand top face).
  - Insert joined stub into 00_snap_fit_test_block (ensure socket floor has no stray filament/debris).
  - Use a blunt dowel / hex wrench to push 01_test_snap_pin_blade into the recessed counterbore until it CLICKS!

## Production Print List (parts/) — Bambu Studio + PLA (0.20 mm Standard, 0.4 mm nozzle, ~220-240 g total)
  - 01_blade_red_half_x4.stl (Red x4): FLAT on bed, 3 walls, 15-20% Gyroid, NO brim, NO supports
  - 10_blade_spine_key_x2.stl (Red or Blue x2): FLAT on bed, 4 walls / 100% infill, NO supports
  - 02_crossguard_yellow_x2.stl (Yellow x2): 3 walls, 15-20% Gyroid, NO supports!
  - 03_grip_core_blue_x1.stl (Blue x1): Vertical, 6 walls + 100% infill (solid), 8 mm outer Brim, NO Silk/Matte PLA!
  - 04..07 grip rings (17 pcs total): FLAT on bed, 3 walls, 15% Gyroid, NO supports
  - 08_snap_pin_handle_x2.stl (x2) & 09_snap_pin_blade_x2.stl (x2): FLAT on bed, 6 walls / 100% infill, NO Silk/Matte PLA!
  - Tip: Dry-fit the full sword before pushing in the 4 snap-lock pins! Use a blunt dowel/hex wrench to seat pins flush inside the recessed counterbores.
  UPDATE 2026-12-19 (tested on P1S, textured PEI): small flat parts detached mid-print with
  Brim = Auto, so the ready-made single-colour plates (plates/plate1_red.3mf = 4 blade halves,
  plate2_yellow.3mf = 2 crossguards + 4 pins + 2 spine keys + 7 grip rings, plate3_blue.3mf =
  grip core + 10 rings; Bambu Studio 2.8.02.61 projects with per-object overrides) give every ring,
  pin and spine key Brim = Inner + Outer 5 mm and the grip core an 8 mm outer brim; blade halves
  stay brim-free. Sliced so far (G-code verified): plate1 67.61 g / 2h50m, plate3 42.98 g / 2h8m;
  plate2 still has to be re-sliced after the ring move. NOT printed yet. See plates/README.md
  and fit_test_kit/PRINT_LOG.md.
