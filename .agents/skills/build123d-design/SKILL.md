---
name: build123d-design
description: >-
  Use this skill whenever designing, modifying, or iterating on a 3D printable
  parametric CAD model using build123d, exporting STEP/STL/3MF files, or
  running visual inspection and printability checks for the Bambu Lab X2D.
---

# Parametric CAD Design & Visual Inspection (`build123d`)

Follow this iterative loop whenever creating or updating a 3D printable model in this workspace.

## 1. Author Parametric Script in `models/<name>.py`
- Keep all key dimensions, wall thicknesses, fillets, and FDM clearances as named constants at the top of the file so adjustments are effortless.
- Expose a `build()` function returning a `build123d` `Part`, `Solid`, or `Compound`.
- Seat the final model flat on the print bed (`Z = 0`) in its intended print orientation:
  ```python
  part = part.move(Location((0, 0, -part.bounding_box().min.Z)))
  ```
- Favor `BuildPart` / `BuildSketch` algebra or builder mode cleanly; avoid tiny degenerate edges before filleting/chamfering.
- Use `45°` chamfers on bottom bed-contact edges rather than fillets.

## 2. Export, Analyze, and Render
Run the inspection utility from the workspace root:
```powershell
uv run python tools/inspect_part.py models/<name>.py
```
This automatically:
- Exports `exports/<name>.step`, `exports/<name>.stl`, and `exports/<name>.3mf`.
- Verifies watertightness, winding, bounding box vs. Bambu X2D single-nozzle (`256×256×260 mm`) and dual-nozzle (`235.5×256×256 mm`) limits, bed contact area, and overhang surface area.
- Generates a 6-view shaded orthographic & isometric sheet at `renders/<name>_views.png`.

## 3. Visually Inspect the Render
Always inspect `renders/<name>_views.png` with `read_file` before presenting the model:
- Confirm all cutouts, mounting holes, slots, and reliefs go all the way through (or to intended blind depth) and align as requested.
- Check the Bottom (`-Z`) view to ensure a clean, flat bed-contact surface.
- Check Front/Right views against the mm axes to verify proportions and overhangs.
- If anything looks off or a warning appears, revise `models/<name>.py` and re-run Step 2 until clean.

## 4. Handoff
Report the final dimensions, printability summary, and clickable links to:
- The parametric script (`models/<name>.py`)
- The exported `.step` file (`exports/<name>.step`) for Bambu Studio
- Offer to open it directly in Bambu Studio via the `bambu-x2d-slicing` skill.
