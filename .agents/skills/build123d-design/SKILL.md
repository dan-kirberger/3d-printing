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
- **Builder-mode nested function context loss (`ValueError: A face or sketch must be provided`):** `build123d`'s `Builder._get_context()` walks immediate stack frames; putting `BuildSketch` + `extrude` inside a nested helper `def` inside `with BuildPart():` can lose the active `BuildPart` context. Inline `for` loops directly inside `with BuildPart():` (or use algebra mode).
- **Multi-body / multi-color X2D `Compound` models:** `tools/inspect_part.py` meshes each child of a `Compound` independently so touching color seams aren't falsely welded into non-manifold warnings, and preserves each child's `.color` RGB in the 6-view contact sheet.
- **Bottom rubber-foot pocket overhang warnings:** Four `10.5 mm × 1.2 mm` corner foot pockets produce `346.2 mm²` (`86.6 mm²` each) of flat `>60°` ceiling area in `inspect_part.py`. These tiny circles bridge cleanly without supports — verify `overhang_mm2` matches the foot-pocket area before hunting for a structural overhang.
- **Avoid giant solid wedges behind tilted walls:** When tilting pockets/backrests (`10°–15°`), follow the lean angle on the outer rear wall (`4.5–4.8 mm` thick) and add a flared `45°` anti-tip base heel (`Z = 0..12 mm`) rather than extending a vertical back wall all the way up — routinely saves 35–45% plastic and hours of print time.
- **Scooped / filleted pocket floors (`floor_r < vertical_r`):** Filleting only 2 straight bottom edges of a `RectangleRounded` when `floor_r > corner_r` produces degenerate corner pinches and non-manifold (`Watertight=NO`) shells in OCCT. Keep `floor_r <= vertical_r - 1.2 mm` and fillet the **entire closed bottom edge loop** for a 100% watertight bowl floor (see `make_scooped_pocket` in `models/lib/kitchen_drawer.py`).
- **`Compound` node reuse (`anytree.TreeError`):** Calling `.move()` on the same `Part` instance twice inside `Compound(children=...)` raises `TreeError: Cannot add node Part multiple times as child`. Always construct a fresh `Part` per instance (or `copy.copy(part)`) before moving.
- **Stepped boolean cutouts & hidden roof overhangs:** When subtracting a lower notch/cradle right next to a taller feature (e.g., a bolster rail next to a taller blade comb), never let the lower cutter overlap horizontally into the taller solid unless its `z_top` clears `max_Z + 4 mm` — otherwise it carves a tiny horizontal ceiling overhang inside the tall wall.
- **`Plane.XZ` normal direction:** `Plane.XZ` has normal `(0, -1, 0)` (`-Y`), so `Plane.XZ.offset(-y0)` sits at `Y = +y0` and `extrude(amount=-length)` extrudes toward `+Y`. Verify axis direction in a 1-liner if uncertain.
- **Rim clip / sub-bin interference:** When using flush top-rim bridge clips (`models/lib/kitchen_drawer.py`), verify clip notches sit on open wall spans (clear of internal dividers) and any removable drop-in sub-bins stop below `H - clip_leg_drop`.

## 5. Fast Fit-Test Strips & Digital Assembly Verification
### Fit-Test Gauges & Skeleton Strips
Before printing a `> 100 g` plate containing a brand-new custom cradle, comb, or snug mount, build a companion `models/<name>_test.py`:
- **Flat slot/dovetail gauges (`~10–15 g`, ~15–20 min at `0.24 mm` draft):** Keep height to **`4.0 mm`**, add a `0.5 mm` bottom bed chamfer so elephant's foot doesn't skew fit, and **never use tiny debossed `Text`** (which explodes triangle counts and slows top layers to 5–6 min/layer) — use simple **through-hole pips** (`1 hole` vs `2 holes`) to mark clearance variants. Note that a `4 mm` dovetail always feels slightly rockier than a tall rail; verify fit via an outward pull-test engaging the angled flanks.
- **Skeleton cradle strips (`~15–35 g`, ~20 min at `0.28 mm` draft):** Keep the **exact floor thickness** (`Z`) and **exact internal length/width reference walls** while leaving non-functional side walls open (`6 mm` base lip rails) for side-on clearance inspection.
- Once verified, import the shared dimension constants directly into the production script so test and production never drift.

### Digital Multi-Part Interference Check (`0.000 mm³`)
Whenever designing an adapter, add-on, or multi-plate interlocking system that mates to existing models:
1. Instantiate the actual `build()` functions of every mating part in a scratch verification script (plus phantom `Box` envelopes for real devices like keyboards, controllers, or chargers).
2. Assert `a.intersect(b).volume == 0.0` (exact `0.000 mm³` overlap) and print `a.distance_to(b)` for every mating pair and device clearance gap.
3. Export a combined preview STL in scratch and render a 6-view sheet with `tools/inspect_part.py` to visually confirm alignment and ergonomics before handoff.

