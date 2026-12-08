# Garage 3D Printing & Organization Hub

Living planning doc for garage storage prints on the **Bambu Lab X2D** (targeted for spring tinkering once PETG is ready).
Linked from [MODELS.md](../MODELS.md) · Wall Control CAD & strength reference: [docs/wall_control_system.md](wall_control_system.md) · Shared Wall Control library: [`models/lib/wall_control.py`](../models/lib/wall_control.py).

Status legend: `[ ]` idea / backlog · `[/]` designing / fit-testing · `[x]` printed & mounted

---

## Garage Print & Mounting Standards

- **Default filament:** **PETG** (heat/creep resistance to `~75–80 °C` and better impact toughness than PLA in a garage; **ASA** as an X2D heated-chamber option for heavy continuous loads or hot exterior walls).
- **Default structural settings:** `0.20 mm` layer height (`0.4 mm` nozzle), `3–4` wall loops (`4+` on hooks/brackets), `20–25% gyroid` infill, `0%` supports where possible.
- **Mount selection rule of thumb:**
  - **Light-to-medium tools & small bins (`< ~2 kg`):** `WALL_CONTROL_STD` single or multi-mount (`25.4 mm` slot pitch, `50 mm` heavy cheeks + lower standoff bumper for cantilevered shelves/bins).
  - **Heavy power tools, 40V+ battery banks, large gear:** Screw directly into the exposed wooden **`2×4` workbench front apron / under-bench lip**, wall studs, or French cleat rails instead of overloading pegboard slots.

---

## 1. Quick Wall Control Attachments (`WALL_CONTROL_STD`)

Built on the 3-piece dovetail system (`Base Plate` + flat-printed `WallControlHooks` + slide-on attachments; see [docs/wall_control_system.md](wall_control_system.md)).

- [ ] **PETG Fit Verification Print** — 1× Base Plate + 2× Hooks + 1× reference clip in PETG (`4` walls) to confirm whether `0.25 mm` per-side dovetail clearance needs tuning before batch prints.
- [ ] **Safety Glasses Cradle (2–3 pairs)** — Horizontal nose-bridge rack so clear lenses stay off the galvanized steel panel and scratch-free (replaces dangling from metal pegs at top-center).
- [ ] **Torpedo Level Holster** — Snug vertical sleeve or horizontal cradle for the red torpedo level currently perched diagonally above the parts cabinet.
- [ ] **Unified Multi-Roll Tape Rack** — Consolidate blue painter's tape, masking/clear tape, and gray duct tape into one tiered bar or matched row of `WALL_CONTROL_STD` tape holders.
- [ ] **Tub O' Towels Wall Caddy** — Dual-mount `WALL_CONTROL_STD` ring + bottom ledge (heavy `50 mm` cheeks + lower standoff foot so one-handed wipe pulls don't pry the dovetail) to get the canister off the bench.
- [ ] **Charger Cord Clips / Vertical Cable Raceway** — Tidy the dangling black charger cords dropping down the right-hand Wall Control panels from the black metal charger shelf.
- [ ] **Husky Bit/Socket Kit Holster** — Angled Wall Control pocket on the open left panel so the red/black Husky case stands upright instead of getting buried on the bench.
- [ ] **Wide Rounded Gear Hook** — Smooth, wide-radius `WALL_CONTROL_STD` hook for lightweight bulky soft goods (e.g., orange dog harness, straps).
- [ ] **Modular Shelves & Scoop-Front Parts Bins** *(sizes TBD)* — Multi-mount on `25.4 mm` grid with `50 mm` cheeks + lower board standoff feet.

---

## 2. Dedicated Bike-Bench Zone (Around Park Tool Clamp)

Centered around the blue wall-mounted **Park Tool** bike repair clamp (middle of Wall Control wall, spare tires & Kryptonite U-lock on the far left):

- [ ] **Magnetic-Insert Parts Catch Tray** — Small `WALL_CONTROL_STD` scoop bin with recessed magnets right beside the clamp for holding derailleur bolts, valve caps, and quick-links mid-repair.
- [ ] **Bike Essentials Caddy** — Dedicated slots for metric Allen/hex keys, tire levers, chain tool, and patch kit.
- [ ] **Bike Lube & Degreaser Bottle Holsters** — Custom-diameter `WALL_CONTROL_STD` bottle sleeves sized to exact bike lube/cleaner bottles.
- [ ] **Work Glove / Shop Rag Pinch Clip** — Quick-grab hanger for yellow work gloves or shop rags right beside the bike stand.

---

## 3. Battery & Charger Storage

Right-hand Wall Control charger shelf + workbench corner below (spotted **Ryobi 40V**, **Greenworks**, and **DeWalt 20V MAX** packs/chargers):

- [ ] **DeWalt 20V MAX Slide-In Battery Docks** — Multi-mount Wall Control rail or under-bench screw-on rail for loose 20V packs.
- [ ] **Ryobi 40V Slide-In Battery Docks** — Heavy-duty screw-on mounts on the wooden `2×4` bench apron / under-bench lip (better than pegboard slots for heavier 40V packs).
- [ ] **Greenworks Battery Dock** — Confirm voltage (`40V / 60V / 80V`) and build matching slide-in wall/under-bench dock to clear the black metal shelf for chargers only.
- [ ] **Household Battery Organizer (Optional)** *(AA / AAA / 9V / CR2032 — TBD)* — Compact Wall Control bin or dispenser if needed in the garage.

---

## 4. Large Tool & Workbench Front-Apron Mounts

Uses the sturdy exposed **`2×4` wooden workbench front apron** (zero Wall Control space consumed, wood-screw strength for heavy gear):

- [ ] **Screw-On Cordless Tool Holsters** — Under-bench / front-apron holsters for drills, impact drivers, and heavier cordless tools.
- [ ] **Under-Bench Charger / Power-Strip Cable Clips** — Route cords cleanly for the right-side chargers, CAT portable jump starter, and leaf blower/bench gear.
- [ ] **Long / Bulky Tool Racks** *(clamps, levels, squares, extension cords, hoses, yard/auto gear — TBD)*

---

## Reference Measurements & Hardware Inventory

*(Spotted from Dec 2026 workbench photo — fill in exact caliper/tape measurements before generating CAD models.)*

| Item / Space | Key Dimensions | Notes / Mounting Surface |
| --- | --- | --- |
| Wall Control wall | 6 galvanized panels (`25.4 mm` / `1"` slot pitch) | Starter pack test-printed in PLA; moving to PETG; open prime space on lower-left & around bike clamp |
| Workbench front apron | Exposed wooden `2×4` edge | Ideal for direct wood-screw heavy mounts (40V batteries, drill holsters, cable clips) |
| Bike repair stand | Park Tool wall-mount clamp (center of wall) | Anchor point for bike-service zone; spare tires + Kryptonite U-lock hang to the far left |
| Battery platforms | Ryobi 40V · Greenworks *(voltage TBD)* · DeWalt 20V MAX | Chargers on black right-hand metal Wall Control shelf; loose packs on shelf & bench below |
| Tub O' Towels canister | *(Measure outer diameter & height)* | Needs heavy dual-mount `WALL_CONTROL_STD` caddy + lower standoff |
| Red torpedo level | *(Measure L × W × thickness)* | Currently perched diagonally above multi-drawer hardware cabinet |
| Husky socket/bit case | *(Measure L × W × thickness)* | Red/black case on front-center bench |
| Safety glasses (×2) | *(Measure bridge/temple clearances)* | Currently hanging from metal hooks top-center |
| CAT portable jump starter | *(Bench/lower-shelf item)* | Keep off pegboard; optional bench cord clip |
