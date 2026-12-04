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
  - Companion fit-test gauge: [models/remote_keyboard_stand_fit_test.py](models/remote_keyboard_stand_fit_test.py).

---

## Planned

- [ ] **Wall Control Modular Hooks, Shelves & Storage Bins (Garage)**
  - Custom garage storage attachments (shelves, bins, tool holders — exact list TBD after garage tidy-up) built on the reverse-engineered MakerWorld 3-piece Wall Control dovetail system (`Base Plate` + flat-printed `WallControlHooks` + slide-on female dovetail attachments).
  - Shared CAD library & reference plate ready: [models/lib/wall_control.py](models/lib/wall_control.py) (`WALL_CONTROL_STD`), [models/wall_control_base_plate.py](models/wall_control_base_plate.py) (`39.5 × 35.0 × 3.0 mm`, exact `3490.6 mm³` match), and design/strength notes in [docs/wall_control_system.md](docs/wall_control_system.md).
  - *Status / Next step*: Starter pack test-printed in PLA; waiting on **PETG** filament to arrive for garage-grade prints (`4` wall loops, `20–25% gyroid`), then run a quick PETG fit check and design custom shelves/bins (using multi-mount `25.4 mm` grid spacing, `50 mm` reinforced cheeks, and lower standoff bumpers).

- [ ] **Pixel 9 Pro XL + Pixel Watch 3 Dual Charging Stand**
  - Combination nightstand/desk stand holding a **Pixel 9 Pro XL** phone and **Pixel Watch 3**.
  - Integrated slide-in / snap-in pockets and cable channels for off-the-shelf wireless chargers (to be selected before finalizing charger pocket dimensions).

---

## Reference / Starter Models

- [x] **Desk Cable Clip** — [models/desk_cable_clip.py](models/desk_cable_clip.py) (starter test part)
