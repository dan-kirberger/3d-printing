# 3D Print Design Backlog & Model Index

Tracked list of parametric CAD models to design and print on the **Bambu Lab X2D**.
Concept mockups, 6-view renders, and optional binary exports are archived in Google Drive: **[3D Printing (Google Drive)](https://drive.google.com/drive/folders/1aJKtAWvQf212QndIWwLCGoR3UPNwtd_T)**.

Status legend: `[ ]` planned · `[/]` in progress · `[x]` designed & verified

---

## In Progress

- [/] **Living Room Remote & Keyboard Stand** — [models/remote_keyboard_stand.py](models/remote_keyboard_stand.py) · [Google Drive Mockups & Renders](https://drive.google.com/drive/folders/1lbW_Iv4tQT0oyhVg6sNOEBJGIo51wgxm)
  - Option B v3 (`172.0 × 103.8 × 118.0 mm`, `~306 g` PLA): `10°` ergonomic backward lean, sleek `4.8 mm` sloped rear backrest with `45°` flared anti-tip heel, 4× `10.5 mm` corner rubber foot recesses.
  - Fit-test verified upright slots for 3 remotes:
    - Nvidia Shield 2019 ("Toblerone") — dedicated stepped-down slot (`44 × 32 mm`, `~2.55"` sunk depth) with raised floor & deep front U-cutout
    - LG OLED Magic Remote (`MR20GA`) & Marantz Cinema 50 (`RC049SR`) — two deep interchangeable slots (`54 × 39 mm`, `~4.13"` sunk depth)
  - Deep open-ended rear trough for the **Logitech K400 Plus** (`26.5 mm` wide, `~4.13"` front capture, `~4.47"` rear backrest).
  - Right-side vertical sliding dovetail channel (`models/lib/dovetail.py` → `DOVETAIL_STD`, pull-test verified, clear of keyboard overhang) ready for a future modular slide-on controller dock (e.g., **Steam Controller** or **Xbox Elite Series 2**).
  - Companion fit-test gauge: [models/remote_keyboard_stand_fit_test.py](models/remote_keyboard_stand_fit_test.py) (`4 mm` flat plate, verified on X2D).
  - *Next step*: Printing v3 on the X2D; once verified in use, mark `[x]` and design the modular slide-on Steam Controller dock!

---

## Planned

- [ ] **Wall Control Modular Hooks, Shelves & Storage Bins (Garage)**
  - Custom garage storage attachments (shelves, bins, tool holders — exact list TBD after garage tidy-up) built on the reverse-engineered MakerWorld 3-piece Wall Control dovetail system (`Base Plate` + flat-printed `WallControlHooks` + slide-on female dovetail attachments).
  - Shared CAD library & reference plate ready: [models/lib/wall_control.py](models/lib/wall_control.py) (`WALL_CONTROL_STD`), [models/wall_control_base_plate.py](models/wall_control_base_plate.py) (`39.5 × 35.0 × 3.0 mm`, exact `3490.6 mm³` match), and design/strength notes in [docs/wall_control_system.md](docs/wall_control_system.md).
  - *Status / Next step*: Starter pack test-printed in PLA; waiting on **PETG** filament to arrive for garage-grade prints (`4` wall loops, `20–25% gyroid`), then run a quick PETG fit check and design custom shelves/bins (using multi-mount `25.4 mm` grid spacing, `50 mm` reinforced cheeks, and lower standoff bumpers).

- [ ] **Pixel 9 Pro XL + Pixel Watch 3 Dual Charging Stand**
  - Combination nightstand/desk stand holding a **Pixel 9 Pro XL** phone and **Pixel Watch 3**.
  - Integrated slide-in / snap-in pockets and cable channels for off-the-shelf wireless chargers (to be selected before finalizing charger pocket dimensions).

- [ ] **Multi-Controller Display / Storage Stands** (multi-print system)
  - Modular or matched set of stands for the controller collection:
    - 4× Xbox 360 controllers
    - 2× Xbox Elite Series 2 controllers
    - Nintendo Switch controllers (Joy-Con / Pro Controller — TBD)
    - Additional controllers TBD
  - Likely split across multiple print plates / modular interlocking or standalone tiers.

---

## Reference / Starter Models

- [x] **Desk Cable Clip** — [models/desk_cable_clip.py](models/desk_cable_clip.py) (starter test part)
