# Garage 3D Printing & Organization Hub

Living planning doc for garage storage prints on the **Bambu Lab X2D**.
Linked from [MODELS.md](../MODELS.md) · Wall Control CAD & strength reference: [docs/wall_control_system.md](wall_control_system.md) · Shared Wall Control library: [`models/lib/wall_control.py`](../models/lib/wall_control.py).

Status legend: `[ ]` idea / backlog · `[/]` designing / fit-testing · `[x]` printed & mounted

---

## Garage Print & Mounting Standards

- **Default filament:** **PETG** (heat/creep resistance to `~75–80 °C` and better impact toughness than PLA in a garage; **ASA** as an X2D heated-chamber option for heavy continuous loads or hot exterior walls).
- **Default structural settings:** `0.20 mm` layer height (`0.4 mm` nozzle), `3–4` wall loops (`4+` on hooks/brackets), `20–25% gyroid` infill, `0%` supports where possible.
- **Mount selection rule of thumb:**
  - **Light-to-medium tools & small bins (`< ~2 kg`):** `WALL_CONTROL_STD` single or multi-mount (`25.4 mm` slot pitch, `50 mm` heavy cheeks + lower standoff bumper for cantilevered shelves/bins).
  - **Heavy power tools, full battery banks, large gear:** Direct wood-screw / stud mounts, under-shelf brackets, or French cleat / rail mounts rather than overloading single pegboard slots.

---

## 1. Wall Control Attachments (`WALL_CONTROL_STD`)

Built on the 3-piece dovetail system (`Base Plate` + flat-printed `WallControlHooks` + slide-on attachments; see [docs/wall_control_system.md](wall_control_system.md)).

- [ ] **PETG Fit Verification Print** — 1× Base Plate + 2× Hooks + 1× reference clip in PETG (`4` walls) to confirm whether `0.25 mm` per-side dovetail clearance needs tuning before batch prints.
- [ ] **Modular Shelves** *(sizes & items TBD)* — dual/multi-mount on `25.4 mm` grid with `50 mm` cheeks + lower board standoff feet.
- [ ] **Parts & Catch-All Bins** *(sizes TBD)* — scoop-front bins for fasteners, bits, zip ties, tape, etc.
- [ ] **Custom Hand Tool & Bottle Holders** *(items TBD after garage tidy-up)* — expanding beyond the MakerWorld starter pack (snippers, pliers, bottles, tape, knives).

---

## 2. Battery & Charger Storage

- [ ] **Power Tool Battery Docks / Wall Rails** *(brand/voltage platforms & battery count TBD)* — wall-mounted or under-shelf slide-in docks and charger cord management.
- [ ] **Household Battery Organizer (Optional)** *(AA / AAA / 9V / CR2032 — TBD)* — compact Wall Control bin or dispenser if needed in the garage.

---

## 3. Large Tool Organization

- [ ] **Cordless Tool Holsters / Hangers** *(drills, impact drivers, saws, sanders, etc. — TBD)*
- [ ] **Long / Bulky Tool Racks** *(clamps, levels, squares, extension cords, hoses, yard/auto tools — TBD)*

---

## 4. Workbench, Bins & Misc Garage Ideas

- [ ] *(Drop any new ideas here as we brainstorm — e.g., spray can racks, shop vac hose/nozzle clips, rag/glove dispensers, hardware drawer inserts, etc.)*

---

## Reference Measurements & Hardware Inventory

*(Fill in as we measure gear, boards, and mounting spaces so every parametric model fits on the first print.)*

| Item / Space | Key Dimensions | Notes / Mounting Surface |
| --- | --- | --- |
| Wall Control panel(s) | `25.4 mm` (`1"`) vertical slot pitch | Reference starter pack test-printed in PLA; moving to PETG |
| *(Add battery platforms, tools, shelf clearances...)* | — | — |
