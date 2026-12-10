# 3D Print Design Backlog & Model Index

Tracked list of parametric CAD models to design and print on the **Bambu Lab X2D**.
Concept mockups, 6-view renders, and optional binary exports are archived in Google Drive: **[3D Printing (Google Drive)](https://drive.google.com/drive/folders/1aJKtAWvQf212QndIWwLCGoR3UPNwtd_T)**.

Status legend: `[ ]` planned · `[/]` in progress · `[x]` designed & verified

---

## In Progress

- [/] **Modular 2-Row Game Controller Stand System**
  - Expandable two-layer modular stand (`DOVETAIL_STD` side-linked base plates + swappable open twin-rib cradles):
    - **Universal `1×2` Stepped Base Plate (v2 Lean)** — [models/controller_stand_base.py](models/controller_stand_base.py) (`164.0 × 196.0 × 80.0 mm`, `~293 g` est. / `~200–250 g` actual PLA): `+32 mm` rear stadium step, front & rear `DOVETAIL_STD` cradle bays, flush left/right `DOVETAIL_STD` linking slots, `<40°` support-free under-deck cable tunnel + wide rear USB-C gutter & parked-plug notches, 4× underside lightening bays, 4× `10.5 mm` rubber foot recesses. Two linked plates (`2×2` = 4 controllers) measure `328 × 196 × ~155 mm` (`12.9" × 7.7"`).
    - **Swappable Universal Modern Cradle** — [models/controller_cradle_modern.py](models/controller_cradle_modern.py) (`58.0 × 77.5 × 60.0 mm`, `~30 g` PLA, `0.0%` overhangs): **Printed & verified good** for **Xbox Elite Series 2** (with rear paddles attached) and **Nintendo Switch Pro** (`58 mm` self-centering open twin-rib saddle, `30 mm` throat, `34 mm` grip-clearance height, `22° / 34°` recline, rounded tips). Ideal for accent-color printing on a solid black base.
    - **Side-Link Bowtie Key** — [models/controller_stand_connector.py](models/controller_stand_connector.py) (`11.2 × 21.0 × 33.5 mm`, `~3 g` PLA, `0.0%` overhangs): Flush drop-in double-male `DOVETAIL_STD` key (`0.20 mm` clearance verified on X2D; 2 per plate seam).
  - Companion fit-test models: [models/controller_stand_base_test_slice.py](models/controller_stand_base_test_slice.py) (verified `+32 mm` rear step, reach, bowtie key & USB cable tunnel), [models/controller_cradle_skeleton_v2_30mm.py](models/controller_cradle_skeleton_v2_30mm.py) (verified `30 mm` throat).
  - *Status / Next step*: Production modern cradles printed and verified good; waiting on new filament to print the lean `1×2` base plates (black) and bowtie keys. Later, design a dedicated `DOVETAIL_STD` wireless charging puck cradle for the incoming **Steam Controller**.

---

## Completed

- [x] **Living Room Remote & Keyboard Stand** — [models/remote_keyboard_stand.py](models/remote_keyboard_stand.py) · [Google Drive Mockups & Renders](https://drive.google.com/drive/folders/1lbW_Iv4tQT0oyhVg6sNOEBJGIo51wgxm)
  - Option B v3 (`172.0 × 103.8 × 118.0 mm`, `~306 g` PLA): `10°` ergonomic backward lean, sleek `4.8 mm` sloped rear backrest with `45°` flared anti-tip heel, 4× `10.5 mm` corner rubber foot recesses.
  - Printed and verified on X2D; right-side `DOVETAIL_STD` channel is cross-compatible with the modular controller cradles above.
  - **90° Right-Angle Controller Side-Wing Adapter** — [models/remote_controller_adapter.py](models/remote_controller_adapter.py) (`116.0 × 97.2 × 48.0 mm`, `~71 g` PLA, `0.0%` structural overhangs): Locks flush to the right-side dovetail via 1× [controller_stand_connector.py](models/controller_stand_connector.py) bowtie key and rotates any `DOVETAIL_STD` cradle (`models/controller_cradle_modern.py` or future Steam Controller cradle) 90° forward beside the remotes with `~20 mm` air gap clear of the K400 Plus keyboard.
  - Companion fit-test gauge: [models/remote_keyboard_stand_fit_test.py](models/remote_keyboard_stand_fit_test.py).

---

## Planned

- [ ] **Garage Organization & Storage Hub** — [docs/garage_ideas.md](docs/garage_ideas.md)
  - Dedicated sub-page tracking garage storage ideas: **Wall Control** shelves/bins/holders, **battery & charger storage**, **large tool organization**, and workbench storage.
  - Wall Control CAD foundation ready: [models/lib/wall_control.py](models/lib/wall_control.py) (`WALL_CONTROL_STD`), [models/wall_control_base_plate.py](models/wall_control_base_plate.py) (`39.5 × 35.0 × 3.0 mm`, exact `3490.6 mm³` match), and system/strength notes in [docs/wall_control_system.md](docs/wall_control_system.md).
  - *Status / Next step*: Starter Wall Control pack test-printed in PLA; waiting on **PETG** filament for garage-grade prints (`4` wall loops, `20–25% gyroid`), then flesh out specific Wall Control, battery, and large-tool designs in [docs/garage_ideas.md](docs/garage_ideas.md).

- [x] **Kitchen Silverware & Utensil Drawer Organizer (Option C v2)** · [Measurements Sheet](https://docs.google.com/spreadsheets/d/1FbLWH6sGfoQ0yoalPNt-32uEPUfU3__y8AeANYDKvVQ/edit) · [Google Drive Folder](https://drive.google.com/drive/folders/1Ziypg_oSEI3jfe4vhz-AYZq4DlHgqUXg)
  - Custom wall-to-wall interlocking organizer (`353.0 × 530.0 × 52–62 mm` assembled inside `14" × 21" × 4"` drawer; `~676 g` total est. PLA — fits easily on one 1 kg spool, `0.0%` overhangs across all 8 printable models, all verified watertight & zero-overlap):
    - **Shared Parametric Library** — [models/lib/kitchen_drawer.py](models/lib/kitchen_drawer.py) + full assembly reference [models/kitchen_drawer_assembly.py](models/kitchen_drawer_assembly.py).
    - **P1 Front-Left 4-Bay Flatware** — [models/kitchen_drawer_p1_flatware.py](models/kitchen_drawer_p1_flatware.py) (`242.0 × 238.0 × 52.0 mm`, `~158 g` PLA, X2D single-nozzle): 4 equal `57.8 × 233.2 mm` bays (`<= 9"` knives, `40 mm` heads) with scooped crumb-free floors.
    - **P2 Mid-Left 6-Slot Steak Knife Block + Slim Strip (v2)** — [models/kitchen_drawer_p2_steak_slim.py](models/kitchen_drawer_p2_steak_slim.py) (`242.0 × 143.0 × 52.0 mm`, `~192 g` PLA): 6 horizontal blade-down slots (`101.6 mm` blade comb shortened `22 mm` for longer steak knife handles, `133.6 mm` / `5.26"` handle bay + `12 mm` notched bolster rail, `13.8 mm` pitch) + rear `50.6 mm` measuring-spoon/peeler trough.
    - **P3 Front-Right Can Opener + Verified Pizza Wheel Cradle (v2)** — [models/kitchen_drawer_p3_opener_pizza.py](models/kitchen_drawer_p3_opener_pizza.py) (`111.0 × 238.0 × 52.0 mm`, `~98 g` PLA): `64 mm` OXO can opener bay + fit-test-verified forgiving vertical pizza wheel cradle (rear `~2"` twin-wall `7.0 mm` V-funnel blade pinch, wide-open `5.2"` middle shroud bay, slim `34 mm` front handle saddle). Companion fit-test gauge: [models/kitchen_drawer_p3_pizza_test.py](models/kitchen_drawer_p3_pizza_test.py) (printed & verified good).
    - **P4 Mid-Right Modular Flex Frame + Drop-In Half-Bins (×2)** — [models/kitchen_drawer_p4_flex_frame.py](models/kitchen_drawer_p4_flex_frame.py) (`111.0 × 143.0 × 52.0 mm`, `~42 g` PLA) + [models/kitchen_drawer_p4_flex_bin.py](models/kitchen_drawer_p4_flex_bin.py) (`105.0 × 68.2 × 41.0 mm`, `~17 g` each, scooped floor + front thumb-lift dip).
    - **P5 & P6 Rear `6"` Open-Center Whisk & Cup Vault** — [models/kitchen_drawer_p5_vault_left.py](models/kitchen_drawer_p5_vault_left.py) & [models/kitchen_drawer_p6_vault_right.py](models/kitchen_drawer_p6_vault_right.py) (`176.5 × 149.0 × 62.0 mm`, `~62 g` each): joins into a continuous `348 × 144 mm` sideways trough for `11.75"` whisks + nested measuring cups via vertical drop-in bowtie splice pockets.
    - **Linking Hardware Plate** — [models/kitchen_drawer_clips.py](models/kitchen_drawer_clips.py) (`77.4 × 27.0 × 25.6 mm`, `~4 g` PLA): 8× flush top-rim bridge clips (printed & verified on P3/P4 seam) + 2× rear vault bowtie splice keys (`0.20 mm` X2D clearance).
  - *Status / Next step*: P4, clips, and pizza wheel test strip verified good; P3 updated to v2 (`~98 g` PLA) — ready to print P3 v2 + P1, P2, P4 bins (×2), P5, and P6.

- [/] **BattleTech: Alpha Strike Tabletop Kit** — [docs/battletech_ideas.md](docs/battletech_ideas.md)
  - Dedicated planning hub for Alpha Strike game-night gadgets & future terrain on the X2D:
    - [x] **MechBay Gantry Dice Tower (Concept A)** — [models/bt_gantry_tower.py](models/bt_gantry_tower.py) (`86.0 × 103.0 × 156.0 mm`, `~236 g` PLA, `0` warnings, manifold 2-body Matte Black + Gunmetal Gray dual-nozzle, `45°` support-free baffles & chevron exit hood).
    - [x] **Nested Hex Landing-Pad Tray** — [models/bt_gantry_tray.py](models/bt_gantry_tray.py) (`105.2 × 176.65 × 34.0 mm`, `~70 g` PLA, manifold 2-body Matte Black walls + Gunmetal beveled hex deck; `0.000 mm³` verified Play Mode docking & Travel Mode flat-nesting via [models/bt_gantry_assembly.py](models/bt_gantry_assembly.py) & [models/lib/bt_gantry.py](models/lib/bt_gantry.py)).
    - [ ] **Dual-Color Flush Hex Token Set** (`22 mm` double-sided Red + White Heat Chips `1/2` & `3/S`, Movement/Status flip chips `JUMP/SPRINT` & `CRIT/IMMOBILE`, `28 mm` Objective Pucks `1–4`, plus pocket hex caddy).
  - *Status / Next step*: Concept A Gantry Dice Tower + Nested Hex Tray verified & staged in `exports/to_print/bt_gantry_dice_tower/`; ready to build the **Alpha Strike Hex Token Set** next while waiting on filament.

- [ ] **Pixel 9 Pro XL + Pixel Watch 3 Dual Charging Stand**
  - Combination nightstand/desk stand holding a **Pixel 9 Pro XL** phone and **Pixel Watch 3**.
  - Integrated slide-in / snap-in pockets and cable channels for off-the-shelf wireless chargers (to be selected before finalizing charger pocket dimensions).

---

## Reference / Starter Models

- [x] **Desk Cable Clip** — [models/desk_cable_clip.py](models/desk_cable_clip.py) (starter test part)
