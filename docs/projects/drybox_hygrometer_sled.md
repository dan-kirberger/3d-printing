# Drybox Hygrometer Sled — Project Handoff

Zero-tape drop-in floor sled for 4L cereal-container filament dryboxes: mounts a rectangular mini hygrometer flush behind the narrow clear front wall and holds desiccant packets in a vented rear bay on the opposite side of the Bambu Lab 1 kg spool.

## Start here
**As of 2026-12-23:** v2 (`54.0 × 199.17 × 40.0 mm`, `27.75 cm³` / `~28–30 g` PLA, `0.05%` overhangs, `0.0000 mm³` digital clearance) is **printed and verified working great** in a 4L cereal drybox with a rectangular mini hygrometer, Bambu Lab 1 kg spool, and rear desiccant packet. Ready for batch printing (`4×` sleds per X2D build plate) from `<library>/prints/drybox_hygrometer_sled/`.

**Next steps, in order**
1. Batch-print as many sleds as needed for remaining 4L dryboxes (`4×` per X2D plate from `<library>/prints/drybox_hygrometer_sled/1x_drybox_hygrometer_sled_v2.step`).
2. Tracked tooling follow-up (separate scope): [#60](https://github.com/dan-kirberger/3d-printing/issues/60) — headless Bambu Studio CLI slicing / shell-aware weight estimates in `tools/inspect_part.py`.

**What works today**
- v2 sled (`54.0 × 199.17 × 40.0 mm`, `46 mm` floor ends, `44 mm` flat middle ladder, `39 mm` front window / `4 mm` bottom lip, `46 mm` flat-on-bed rear leaf spring, vented `50 mm` inner rear desiccant bay): **printed** (verified working great on Bambu Lab X2D).
- v2 digital assembly checks (`9/9` checks `[PASS]`, `0.0000 mm³` overlap across hygrometer seated/drop-in, Bambu spool centered/`-6 mm` forward, and rear desiccant packet): **simulated** (`models/drybox_hygrometer_sled_assembly.py`).
- v2 flat-on-bed rear compliant leaf spring (`L = 20.2 mm`, `t = 0.9 mm`, `1.82%` peak strain at `5.5 mm` travel): **printed** & **simulated**.

## Files and commands
| What | Where |
| --- | --- |
| Shared parametric dimensions | `models/lib/drybox_sled.py` |
| Printable sled CAD model (v2) | `models/drybox_hygrometer_sled.py` |
| Digital assembly & clearance checker | `models/drybox_hygrometer_sled_assembly.py` |
| Staged v2 fit-test print bundle | `<library>/prints/drybox_hygrometer_sled/` |

```powershell
uv run python tools/inspect_part.py models/drybox_hygrometer_sled.py
uv run python -m models.drybox_hygrometer_sled_assembly
```
Expected: `Watertight=YES`, `X2D Fit: Single-Nozzle=YES | Dual-Nozzle=YES`, `Warnings: None`, all 9 digital assembly checks `[PASS]` with `0.0000 mm^3` overlap.

## Open questions
- None — v2 printed and verified ready for batch production.

## History
### v2 — 2026-12-23 — printed
- **Why:** v1 fit-test photos showed 4 clear issues: (1) container's inward side finger-grip indents pinched the `66 mm` wide side rails/ramps; (2) `62 mm` rear bay and `58 mm` rear spring rode up on curved bottom-side container corners, tilting the sled; (3) hygrometer felt barely grabbed (`42 mm` window / `2.5 mm` bottom lip left lots of unused bezel); (4) `2.5 mm` bottom chamfer on the thin `1.2 mm` rear leaf spring caused minor bottom-edge wisps.
- **Changed:**
  - Removed raised side spool ramps and narrowed middle connecting spine from `66 mm` → `44 mm` flat ladder (clears finger grips and sits cleanly between Bambu spool flanges with zero spool lift).
  - Narrowed front & rear ends to `54 mm` outer width with `4.0 mm` `45°` bottom-side chamfers (`46 mm` flat floor footprint) so both ends seat dead-flat in the floor trough.
  - Increased front bezel retention (`48.4 × 14.8 mm` pocket, `39.0 mm` LCD window, `4.0 mm` bottom lip, `34.0 mm` rear cutout).
  - Shortened rigid length `192 → 190 mm` and redesigned rear leaf spring (`46 mm` total span, `0.9 mm` arms, dead-flat on `Z = 0` with no bottom chamfer).
  - Cut solid volume ~34% (`42.02 → 27.75 cm³`, `~28–30 g` real PLA est.); now fits 4× sleds per X2D plate.
- **Result:** Watertight, `54.0 × 199.17 × 40.0 mm`, `0.05%` overhangs, all 9 digital assembly checks `0.0000 mm³`. **Printed on Bambu Lab X2D and verified working great.** Staged in `<library>/prints/drybox_hygrometer_sled/`.

### v1 — 2026-12-22 — printed
- **Why:** Initial zero-tape prototype combining bottom-front `3°` hygrometer pocket, twin `66 mm` floor rails with raised `12 mm` spool cradle humps, `62 mm` rear vented desiccant bay, and `58 mm` rear leaf spring.
- **Result:** Printed on X2D (`46 g`, `1h 34m` at `0.24 mm`, `3` walls; `inspect_part.py` `0.35×` heuristic under-predicted at `18.2 g`, prompting [#60](https://github.com/dan-kirberger/3d-printing/issues/60)). Core concept worked (LCD clearly visible at bottom-front, desiccant packet fit rear bay, Bambu spool cleared both ends), but `66 mm` rails got pinched by side finger-grip indents, `62 mm` rear bay tilted on curved bottom corners, front bezel lip felt minimal, and rear spring bottom chamfer left slight wisps.

## Decisions
- **No raised spool cradle ramps + narrow `44 mm` middle ladder** over **`66 mm` ramped rails**: Eliminates finger-grip indent pinching, removes spool-alignment sensitivity, sits cleanly between Bambu spool flanges (zero spool lift), and cuts ~34% filament.
- **Bottom-front floor sled** over **lid-underside hanger**: Keeps lids untouched for stacking, leaves spool color and front label zone unobstructed, and avoids tight `~10–15 mm` lid headroom above a 200 mm Bambu spool.
- **Desiccant bay on opposite (rear) end** over **behind the hygrometer**: Keeps silica packets `~150 mm` away across the spool so localized dry air doesn't skew humidity readings artificially low.
- **Flat-on-bed (`Z = 0`) rear leaf spring** over **chamfered thin cantilever tips**: Avoids overhanging/floating Layer 1 tips on `<= 1.2 mm` compliant beams.

## Lessons
- 4L cereal containers have deep **inward side finger-grip indents** in the front third plus strongly curved bottom-side corners — keep bottom floor contact widths `<= 46 mm` at ends and `<= 44 mm` through the middle waist.
- Never apply a `>= 2 mm` bottom chamfer to a thin (`<= 1.2 mm`) cantilevered compliant spring arm — it trims away the bed-contact edge and causes floating first-layer wisps.
- In `build123d`, never call helper functions that construct algebra `Box(...)` primitives from *inside* an active `with BuildPart():` block — algebra primitives register into the enclosing `BuildPart` context. Construct sub-parts outside `with BuildPart():`, then `add(...)` them.
