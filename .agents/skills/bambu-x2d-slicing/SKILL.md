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
- **macOS**: `uv run python tools/bambu_studio.py open exports/<name>.3mf` invokes `open -a BambuStudio` via LaunchServices (check whether unsandboxed execution is required so LaunchServices can reach the desktop session).
- **Format Note**:
  - `exports/<name>.step` — preferred for dragging and dropping or **File → Import** into Bambu Studio (preserves exact B-rep curves without mesh faceting).
  - `exports/<name>.3mf` — high-resolution mesh (`0.05 mm` linear / `0.1 rad` angular deflection) required for Bambu Studio CLI arguments (`info`, `slice`, and CLI GUI launch).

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
- **Dual-Nozzle Support Interface**: When a part has flat internal overhangs, assign a dedicated support-interface filament to Nozzle 2 (e.g., PETG interface for PLA prints, PLA interface for PETG prints, or Bambu Support for PLA/PETG) with `Top Z distance = 0 mm` and `Top interface spacing = 0 mm` for clean undersides.
- **Dual-Nozzle Footprint**: Stay within `235.5 × 256 × 256 mm` whenever both nozzles are active; single-nozzle prints can use the full `256 × 256 × 260 mm`.
- **Engineering Materials (ABS/ASA/PC/PA)**: Leverage the X2D's `65 °C` active chamber heating and a clean Engineering/Textured PEI plate to prevent warping on large flat parts.
- **Functional Parts Defaults**: `0.20 mm` layer height, `3–4` wall loops, `15–25%` Gyroid infill, and outer/inner wall order when dimensional accuracy matters.