### Programmatic Assembly Simulation (`ASSEMBLY_SPEC` & Snap-Fits)
For multi-part mechanical enclosures, snap-fit lids, sliding bases, or assemblies with moving actuators and internal cabling, declare an `ASSEMBLY_SPEC` (or `build_assembly_spec()`) in `models/<project>_assembly.py` using `models/lib/assembly_spec.py` (worked example: `models/llm_deck_assembly.py`):
- **Fetch vendor CAD first:** run `uv run python tools/fetch_cad_part.py <part_id>` for every `HardwareRef`. Without the cached STEP, specs fall back to coarse proxy blocks that can report false clashes around board components. Note which geometry a result came from.
- **Iterate fast, then run everything:** use `--checks kinematics,retention` (any of `kinematics,retention,actuation,cables,snap_fits,coverage`) while editing, then one full run before handoff. Add `--json` for per-check metrics. Exit code is non-zero on any `FAIL`.
- **Run full simulation + animation:**
  ```bash
  uv run python tools/simulate_assembly.py models/<project>_assembly.py --video
  ```
  Verifies swept multi-step insertion trajectories (with `FlexZone` snap-detent detection), 6-DOF post-assembly retention (`assert_blocked`, `assert_detent`, `allow_free`), functional actuation sweeps (`linear` click-travel, `rotary` spin, external `plug_sweep`), port keep-out & 3D cable slack routing, and renders a headless MP4/GIF cutaway animation in `renders/`.
- **Batch check across all assemblies (run locally; pull requests do not run it):** `uv run python tools/simulate_assembly.py --all --no-video`
- **Analytical cantilever snap-fit & Z-layer orientation check (`models/lib/snap_fit.py`):** Declare each printed retention clip as a `SnapFitRef` (or call `analyze_cantilever_snap()` directly) to check peak bending strain against PLA/PETG/ABS/ASA limits, tactile insertion/retention forces, and **FDM Z-layer delamination risk** (flags clips whose bending tension pulls across Z layer lines instead of continuous XY perimeters).

#### What a green run does *not* prove
The simulator only answers questions the spec asks, and treats parts as rigid. All-green is not "ready to print" until these are covered. The `coverage` checks `WARN` about the gaps they can detect (unprobed directions, unswept bodies, unlinked snap-fits, missing vendor CAD). Close each one or say why it is deliberate:
- **Retain every loose part, not just the shell.** Add a `RetentionCheck` for each board, dome, lid, and sled, covering all directions it could leave (including `-Z`: what happens when the user picks it up?). Friction-only fits show up as `escaped freely`; either add a positive stop or record the friction fit as a deliberate choice.
- **Blocked is not snug.** By default a retention check passes if the part hits something within the probe distance. Set `max_play_mm` (about `0.8` for boards) to measure the total wobble in each direction pair. Connectors that pass through a wall opening do not stop the board; its PCB edge does.
- **`SnapFitRef` numbers are typed in, so link them to the CAD.** Set `root_center` (world position of the beam root at mid-thickness and mid-width, `beam_axis` pointing to the free tip) and the simulator verifies the beam is really solid there, free on both faces, and free at its tip. Without it, a latch fused to its neighbor still passes. Add `free_length_mm` when the beam continues past the barb, and lower `min_fill` only for beveled sections. A slot closed at both ends is not a cantilever (roughly 8x the strain at the same dimensions). Measure `deflection_mm` as the real worst-case overlap.
- **Model the real assembly order.** Boards mounted on a sled or faceplate should set `rides_with="<carrier_id>"` so they are swept with it. For twist locks, add an `InsertionStep` with `rotation_deg` (one rotary step per path; positive is counter-clockwise seen from the axis tip). The video renderer shows only the translation.
- **Include everything physical.** Declare LED strips and wiring too, using a registry entry with `"step_url": null` if the vendor publishes no CAD, and label guessed dimensions as assumed. Set `CableSpec.service_offset` to the open-enclosure position of `port_a`'s board to verify the cable reaches while you connect it.
- **Check access holes against their target.** Confirm reset/boot pinholes line up with the button *and* push along its actuation axis.
- **Be suspicious of `ignore_parts` and wide `FlexZone` boxes:** each one hides real clashes. Keep them minimal and explain why.

## 6. Handoff
1. **Stage a print-ready bundle** in **`<library>/prints/<project>/`** in the Studio library (also browsable at `/library/prints/<project>/` in Studio; fall back to repo-local `exports/to_print/<batch_name>/` only when no Studio library directory is mounted/configured) containing pure copies of the exact `.step` (and optionally `.3mf`) files to print right now (prefixed with quantities like `1x_<name>.step`, `2x_<name>.step`) plus a short `PRINT_NOTES.txt` (material, layer height, walls, infill, supports, optional parts). Putting print-ready files in `<library>/prints/` avoids digging into ephemeral git worktrees.
2. **Upload a Studio 3D Draft Preview** (for unmerged branches/WIP iterations): run `uv run python tools/studio_preview.py models/<name>.py --url <studio-url>` (or rely on `STUDIO_URL`; read `<studio-url>` from your personal agent config or `<library>/projects/studio/NOTES.md`; never write private URLs into git) so the user can inspect the model or assembly in Studio's browser 3D viewer (`#/preview/<slug>`).
3. **Multi-plate assembly guide (`>= 3` plates):** Generate a color-coded labeled 2D+3D assembly diagram (`renders/<project>_assembly_guide.png`) showing piece labels, orientations, and connector/clip locations at a glance.
4. Report the final dimensions, printability summary, and clickable links to:
   - The Studio 3D draft preview link (when uploaded)
   - The print-ready staging folder (`<library>/prints/<project>/`) and its `.step` + `PRINT_NOTES.txt`
   - The parametric script (`models/<name>.py`)
   - Offer to open it directly in Bambu Studio via the `bambu-x2d-slicing` skill.
