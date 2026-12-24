---
name: bambu-x2d-slicing
description: >-
  Use this skill when the user wants to open a model in Bambu Studio, inspect
  model metadata with Bambu Studio CLI, slice a 3MF headlessly, or get slicing
  recommendations tailored to the Bambu Lab X2D dual-nozzle printer.
---

# Bambu Studio & X2D Slicing Workflow

This workspace keeps **Bambu Cloud / Bambu Handy** enabled by handing off exact `.step` or `.3mf` files to **Bambu Studio** rather than forcing LAN-only Developer Mode.

## 1. Handing Off Models to Bambu Studio GUI
- **Windows Agent Boundary**: Agent terminal commands on Windows run on an isolated desktop (`WinSta0\exebox-...`), so launching `bambu-studio.exe` GUI from the agent terminal will NOT appear on the user's visible desktop. **Do not** try to pop open the Bambu Studio GUI from `run_command` on Windows — instead deliver clickable `file://` links to `exports/<name>.step` (drag-and-drop / **File → Import**) and `exports/<name>.3mf`.
- **macOS**: `uv run python tools/bambu_studio.py open exports/<name>.3mf` invokes `open -a BambuStudio` via LaunchServices and **requires `BypassSandbox: true`** (sandboxed runs fail with `Unable to find application named 'BambuStudio'`). `tools/bambu_studio.py info` runs directly inside the sandbox.
- **Format Note**:
  - `exports/<name>.step` — preferred for dragging and dropping or **File → Import** into Bambu Studio (preserves exact B-rep curves without mesh faceting, especially valuable on curved cradles and watch pucks).
  - `exports/<name>.3mf` — high-resolution mesh (`0.05 mm` linear / `0.1 rad` angular deflection) required for Bambu Studio CLI arguments (`info`, `slice`, and CLI GUI launch). Opening a CAD-exported `.3mf` displays *"Only color and geometry data was loaded"* — this is completely normal and harmless (it simply keeps the user's active X2D printer/filament/process presets).

## 2. Inspect Metadata via CLI
```powershell
uv run python tools/bambu_studio.py info exports/<name>.3mf
```

## 3. Headless CLI Slicing (Optional / Batch)
Bambu Studio's CLI can auto-arrange, orient, and slice a `.3mf` project that already contains X2D machine/process/filament settings (or with explicit JSON presets):
```powershell
uv run python tools/bambu_studio.py slice exports/<name>.3mf --arrange --orient -o exports/<name>.sliced.3mf
```
**CLI Gotcha**: Bambu Studio's `--load-settings` does not always resolve `"inherits"` parent chains in raw preset JSONs. For reliable headless slicing, save a template `.3mf` from Bambu Studio with your X2D printer + filament presets embedded, or open the `.step` directly in Bambu Studio GUI.

## 4. Bambu Lab X2D Slicing Tips to Share with the User
- **Dual-Nozzle Support Interface**: When a part has flat internal overhangs, assign a dedicated support-interface filament to Nozzle 2 (e.g., PETG interface for PLA prints, PLA interface for PETG prints, or Bambu Support for PLA/PETG) with `Top Z distance = 0 mm` and `Top interface spacing = 0 mm` for clean undersides. The auxiliary nozzle is Bowden-fed and can't print TPU.
- **Second Nozzle = Second Color or Support**: The second (right) nozzle is used for either a second color of the same material (text, small details) or support interface. Don't assume one: ask or offer both when a design could use either. The AMS HT feeds the second nozzle and the 4-slot AMS feeds only the main (left) one, so two spools in the 4-slot AMS can't use both nozzles.
- **Check What's in Stock First**: The studio app knows the owned filaments. `GET /api/filaments/plan` (optionally `?material=PLA`) returns a one-line `summary`, a suggested `test_run` combo, and for each part filament the best in-stock second colors (`color_options`) and support-interface filaments (`support_options`). `loaded_in` and `loaded_nozzle` say where a filament is, and `ready` is true only if that slot feeds the nozzle it is needed on. `test_run.ready_for` lists what the second nozzle can do with what's loaded now. Get `<studio-url>` from `STUDIO_URL`, your personal agent config, or `<library>/projects/studio/NOTES.md` (private: keep it out of the repo), or query Studio's MCP server directly. Use it when choosing material and color, or when deciding whether a flat overhang can rely on a support interface.
- **Dual-Nozzle Footprint**: Stay within `235.5 × 256 × 256 mm` whenever both nozzles are active; single-nozzle prints can use the full `256 × 256 × 260 mm`.
- **Engineering Materials (ABS/ASA/PC/PA)**: Leverage the X2D's `65 °C` active chamber heating and a clean Engineering/Textured PEI plate to prevent warping on large flat parts.
- **Functional Parts Defaults**: `0.20 mm Standard` layer height, `3–4` wall loops, `15–20%` Gyroid infill, and outer/inner wall order when dimensional accuracy matters.
- **Quick Fit-Test Speed Settings**: Use `0.24 mm Draft` (or `0.28 mm Extra Draft`), `2` wall loops, and drop **Top/Bottom shell layers** to `2` under *Process → Strength* (on thin `4 mm` gauges, default 4–5 top/bottom shells create slow `Internal solid infill` that dominates print time).
- **Diagnosing Slow Print Estimates**: Ask the user to switch the Preview dropdown (`Color Scheme`) to **`Line Type`** or **`Layer Time`** — common culprits are `0.16 mm High Quality` (slower walls + extra layers), **`Generic PLA`** (`12 mm³/s` max volumetric speed vs. **`Bambu PLA Basic`** at `21 mm³/s`, which is ~30–40% faster), or tiny top-surface debossed text.
- **Weight Estimate Calibration**: `tools/inspect_part.py` uses a `35%` solid-volume heuristic meant for bulky parts. On lean thin-walled parts (`3.2–4.8 mm` walls with `3` wall loops), perimeters fill most of the wall thickness so actual Bambu Studio weight is typically **`45–50%`** of solid volume.
