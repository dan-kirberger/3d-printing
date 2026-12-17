# BattleTech: Alpha Strike — Tabletop Gadgets & Terrain Plan

Living planning doc for **BattleTech: Alpha Strike** tabletop accessories, tokens, dice tower, and future terrain prints on the **Bambu Lab X2D**.
Linked from [MODELS.md](../MODELS.md).

Status legend: `[ ]` idea / backlog · `[/]` designing / fit-testing · `[x]` designed & verified

---

## Print & Filament Standards (Bambu Lab X2D)

- **Buildings, Gantry Tower & Terrain:** **Matte Black + Gunmetal Gray** PLA (dual-nozzle multi-body `.3mf`/`.step`: Matte Black structural frame + Gunmetal Gray armored blast panels, chevrons, and hex deck — or swapped). Designed support-free (`<= 45°` overhangs & internal baffles).
- **Heat Tokens:** **Red + White** PLA (dual-nozzle flush inlaid legends — `0.6 mm` top & bottom color inlays across a `3.6 mm` coin so both faces are razor-sharp with minimal purge waste).
- **Status, Movement & Objective Tokens:** **Matte Black or Gunmetal Gray + White** (or **Red**) PLA using the same `22–28 mm` flush hex coin standard.
- **Default settings:** `0.20 mm` layer height (`0.16 mm` optional for extra-crisp token text), `0.4 mm` nozzle, `3` wall loops, `15% gyroid` infill, `0%` supports.

---

## Wave 1 — First Game Night Starter Kit (Format-Proof)

Everything in Wave 1 works whether the table runs **open 3D terrain (inches)** or **hex maps**, standard `2d6` or Multiple Attack Rolls (MAR), and packs cleanly into a single travel bundle.

### 1. MechBay Gantry Dice Tower + Nested Hex Landing-Pad Tray *(Concept A — Verified)*
- [x] **Gantry Tower** — [models/bt_gantry_tower.py](../models/bt_gantry_tower.py) (`86.0 × 103.0 × 156.0 mm`, `~236 g` typical PLA, `0` warnings, Bambu Studio CLI verified manifold `2`-body dual-nozzle)
  - Concept A heavy armored Inner Sphere repair gantry: beveled Matte Black exo-frame columns, flared `45°` drop hopper, recessed Gunmetal Gray blast plates (panel seams, `45°` louver vents, bolt countersinks, lower side vent scoops), vaulted `45°` MechBay blast-door exit hood with octagonal bezel & inlaid V-chevron hazard stripes, and twin front vertical dovetail docking pockets.
  - **Alpha Strike-ready chute:** `56 × 58 mm` shaft with 2 alternating `45°` support-free tumbling baffles (staggered V-ribs, `27 mm` clear gap) + solid `26.4°` lower exit ramp (`5.6 mm` rollout lip).
- [x] **Nested Hex Landing-Pad Tray** — [models/bt_gantry_tray.py](../models/bt_gantry_tray.py) (`105.2 × 176.65 × 34.0 mm`, `~70 g` typical PLA, Bambu Studio CLI verified manifold `2`-body dual-nozzle)
  - **Play Mode:** Locks flush onto the Tower's front columns via twin vertical male dovetail rails (`0.25 mm` slip clearance) with a full-depth `58.9 × 18.6 mm` rear docking bay so the Exit Hood rests flat on the table flush with the `5.0 mm` Gunmetal beveled hex-grid landing pad (`0.000 mm³` interference verified via [models/bt_gantry_assembly.py](../models/bt_gantry_assembly.py)).
  - **Travel Mode:** Detach the tower and lay it flat on its back inside the `89.6 × 160.0 mm` hex cavity (`1.80 mm/side` & `2.00 mm/end` clearance, `0.000 mm³` interference, `~105 × 177 × 108 mm` packed).
  - Shared dimensions library: [models/lib/bt_gantry.py](../models/lib/bt_gantry.py) · Print-ready bundle: `exports/to_print/bt_gantry_dice_tower/`.

