# 3D Print Design Backlog & Model Index

Tracked list of parametric CAD models to design and print on the **Bambu Lab X2D**.
Concept mockups, 6-view renders, and optional binary exports are archived in Google Drive: **[3D Printing (Google Drive)](https://drive.google.com/drive/folders/1aJKtAWvQf212QndIWwLCGoR3UPNwtd_T)**.

Status legend: `[ ]` planned · `[/]` in progress · `[x]` designed & verified

Follow-ups (prints to do, ideas, bugs) are [GitHub issues](https://github.com/dan-kirberger/3d-printing/issues) labelled by project.

---

## In Progress

- [/] **LLM Deck (Concept B v3.2 — Electronics + 3D-Printed Console)** — [docs/llm_deck.md](docs/llm_deck.md) · [project handoff](docs/projects/llm_deck.md) · [firmware/llm_deck/](firmware/llm_deck/)
  - USB-C under-monitor status companion for an Electron LLM harness app (`136.0 × 72.0 × 47.0 mm` wedge + `22.6 mm` fluted domes = `69.6 mm` tall, `~50.4 g` total PLA/PETG, `0%` supports, screwless Open-Desk Sled + Slide-Over Shell assembly, verified by `tools/simulate_assembly.py` against official Adafruit STEP models `PID 5768`/`938`/`5880` & `manifold=yes` in Bambu Studio):
    - **Shared Config & Programmatic Assembly Sim** — [models/lib/llm_deck.py](models/lib/llm_deck.py) + [models/llm_deck_assembly.py](models/llm_deck_assembly.py) (declares full `ASSEMBLY_SPEC` with kinematics, retention, actuation, 3D 50 mm STEMMA QT cable routing, and XY snap-fit beam checks).
    - **Open-Back Slide-Over Wedge Shell** — [models/llm_deck_body.py](models/llm_deck_body.py) (`136.0 × 72.0 × 47.0 mm`, `~17.9 g`, prints upside-down on top deck, `0.36%` overhangs): `22°` front bezel lip, 2× top-deck dome apertures with drop-in + twist lock (`X = ±41.7 mm` matching uncut 7-LED `60 LED/m` WS2812B pitch), LED rails with `45°` retaining lips, bottom dovetail grooves + rear snap-detent pockets.
    - **Open-Desk Electronics Sled** — [models/llm_deck_base.py](models/llm_deck_base.py) (`129.5 × 67.2 × 43.4 mm`, `~21.7 g`): integral rear wall with full-boot USB-C cutout, far-left Feather tray with free-standing XY-printed cantilever latch, backstop ribs behind both the encoder and the OLED, free-ended XY-flex rear detents, front ears that hook the shell rails, 4× `10.5 mm` rubber-foot recesses.
    - **Flat-Printed Front Faceplate** — [models/llm_deck_faceplate.py](models/llm_deck_faceplate.py) (`121.6 × 38.57 × 11.9 mm`, `~6.2 g`, `0.0%` overhangs, prints face-down): `45°` chamfered `1.3"` OLED (`PID 938`) window + verified `30.48 × 27.94 mm` pins (updated for exact `2.00 mm` display glass) + snug 4-corner `PID 5880` anti-rotation encoder cradle.
    - **2× Fluted Fresnel Alarm Domes** — [models/llm_deck_domes.py](models/llm_deck_domes.py) (`64.0 × 28.0 × 25.4 mm` pair, `~3.0 g` PETG Translucent Clear): 16-flute Fresnel ribs, `45°` self-supporting inner cone, three-tab twist lock (`~35°` clockwise to click).
    - **Knurled 6mm D-Shaft Rotary Knob** — [models/llm_deck_knob.py](models/llm_deck_knob.py) (`22.0 × 22.0 × 11.0 mm`, `~1.6 g`): 24 vertical flutes, tactile top dimple, `7.5 mm` D-shaft bore + **`Ø 8.2 × 2.5 mm` bottom M7-bushing relief counterbore** (guarantees crisp unobstructed `1.5 mm` button-click stroke clear of both faceplate & `4.0 mm` protruding M7 bushing).
  - *Status / Next step*: Electronics (`PID 5768` + `PID 938` + `PID 5880`) verified live over USB-C WebSerial JSON (`firmware/llm_deck/`); v3.2 enclosure passes every functional check in `tools/simulate_assembly.py` (one deliberate coverage warning: knob pull-off is friction) & staged in `exports/to_print/llm_deck_v3_2/`. No v3.x part is printed yet (v2 was printed and abandoned: snap tabs broke, knob never attached). Print faceplate, knob & sled first, then measure the LED strip (assumed `10.0 × 1.9 mm`) before printing the shell.

- [/] **Kitchen Wall Control — Air Fryer & Kitchen Sidekicks Suite (PETG)**
  - Cohesive Matte Black PETG Wall Control suite using verified `0.25 mm` (+`0.20 mm` depth) `WALL_CONTROL_STD` heavy upper dovetails + flush lower wall-contact pads (`0%` supports across all parts):
    - **Half-Width Soft-Curve Parchment Dispenser (Option 2)** — [models/wall_control_parchment_dispenser.py](models/wall_control_parchment_dispenser.py) (`180.8 × 40.6 × 210.0 mm`, `~260–290 g` PETG): `176 × 32 mm` (`R = 14 mm` rounded ends) cavity for 120 loosely folded `11.8" × 11.8"` parchment sheets; `76 × 55 mm` U-scoop; `3-slot` (`1` empty slot) dual upper mounts.
    - **3-Slot Thermometer & Gadget Caddy** — [models/wall_control_thermometer_caddy.py](models/wall_control_thermometer_caddy.py) (`159.6 × 58.6 × 105.0 mm`, `~180–205 g` PETG): 3× `50 × 50 mm` square bays (`102 mm` deep for `~150 mm` thermometers), `20 mm` front U-finger dips, `16 mm` floor crumb/drain holes; `3-slot` (`1` empty slot) dual upper mounts; fits side-by-side with the parchment dispenser on one `16"` panel.
    - **Multi-Roll Trash Bag Hopper** — [models/wall_control_trash_bag_hopper.py](models/wall_control_trash_bag_hopper.py) (`226.8 × 96.6 × 210.0 mm`, `~395–440 g` PETG): spindle-free `222 × 88 × 207 mm` hopper matching the parchment dispenser's `210 mm` height & `76 × 55 mm` (`~2.2"`) top front U-scoop; holds 3 stacked `~8" × 3"` rolls (any brand/coreless), `45°` support-free side stock-check windows; `5-slot` (`3` empty slots) dual upper mounts.
    - **Parametric Wall Control Hooks Pair** — [models/wall_control_hooks.py](models/wall_control_hooks.py) (`31.6 × 34.9 × 3.9 mm`, `~1.8 g` PETG, `0.0%` overhangs): exact parametric reproduction of `WallControlHooks.stl` added to [models/lib/wall_control.py](models/lib/wall_control.py) (`99.97%` volume match), pairing with [models/wall_control_base_plate.py](models/wall_control_base_plate.py).
    - **PETG Wall Control Dovetail Fit-Test Gauge** — [models/wall_control_petg_fit_test.py](models/wall_control_petg_fit_test.py) (`104.0 × 9.0 × 22.0 mm`, `~16–18 g` PETG): printed & verified on X2D (`0.25 mm` 1-pip = smooth slide; `0.35 mm` 2-pip = too loose).
  - *Status / Next step*: Parchment dispenser printing in PETG; Thermometer Caddy & Trash Bag Hopper verified (`0.000 mm³` slide-on & phantom fit) and staged in `exports/to_print/wall_control_kitchen_sidekicks/`. Pot lid cradles deferred until cookware layout is settled.

- [/] **Modular 2-Row Game Controller Stand System**
  - Expandable two-layer modular stand (`DOVETAIL_STD` side-linked base plates + swappable open twin-rib cradles):
    - **Universal `1×2` Stepped Base Plate (v2 Lean)** — [models/controller_stand_base.py](models/controller_stand_base.py) (`164.0 × 196.0 × 80.0 mm`, `~293 g` est. / `~200–250 g` actual PLA): `+32 mm` rear stadium step, front & rear `DOVETAIL_STD` cradle bays, flush left/right `DOVETAIL_STD` linking slots, `<40°` support-free under-deck cable tunnel + wide rear USB-C gutter & parked-plug notches, 4× underside lightening bays, 4× `10.5 mm` rubber foot recesses. Two linked plates (`2×2` = 4 controllers) measure `328 × 196 × ~155 mm` (`12.9" × 7.7"`).
    - **Swappable Universal Modern Cradle** — [models/controller_cradle_modern.py](models/controller_cradle_modern.py) (`58.0 × 77.5 × 60.0 mm`, `~30 g` PLA, `0.0%` overhangs): **Printed & verified good** for **Xbox Elite Series 2** (with rear paddles attached) and **Nintendo Switch Pro** (`58 mm` self-centering open twin-rib saddle, `30 mm` throat, `34 mm` grip-clearance height, `22° / 34°` recline, rounded tips). Ideal for accent-color printing on a solid black base.
    - **Side-Link Bowtie Key** — [models/controller_stand_connector.py](models/controller_stand_connector.py) (`11.2 × 21.0 × 33.5 mm`, `~3 g` PLA, `0.0%` overhangs): Flush drop-in double-male `DOVETAIL_STD` key (`0.20 mm` clearance verified on X2D; 2 per plate seam).
  - Companion fit-test models: [models/controller_stand_base_test_slice.py](models/controller_stand_base_test_slice.py) (verified `+32 mm` rear step, reach, bowtie key & USB cable tunnel), [models/controller_cradle_skeleton_v2_30mm.py](models/controller_cradle_skeleton_v2_30mm.py) (verified `30 mm` throat).
  - *Status / Next step*: Production modern cradles printed and verified good; waiting on new filament to print the lean `1×2` base plates (black) and bowtie keys. Later, design a dedicated `DOVETAIL_STD` wireless charging puck cradle for the incoming **Steam Controller**.

---

## Completed

- [x] **Filament Container Label Cards & Holder** — [project handoff](docs/projects/filament_labels.md) · [models/lib/filament_labels.py](models/lib/filament_labels.py)
  - Parametric slide-in dry-box label holders & matching beveled label cards (`52.57 × 16.0 × 2.70 mm`, `~1.0–1.5 g` each, `0.256 mm` flank clearance) with flush `0.60 mm` raised bold lettering inside the `42.62 × 12.40 mm` recessed pocket (`Z = 2.10 → 2.70 mm`) as a separate 2-color body; **printed & verified good on X2D**, staged in `S:\prints\filament_labels\`:
    - **Slide-In Label Holder Frames (Flat & Curved Cereal-Box)** — [models/filament_label_holder.py](models/filament_label_holder.py) (`58.0 × 4.2 × 18.0 mm`, `0.0%` overhangs) & [models/filament_label_holder_curved.py](models/filament_label_holder_curved.py) (`58.0 × 5.89 × 18.0 mm`, `R = 250 mm` concave back saddle hugging 4L cereal drybox front wall, `0.0%` overhangs): flat slide-in slot, `1.2 mm` min back wall, `1.0 mm` bottom stop lip, `45°` retaining dovetail rails, `0.8 mm` top lead-in chamfer.
    - **Complete 6-Card 2×3 Set Plate** — [models/filament_label_cards.py](models/filament_label_cards.py) (`111.14 × 60.0 × 2.7 mm`, `~7–9 g` total): all 6 cards grouped into 2 color bodies (`label_cards_base` + `label_cards_text`).
    - **Individual Label Cards** — [models/filament_label_pla.py](models/filament_label_pla.py) (`PLA`), [models/filament_label_pla_metal.py](models/filament_label_pla_metal.py) (`PLA Metal`), [models/filament_label_pla_matte.py](models/filament_label_pla_matte.py) (`PLA Matte`), [models/filament_label_petg.py](models/filament_label_petg.py) (`PETG`), [models/filament_label_petg_matte.py](models/filament_label_petg_matte.py) (`PETG Matte`), and [models/filament_label_blank.py](models/filament_label_blank.py) (`Blank` — matches original `12.4 mm` tape recess).

- [x] **4L Filament Drybox Hygrometer & Desiccant Sled (v2)** — [project handoff](docs/projects/drybox_hygrometer_sled.md)
  - Zero-tape drop-in floor sled for 4L cereal-container filament dryboxes (`54.0 × 199.17 × 40.0 mm`, `27.75 cm³` / `~28–30 g` PLA, `0.05%` overhangs / zero supports, fits 4× per X2D plate):
    - **Shared Parametric Config & Assembly Check** — [models/lib/drybox_sled.py](models/lib/drybox_sled.py) + [models/drybox_hygrometer_sled_assembly.py](models/drybox_hygrometer_sled_assembly.py) (`0.0000 mm³` digital clearance verified against measured `47 × 27 × 13.7 mm` hygrometer + drop-in path, `Ø 200 × 66.8 mm` Bambu spool resting at `Z = 0` straddling the ladder, and rear desiccant packet).
    - **Drop-In Drybox Hygrometer Sled (v2)** — [models/drybox_hygrometer_sled.py](models/drybox_hygrometer_sled.py): `3°` taper-matched top-loading front hygrometer pocket (`48.4 × 14.8 mm` cavity, `39.0 mm` open-top window, `4.0 mm` bottom lip, open back + floor airflow slot), narrow `44 mm` flat middle ladder clearing side finger-grip indents & sitting between Bambu spool flanges, `46 mm` floor-beveled rear vented desiccant packet bay `~150 mm` opposite the sensor, and flat-on-bed `46 mm` compliant rear leaf spring.
  - Printed and verified working great on Bambu Lab X2D; ready for batch printing (`S:\prints\drybox_hygrometer_sled\`).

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
    - **P5 & P6 Rear `6"` Open-Center Whisk & Cup Vault (v2)** — [models/kitchen_drawer_p5_vault_left.py](models/kitchen_drawer_p5_vault_left.py) & [models/kitchen_drawer_p6_vault_right.py](models/kitchen_drawer_p6_vault_right.py) (`176.5 × 135.0 × 62.0 mm`, `~59 g` each; depth shortened `14 mm` from `149 mm` for tape-measure clearance → `516 mm` / `20.3"` total depth): joins into a continuous `348 × 130 mm` sideways trough for `11.75"` whisks + nested measuring cups via vertical drop-in bowtie splice pockets.
    - **Linking Hardware Plate** — [models/kitchen_drawer_clips.py](models/kitchen_drawer_clips.py) (`77.4 × 27.0 × 25.6 mm`, `~4 g` PLA): 8× flush top-rim bridge clips (printed & verified on P3/P4 seam) + 2× rear vault bowtie splice keys (`0.20 mm` X2D clearance).
  - *Status / Next step*: P4, clips, and pizza wheel test strip verified good; P3 updated to v2 (`~98 g` PLA) — ready to print P3 v2 + P1, P2, P4 bins (×2), P5, and P6.

- [/] **BattleTech: Alpha Strike Tabletop Kit** — [docs/battletech_ideas.md](docs/battletech_ideas.md)
  - Dedicated planning hub for Alpha Strike game-night gadgets & future terrain on the X2D:
    - [x] **MechBay Gantry Dice Tower (Concept A)** — [models/bt_gantry_tower.py](models/bt_gantry_tower.py) (`86.0 × 103.0 × 156.0 mm`, `~236 g` PLA, `0` warnings, manifold 2-body Matte Black + Gunmetal Gray dual-nozzle, `45°` support-free baffles & chevron exit hood).
    - [x] **Nested Hex Landing-Pad Tray** — [models/bt_gantry_tray.py](models/bt_gantry_tray.py) (`105.2 × 176.65 × 34.0 mm`, `~70 g` PLA, manifold 2-body Matte Black walls + Gunmetal beveled hex deck; `0.000 mm³` verified Play Mode docking & Travel Mode flat-nesting via [models/bt_gantry_assembly.py](models/bt_gantry_assembly.py) & [models/lib/bt_gantry.py](models/lib/bt_gantry.py)).
    - [x] **Magnet-Free Dovetail Sleeve Dice & Marker Case** — [models/bt_dice_case_base.py](models/bt_dice_case_base.py) + [models/bt_dice_case_lid.py](models/bt_dice_case_lid.py) (`71.6 × 92.0 × 18.25 mm` assembled, `~36–44 g` PLA/PETG, Bambu Studio CLI verified manifold, `0.000 mm³` interference via [models/bt_dice_case_assembly.py](models/bt_dice_case_assembly.py)): 1:1 pocket & `0.6 mm` BattleTech Chevron redesign of `import/battletech case/` replacing all 8 magnets with a support-free double-`45°` wrap-around dovetail sleeve + integrated press-to-release thumb latch (staged in `exports/to_print/bt_dice_case/`).
    - [ ] **Dual-Color Flush Hex Token Set** (`22 mm` double-sided Red + White Heat Chips `1/2` & `3/S`, Movement/Status flip chips `JUMP/SPRINT` & `CRIT/IMMOBILE`, `28 mm` Objective Pucks `1–4`, plus pocket hex caddy).
  - *Status / Next step*: Concept A Gantry Dice Tower + Nested Hex Tray verified & staged in `exports/to_print/bt_gantry_dice_tower/`; ready to build the **Alpha Strike Hex Token Set** next while waiting on filament.

- [ ] **Pixel 9 Pro XL + Pixel Watch 3 Dual Charging Stand**
  - Combination nightstand/desk stand holding a **Pixel 9 Pro XL** phone and **Pixel Watch 3**.
  - Integrated slide-in / snap-in pockets and cable channels for off-the-shelf wireless chargers (to be selected before finalizing charger pocket dimensions).

---

## Reference / Starter Models

- [x] **Desk Cable Clip** — [models/desk_cable_clip.py](models/desk_cable_clip.py) (starter test part)
