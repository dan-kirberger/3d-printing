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
- **High-poly isometric sorting note:** Above `12,000` triangles, `tools/inspect_part.py` skips triangle subdivision so painter's depth sorting in isometric subplots can occasionally make interior walls visually bleed through flat outer walls. Always cross-check the orthographic `Front`/`Right`/`Top`/`Bottom` views (or run a quick boolean volume intersection probe) before assuming an outer wall is broken.
- If anything looks off or a warning appears, revise `models/<name>.py` and re-run Step 2 until clean.

## 4. Known `build123d` & OCCT Pitfalls
- **Scooped / filleted pocket floors (`floor_r < vertical_r`):** Filleting only 2 straight bottom edges of a `RectangleRounded` when `floor_r > corner_r` produces degenerate corner pinches and non-manifold (`Watertight=NO`) shells in OCCT. Keep `floor_r <= vertical_r - 1.2 mm` and fillet the **entire closed bottom edge loop** for a 100% watertight bowl floor (see `make_scooped_pocket` in `models/lib/kitchen_drawer.py`).
- **`Compound` node reuse (`anytree.TreeError`):** Calling `.move()` on the same `Part` instance twice inside `Compound(children=...)` raises `TreeError: Cannot add node Part multiple times as child`. Always construct a fresh `Part` per instance (or `copy.copy(part)`) before moving.
- **Stepped boolean cutouts & hidden roof overhangs:** When subtracting a lower notch/cradle right next to a taller feature (e.g., a bolster rail next to a taller blade comb), never let the lower cutter overlap horizontally into the taller solid unless its `z_top` clears `max_Z + 4 mm` — otherwise it carves a tiny horizontal ceiling overhang inside the tall wall.
- **`Plane.XZ` normal direction:** `Plane.XZ` has normal `(0, -1, 0)` (`-Y`), so `Plane.XZ.offset(-y0)` sits at `Y = +y0` and `extrude(amount=-length)` extrudes toward `+Y`. Verify axis direction in a 1-liner if uncertain.
- **Rim clip / sub-bin interference:** When using flush top-rim bridge clips (`models/lib/kitchen_drawer.py`), verify clip notches sit on open wall spans (clear of internal dividers) and any removable drop-in sub-bins stop below `H - clip_leg_drop`.

## 5. Skeleton Fit-Test Strip Pattern (For New Custom Tool Cradles)
Before printing a `> 100 g` plate containing a brand-new custom cradle, comb, or snug mount, build a companion `models/<name>_test.py` (`~15–35 g`, ~20 min at `0.28 mm` draft):
- Keep the **exact floor thickness** (`Z`) and **exact internal length/width reference walls** so the user can drop the real tool in and test length, shroud/handle clearance, and vertical height clearance directly in place.
- Leave the non-functional side walls open (low `6 mm` base lip rails) to save filament and make side-on clearance inspection effortless.
- Once verified, port the exact cradle constants into the production plate script.

## 6. Handoff
1. **Stage a print-ready bundle** in `exports/to_print/<batch_name>/` containing pure copies of the exact `.step` files to print right now (prefixed with quantities like `1x_<name>.step`, `2x_<name>.step`) plus a short `PRINT_NOTES.txt` (material, layer height, walls, infill, supports, optional parts). Duplicates are intentional and git-ignored so parallel sessions stay cleanly separated.
2. **Multi-plate assembly guide (`>= 3` plates):** Generate a color-coded labeled 2D+3D assembly diagram (`renders/<project>_assembly_guide.png`) showing piece labels, orientations, and connector/clip locations at a glance.
3. Report the final dimensions, printability summary, and clickable links to:
   - The print-ready staging folder (`exports/to_print/<batch_name>/`) and its `PRINT_NOTES.txt`
   - The parametric script (`models/<name>.py`)
   - The exported `.step` file (`exports/<name>.step`) for Bambu Studio
   - Offer to open it directly in Bambu Studio via the `bambu-x2d-slicing` skill.