- [x] **Magnet-Free Dovetail Sleeve Dice & Marker Case** — [models/bt_dice_case_base.py](../models/bt_dice_case_base.py) & [models/bt_dice_case_lid.py](../models/bt_dice_case_lid.py) (`71.6 × 92.0 × 18.25 mm` closed, `~36–44 g` total PLA/PETG, Bambu Studio CLI verified manifold `1`-body each, `0.000 mm³` interference via [models/bt_dice_case_assembly.py](../models/bt_dice_case_assembly.py))
  - Parametric magnet-free redesign of `import/battletech case/` (`TrayBase.stl.stl` + `BTChevronLid.stl`), preserving exact 1:1 interior pockets (4× `16.5 × 40.5 × 13 mm` dice bays + 3× `60°` equilateral triangle slots) and `0.6 mm` recessed BattleTech Chevron + Hazard Stripes while removing all 8 magnets and fixing the imported lid's non-manifold mesh.
  - **Double-45° Wrap-Around Dovetail Sleeve:** Seals the tray's open side finger-cutouts when closed; prints flat & support-free on the X2D (`0.25 mm` slip clearance).
  - **Integrated Press-to-Release Thumb Latch:** Doubly-clamped `44 × 4.0 × 1.2 mm` horizontal flex bridge (`~1.1%` peak strain, `~6 N` press, `2.6 mm` over-travel stop) with `1.35 mm` vertical positive lock face + `45°` auto-click closing ramp.
  - Shared library: [models/lib/bt_dice_case.py](../models/lib/bt_dice_case.py) · Print-ready bundle: `exports/to_print/bt_dice_case/`.

### 2. Alpha Strike Hex Token Set (Dual-Color Flush Coins)
Sized at **`22 mm` flat-to-flat** (compact beside standard `31.75 mm` / `1.25"` mech hex bases), `3.6 mm` thick with chamfered finger-lift edges, double-sided flush 2-color inlays:

- [ ] **Heat Chips (`Red + White`)**
  - `8×` **Heat `1` / `2`** chips (Red body, crisp White numerals + flame/heat-bar icon).
  - `8×` **Heat `3` / `S` (Shutdown)** chips (Red w/ White `3` on side A; high-visibility inverted White w/ Red `S` + hazard rim on side B so Shutdown units pop across the table).
- [ ] **Movement & Status Chips (`Matte Black or Gunmetal + White`)**
  - `6×` **`JUMP` / `SPRINT`** chips (most frequently asked movement states in Alpha Strike).
  - `6×` **`CRIT` / `IMMOBILE`** chips (quick on-board visual flag for damaged/crippled units).
- [ ] **Objective / Control Pucks (`28 mm` hexes, `Black/Gunmetal + White or Red`)**
  - `4×` **Numbered Objectives (`1` – `4`)** with industrial crosshair/target hex border — useful in virtually every scenario.
- [ ] **Pocket Hex Token Caddy**
  - Compact snap-cap or twist-lock hex tube (or drop-in tray organizer) that holds the full token set neatly alongside dice inside the Nested Tray.

---

## Wave 2 — Future Expansions (After First Session)

Add these once we see how the group runs Alpha Strike (open terrain vs. hexes, card sleeves, terrain needs):

- [ ] **Lance Unit Card Stand** — Angled holder for `4×` sleeved `2.5" × 3.5"` Alpha Strike cards with built-in `0–1–2–3–S` sliding heat pips and a dry-erase marker rest.
- [ ] **Open-Terrain Measuring Kit** — Pocket `2" / 4" / 6"` quick-measure combat widget + interlocking `12"` range stick.
- [ ] **LoS & Arc Helpers** — Official-height `2"` Mech / `1"` Vehicle LoS silhouette templates and a drop-in `180° Front / 60° Rear` hex firing-arc gauge.
- [ ] **Rotary Hex Heat Dials (`0–1–2–3–S`)** — Click-detent two-piece dial alternative if tactile dials are preferred later.
- [ ] **BattleTech 6mm-Scale Terrain** — Fortified Hex Bunkers, HPG Relay Tower, DropShip Landing Pads, and modular industrial gantry walkways in **Matte Black + Gunmetal Gray**.
