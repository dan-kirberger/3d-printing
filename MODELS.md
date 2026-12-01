# 3D Print Design Backlog & Model Index

Tracked list of parametric CAD models to design and print on the **Bambu Lab X2D**.
Concept mockups, 6-view renders, and optional binary exports are archived in Google Drive: **[3D Printing (Google Drive)](https://drive.google.com/drive/folders/1aJKtAWvQf212QndIWwLCGoR3UPNwtd_T)**.

Status legend: `[ ]` planned · `[/]` in progress · `[x]` designed & verified

---

## In Progress

- [/] **Living Room Remote & Keyboard Stand** — [models/remote_keyboard_stand.py](models/remote_keyboard_stand.py) · [Google Drive Mockups & Renders](https://drive.google.com/drive/folders/1lbW_Iv4tQT0oyhVg6sNOEBJGIo51wgxm)
  - Option B layout: `10°` ergonomic backward lean, deep pockets, 4× `10.5 mm` corner rubber foot recesses.
  - Upright individual slots for 3 remotes:
    - Nvidia Shield 2019 ("Toblerone") remote — dedicated stepped-down slot with raised floor & deep front U-cutout
    - LG OLED Magic Remote (`MR20GA`) & Marantz Cinema 50 (`RC049SR`) — two deep interchangeable slots
  - Deep open-ended rear trough for the **Logitech K400 Plus** wireless keyboard (`70 mm` front capture, `100 mm` rear backrest).
  - Right-side vertical sliding dovetail channel (`models/lib/dovetail.py` → `DOVETAIL_STD`, clear of the keyboard overhang) ready for a future modular slide-on controller dock (e.g., **Steam Controller** or **Xbox Elite Series 2**).
  - Companion fit-test gauge: [models/remote_keyboard_stand_fit_test.py](models/remote_keyboard_stand_fit_test.py) (`4 mm` flat plate testing all 3 slots + `0.20` vs `0.25 mm` dovetail tabs).
  - *Next step*: Test-fit printed gauge with Shield, LG MR20GA, Marantz Cinema 50, K400+, and dovetail tabs, then finalize clearances before printing the full stand.

---

## Planned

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
