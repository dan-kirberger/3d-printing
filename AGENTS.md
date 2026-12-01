# Bambu Lab X2D — Agentic 3D Printing Workspace Rules

This workspace is a cross-platform (macOS + Windows) parametric CAD and prototyping studio configured for a **Bambu Lab X2D** paired with **Bambu Studio** (keeping Bambu Cloud / Bambu Handy enabled).

## Quickstart (macOS & Windows)
1. Install [`uv`](https://docs.astral.sh/uv/) and **Bambu Studio** (default install location on macOS `/Applications/BambuStudio.app` or Windows `C:\Program Files\Bambu Studio\`, or override via `BAMBU_STUDIO_EXE`).
2. Sync the Python 3.12 CAD environment:
   ```bash
   uv sync
   ```
3. Build, verify printability, and render a 6-view inspection sheet:
   ```bash
   uv run python tools/inspect_part.py models/desk_cable_clip.py
   ```

## Printer Hardware Profile: Bambu Lab X2D
- **Build Plate**: `256 × 256 mm`
- **Single-Nozzle Build Volume**: `256 × 256 × 260 mm` (X × Y × Z)
- **Dual-Nozzle Build Volume**: `235.5 × 256 × 256 mm` (account for dual-toolhead clearance whenever using both nozzles)
- **Hotends**: Dual hardened-steel nozzles (default `0.4 mm`), up to `300 °C`
- **Heatbed / Chamber**: Up to `120 °C` bed, active chamber heating up to `65 °C` (suitable for PLA, PETG, TPU, ABS, ASA, PC, PA/CF)
- **Dual-Nozzle Advantage**: Dedicated support-interface material on Nozzle 2 (e.g., PETG interface for PLA or vice versa, or Bambu Support filament) enables clean flat overhangs without heavy purge waste.

## Workspace Layout
- `models/*.py` — Parametric `build123d` model scripts (version-controlled in Git). Every script should define a `build()` function returning a `Part`, `Solid`, or `Compound` oriented for printing with its bottom face resting flat on **`Z = 0`**.
- `models/lib/` — Shared reusable CAD building blocks (e.g., `models/lib/dovetail.py` defining `DOVETAIL_STD`, our standardized vertical sliding dovetail joint for modular attachments across projects).
- `MODELS.md` — Tracked design backlog and status index of models to design/print.
- `exports/` — Generated `.step` (preferred for Bambu Studio GUI import/drag-and-drop), `.3mf` (preferred for CLI launch/info/slicing), and `.stl` files. **Git-ignored** so bulky binaries stay out of GitHub (sync via Google Drive or regenerate anytime from `models/*.py`).
- `renders/` — 6-view shaded PNG contact sheets (`*_views.png`) used for mandatory agent visual verification. **Git-ignored**.
- `tools/inspect_part.py` — Exports `.step`/`.stl`/`.3mf`, runs X2D printability checks, and renders `renders/<name>_views.png` (supports `--exports-dir` and `--renders-dir` if storing exports in Google Drive).
- `tools/bambu_studio.py` — Cross-platform Bambu Studio helper (`open`, `info`, `slice`).
- `.agents/skills/build123d-design/` — Parametric CAD design & visual verification runbook.
- `.agents/skills/bambu-x2d-slicing/` — Bambu Studio CLI & X2D dual-nozzle slicing runbook.

## Design-for-FDM Guidelines (Default 0.4 mm Nozzle)
1. **Units & Coordinates**: Always model in **millimeters (mm)** with Z-up and the print bed at `Z = 0`.
2. **Clearances & Tolerances** (parameterize at top of each script):
   - Press / tight fit: `0.10 – 0.15 mm` per side
   - Snug / slip fit: `0.20 mm` per side
   - Free sliding / moving clearance: `0.25 – 0.35 mm` per side
   - Threaded / M3–M5 clearance holes: nominal diameter + `0.3 – 0.4 mm` (e.g., `3.4 mm` for M3)
3. **Walls & Features**:
   - Minimum structural wall thickness: `1.6 mm` (4 perimeters at 0.4 mm line width); `2.4 mm+` for load-bearing clips/brackets.
   - Prefer **45° chamfers** on bottom edges touching `Z = 0` instead of fillets (avoids steep bottom overhangs and compensates for elephant's foot).
   - Keep unsupported overhangs `<= 45°` where practical; if steep overhangs are unavoidable, note whether X2D dual-nozzle support interface should be enabled in Bambu Studio.
4. **Standardized Modular Dovetail (`models/lib/dovetail.py` → `DOVETAIL_STD`)**:
   - Whenever designing modular/interlocking accessories (controller cradles, add-on trays, desk stand extensions), import `DOVETAIL_STD` from `models/lib/dovetail.py` instead of inventing ad-hoc dovetail dimensions.
   - Standard v1 profile (prints vertically along `Z`, zero overhangs): **`14.0 mm` outer throat / `22.0 mm` inner width / `6.0 mm` depth** (`≥ 4.0 mm` solid backing wall), **`8.0 mm` closed bottom floor stop**, default **`0.20 mm` perpendicular flank clearance** + **`0.40 mm` inner tip clearance** (tune `default_clearance` once calibrated on the X2D).
5. **Export Formats**:
   - **`.step`** is best for dragging/importing into Bambu Studio GUI (exact B-rep curves, zero mesh faceting).
   - **`.3mf`** (exported at `0.05 mm` linear / `0.1 rad` angular deflection) is required for Bambu Studio CLI arguments (`--info`, `--slice`, CLI launch), because Bambu Studio CLI rejects `.step` command-line arguments.

## Platform Notes (Bambu Studio Handoff)
- **Windows (Antigravity agent terminal)**: Commands run on an isolated Windows desktop (`WinSta0\exebox-...`), so launching the Bambu Studio GUI from the agent terminal opens invisibly. Deliver clickable links to `exports/<name>.step` / `.3mf` for drag-and-drop, or let the user run `tools/bambu_studio.py open` from their own interactive terminal. Headless CLI (`--info`, `--slice`) works directly.
- **macOS**: `tools/bambu_studio.py open` uses `open -a BambuStudio <file>` via LaunchServices and `/Applications/BambuStudio.app/Contents/MacOS/BambuStudio` for CLI commands (`info`, `slice`). Verify on macOS whether sandboxed agent runs allow `open -a BambuStudio` or need unsandboxed execution.

## Mandatory Visual Verification Loop
Before telling the user a part is ready to print:
1. Run `uv run python tools/inspect_part.py models/<name>.py`.
2. Check the printed diagnostics (watertight, dimensions, X2D single/dual fit, bed contact area, overhangs).
3. Inspect `renders/<name>_views.png` with `read_file` to verify geometry, orientation, cutouts, and proportions across all 6 views.
4. Optionally run `uv run python tools/bambu_studio.py info exports/<name>.3mf` to confirm Bambu Studio parses the mesh cleanly as manifold.
5. Fix any visual or printability issues and re-verify before handing off.

## Ideas & Next Tweaks to Explore
- **X2D Template `.3mf`**: Save an empty `.3mf` project from Bambu Studio with your preferred X2D machine, AMS filament slots, and process settings into `profiles/x2d_template.3mf` so headless CLI slicing (`--slice 0 --export-3mf`) inherits your exact presets cleanly.
- **Printer Calibration Log**: Record actual measured clearances from your X2D (PLA, PETG, ABS/ASA) in this file once you print a tolerance gauge so future parts fit on the first try.
- **Optional Future Add-ons**:
  - Organic / sculptural modeling: **Blender** + `mcp-for-blender` (`uvx mcp-for-blender`) or the **Meshy** plugin.
  - Direct printer telemetry/control: `griches/bambu-mcp` (requires LAN Only + Developer Mode on the X2D if you want MQTT write commands, which disables Bambu Cloud/Handy).
