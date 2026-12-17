# Wall Control Modular Dovetail System — Reference & Design Notes

Reverse-engineered from the MakerWorld Wall Control starter pack (`exports/Wall_Control_-_All(2).3mf`, git-ignored local reference) and codified into the reusable CAD library [`models/lib/wall_control.py`](../models/lib/wall_control.py).

## 1. How the 3-Piece Mount Locks Together

1. **`WallControlHooks` (×2 per Base Plate)** — printed **flat on their side** (`3.90 mm` Z height):
   - Overall size: `34.90 mm` long × `12.80 mm` max depth × `3.90 mm` thick (`2.00 mm` hook blade + `1.90 mm` stepped retaining flange, `1.10 mm` wide along the front edge).
   - Flat printing aligns continuous filament strands lengthwise along the hook curve—**zero layer-line shear** at the hook neck.
2. **Male `Base Plate`** ([`models/wall_control_base_plate.py`](../models/wall_control_base_plate.py)) — printed **flat on `Z = 0`**:
   - Overall size: `39.50 × 35.00 × 3.00 mm` (`3490.625 mm³`, `0.0%` overhangs).
   - Dovetail taper: `35.50 mm` narrow wall-facing back (`Z = 0`) → `39.50 mm` wide front face (`Z = 3.0`), giving a **`33.69°` flank angle** (`2.0 mm` flare over `3.0 mm`).
   - Stepped hook slots (×2, symmetric around `X = 0`, `25.00 mm` tall):
     - Through-slot: `2.25 mm` wide (`X = ±11.50 .. ±13.75`, **`25.25 mm` center-to-center** ≈ 1″ Wall Control slot pitch).
     - Front counterbore pocket: `4.00 mm` wide (`X = ±9.75 .. ±13.75`) × `1.25 mm` deep (`Z = 1.75 .. 3.0`) so the hook's `1.10 × 3.90 mm` flange seats completely flush.
3. **Female Attachment Pocket** (identical across all 10 reference holders):
   - Backplate width: `44.00 mm` standard (`48–50 mm` recommended for heavier shelves/bins).
   - Dovetail recess on the wall-facing back (`+Y`): `3.00 mm` deep, `36.00 mm` outer throat → `40.00 mm` inner width (**`0.25 mm` clearance per side**).
   - Open from bottom (`Z = 0`) up to a **flat bridged roof stop at `Z = 35.00 mm`** (prints upright with zero supports).
   - Sliding an attachment down onto the Base Plate physically covers and traps both hooks inside their pockets.

## 2. Exact Dimension Summary (`WALL_CONTROL_STD`)

| Feature | Dimension (mm) | Notes |
| --- | ---: | --- |
| Wall Control vertical slot pitch | `25.40` | Nominal 1″ steel board grid |
| Base Plate slot center spacing | `25.25` | Fits two adjacent 1″ slots |
| Base Plate width (back → front) | `35.50 → 39.50` | `33.69°` flank angle from normal |
| Base Plate height × depth | `35.00 × 3.00` | Printed flat on `Z = 0` |
| Female pocket width (throat → inner) | `36.00 → 40.00` | `0.25 mm` per-side clearance |
| Female pocket depth × stop height | `3.00 × 35.00` | Bridges cleanly at `Z = 35.0 mm` |
| Standard vs. heavy backplate width | `44.00` / `50.00` | `2.0 mm` vs. `5.0 mm` cheek neck |
| Minimum multi-mount spacing | `50.80` (`2×` slots) | Prevents `39.5 mm` base plates colliding |

## 3. Strength Assessment & Reinforcement Rules (Shelves & Bins)

- **Great as-is for close-to-wall tools:** Snippers, pliers, screwdrivers, knives, tape rolls, and small spray/glue bottles load the hooks primarily in downward shear.
- **Weak points under cantilevered loads (shelves / deep bins sticking out 80–150 mm):**
  - Short `35 mm` vertical engagement height creates tipping/peeling torque on the top of the dovetail cheeks and the `1.10 mm` hook retaining flange.
  - Standard `44 mm` backplates only leave `2.0 mm` wide dovetail cheeks at the inner corner.
- **How to build strong custom shelves & bins (staying 100% compatible with the same Base Plate + Hooks):**
  1. **Use multi-mounts** (`num_mounts=2+`, `pitch_slots=2` or `3`, i.e., `50.8 mm` or `76.2 mm` centers) for any bin/shelf wider than `~75 mm`.
  2. **Use `heavy=True` (`50 mm` backplate width, `7 mm` thickness)** to widen the dovetail cheeks from `2.0 mm` to `5.0 mm`.
  3. **Add a lower standoff bumper/foot** extending down against the steel panel below the base plate so outward tipping force pushes into the board instead of prying the dovetail open.

## 4. Material & Bambu Lab X2D Slicer Recommendations (Garage)

- **Reference `.3mf` profile (light-duty):** Creator sliced at `0.20 mm`, `2 wall loops`, `15% grid` infill, `PLA`.
- **Recommended garage production profile:**
  - **Filament:** **PETG** (better heat/creep resistance up to `~75–80 °C` and less brittle snapping than PLA in a garage; **ASA** is a good X2D heated-chamber option if the garage exceeds `~40 °C` or gets direct sun).
  - **Layer height:** `0.20 mm` (`0.4 mm` nozzle)
  - **Walls:** `4 wall loops` (makes hooks and dovetail cheeks solid)
  - **Infill:** `20–25% gyroid` or `cubic` (avoid `grid` crossing rubs in PETG)
  - **Supports:** Disabled (`0%` supports needed)
- **PETG Fit Check (Verified on X2D):** Tested `wall_control_base_plate.py` + `wall_control_hooks.py` + `wall_control_petg_fit_test.py` in PETG — **`0.25 mm` per-side clearance (+`0.20 mm` depth)** slides smoothly and snugly (`0.35 mm` felt too loose). Default `WALL_CONTROL_STD` clearances work out-of-the-box in PETG!

## 5. Quick CAD Usage Example

```python
from models.lib.wall_control import WALL_CONTROL_STD

# Build a reinforced dual-mount backplate spaced 2 slots (50.8 mm) apart:
backplate = WALL_CONTROL_STD.build_mount_backplate(
    num_mounts=2,
    pitch_slots=2,
    height=45.0,
    heavy=True,
)
# Union your shelf/bin/tool geometry onto the front face (Y <= -7.0 mm).
```
