# Filament Container Label Cards & Holder — Project Handoff

Parametric slide-in label cards (`52.57 × 16.0 × 2.70 mm`) and matching beveled dry-box label holder frame (`58.0 × 4.2 × 18.0 mm`), with bold dual-nozzle / embossed lettering for each filament type plus a blank card.

## Start here
**As of 2026-12-24:** v1.2 adds the `PLA Wood` label card (`models/filament_label_pla_wood.py`) and updates the full-set plate (`models/filament_label_cards.py`) to a 7-card `2×4` layout (`111.14 × 82.0 × 2.70 mm`). Previous v1.1 curved-back holder (`R = 250 mm`) and label cards are printed and verified good on the Bambu Lab X2D; `PLA Wood` is digitally verified and staged alongside the other 9 models in `<library>/prints/filament_labels/` (not yet printed).

**Next steps, in order**
1. Print additional copies of any label cards/holders needed as new spools or dryboxes are added (`<library>/prints/filament_labels/`).
2. Add future filament types (`ABS`, `ASA`, `TPU`, `PETG HF`, `PLA Silk`, etc.) to `LABEL_CARDS` in `models/lib/filament_labels.py` as needed.

**What works today**
- Flat label holder frame (`58.0 × 4.2 × 18.0 mm`): **printed** (reference STL fit flat surfaces; test-fit on 4L cereal drybox showed `5.5 mm` air gap when one end is pressed flush against the curved front wall).
- Curved-back cereal-drybox holder (`58.0 × 5.89 × 18.0 mm`, `R = 250 mm` concave back saddle, `1.69 mm` symmetric sagitta, `0.0%` overhangs): **printed** (verified good fit on 4L cereal filament drybox).
- Blank card (`52.57 × 16.0 × 2.70 mm`, `42.62 × 12.40 × 0.60 mm` recess) and five labeled cards (`PLA`, `PLA Metal`, `PLA Matte`, `PETG`, `PETG Matte`) + 2×3 full-set plate: **printed** (verified good on X2D).
- `PLA Wood` card (`52.57 × 16.0 × 2.70 mm`, `6.0 mm` bold lettering matching the other two-word cards) + updated 7-card `2×4` full-set plate (`111.14 × 82.0 × 2.70 mm`): **simulated** / digitally verified (`Watertight=YES`, `0.000 mm³` overlap with flat & curved holders, not yet printed).
- Studio web app export (`tools/studio_export.py`): **verified** (builds cleanly using matplotlib's bundled `DejaVuSans-Bold.ttf` with zero OS font dependencies).

## Files and commands
| What | Where |
| --- | --- |
| Shared geometry & card specs | `models/lib/filament_labels.py` |
| Slide-in label holder frame (flat) | `models/filament_label_holder.py` |
| Slide-in label holder frame (curved cereal box) | `models/filament_label_holder_curved.py` |
| Full 7-card 2×4 plate | `models/filament_label_cards.py` |
| Individual cards | `models/filament_label_{pla,pla_metal,pla_matte,pla_wood,petg,petg_matte,blank}.py` |
| Print-ready staging folder | `<library>/prints/filament_labels/` (Studio library) |
| Reference holder/card STLs | `<library>/inbox/label holders/` (Studio library) |

Rebuild and inspect all models:
```powershell
foreach ($m in @(
  'models/filament_label_holder.py',
  'models/filament_label_holder_curved.py',
  'models/filament_label_cards.py',
  'models/filament_label_pla.py',
  'models/filament_label_pla_metal.py',
  'models/filament_label_pla_matte.py',
  'models/filament_label_pla_wood.py',
  'models/filament_label_petg.py',
  'models/filament_label_petg_matte.py',
  'models/filament_label_blank.py'
)) { uv run python tools/inspect_part.py $m }
```
Expected result: all 10 models watertight (`Watertight=YES | Winding=OK`), X2D Single & Dual OK. Note that `inspect_part.py` reports `53–80 mm²` (`~2.4–3.5%`) of `>60°` overhang on labeled cards — this is solely the flat underside of the separate `label_text` color body resting solidly on the `Z = 2.10 mm` recess floor (zero actual printing overhangs).

## Open questions
- None — curved `R = 250 mm` holder and label cards printed and verified good.

## History
### v1.2 — 2026-12-24 — designed
- **Why:** Needed a matching `PLA Wood` slide-in label card alongside the existing PLA/PETG cards.
- **Changed:** Added `LabelCardSpec(slug="pla_wood", text="PLA Wood", font_size=FONT_SIZE_LONG_MM)` to `LABEL_CARDS` in `models/lib/filament_labels.py`, created `models/filament_label_pla_wood.py`, and updated `models/filament_label_cards.py` (now a 7-card `2×4` plate, `111.14 × 82.0 × 2.70 mm`).
- **Result:** Watertight (`Bodies=2`, `Watertight=YES`, `Winding=OK`), X2D Single & Dual OK, `0.000 mm³` boolean interference with `card_base`, flat holder, and curved `R = 250 mm` holder; 6-view renders inspected; staged in `<library>/prints/filament_labels/`.
### v1.1 — 2026-12-23 — printed
- **Why:** Test-fitting the flat holder against the curved front face of the 4L cereal filament drybox showed a `~5.5 mm` air gap on the unattached end when pressed flush on the opposite end.
- **Changed:** Added `back_curve_radius_mm` support to `build_label_holder()` and created `models/filament_label_holder_curved.py` (`CURVED_HOLDER_RADIUS_MM = 250.0 mm`, derived from the `5.5 mm` end-gap measurement + photo reflection arc fit → `1.69 mm` symmetric sagitta across `58 mm`, sweeping from `4.20 mm` center depth to `5.89 mm` at the left/right edges while keeping the front card slot 100% flat).
- **Result:** Watertight, `0.0%` overhangs, `0.000 mm³` interference with both seated card/text and phantom `R = 250 mm` container cylinder; staged in `<library>/prints/filament_labels/`; **printed & verified good** on the Bambu Lab X2D.
### v1 — 2026-12-22 — designed
- **Why:** Needed custom-labeled slide-in cards (`PLA`, `PLA Metal`, `PLA Matte`, `PETG`, `PETG Matte`, plus blank) matching an existing beveled filament container label holder.
- **Changed:** Reconstructed both the reference holder frame (`58.0 × 4.2 × 18.0 mm`, `0.8 mm` top lead-in chamfer, `R=3.0` outer / `R=0.4` slot fillets) and blank card (`52.57 × 16.0 × 2.70 mm`, `R=0.25` bottom / `R=2.0` top edge fillets, `45°` dovetail flanks, `42.62 × 12.40 × 0.60 mm` front recess with uniform `1.80 mm` rim) 1:1 in `models/lib/filament_labels.py`. Added raised flush lettering (`Z = 2.10 → 2.70 mm`) as a separate color body using matplotlib's bundled `DejaVuSans-Bold.ttf` (`8.5 mm` for `PLA`/`PETG`, `6.0 mm` for 2-word labels). Created the holder script, 6 individual card scripts, and 1 combined 2×3 plate script.
- **Result:** All 8 models verified watertight and digitally fit-checked (`0.256 mm` perpendicular dovetail flank clearance, `0.000 mm³` overlap between holder, card base, and lettering); staged in `<library>/prints/filament_labels/`.

## Decisions
- **2-body `Compound` (`card_base` + `label_text` sitting on `Z = 2.10 mm`)** over debossed or fused single-body text: supports zero-waste X2D dual-nozzle 2-color text, layer-height swap at `Z = 2.10 mm` (rim + text), and single-color embossed relief from the exact same `.step`/`.3mf` file.
- **Bundled `DejaVuSans-Bold.ttf` from `matplotlib`** over OS system fonts (e.g. Arial/Segoe UI): builds identically on Windows, macOS, GitHub CI, and the Linux Unraid Studio Docker container without installing extra fonts.
- **Exact casing (`PLA Metal`, `PLA Matte`, `PETG Matte`)** over all-caps: matches requested labels verbatim and allows larger cap height (`6.0 mm` → `1.13 mm` stem width) inside the `42.62 mm` recess.

## Lessons
- Using `Path(matplotlib.get_data_path()) / "fonts/ttf/DejaVuSans-Bold.ttf"` in `build123d.Text(..., font_path=...)` is a reliable cross-platform font source for any model that must also build inside `studio/Dockerfile` (`python:3.12-slim-bookworm`).
