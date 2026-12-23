---
name: custom-fit-workflow
description: >-
  Use this skill when starting a custom-fitted 3D-printed organizer, mount,
  stand, or multi-plate storage project (drawers, Wall Control garage bins,
  charging stands) — covers visual layout mockups before measuring, local-first
  Google Sheet measurement intake, skeleton fit-tests, and labeled multi-plate
  assembly handoffs.
---

# Custom-Fit 3D Print Intake & Prototyping Workflow

Follow this 4-phase workflow whenever designing custom-fitted organizers or multi-part enclosures around real-world spaces and objects. It avoids wasted measuring, minimizes permission prompts, and catches fit surprises with cheap test prints instead of big reprints.

---

## Phase 1 — Photo, Rough Envelope & Architecture Trade-Off
1. Ask for **1–2 photos** of the current space/items plus the **rough bounding envelope** (e.g., drawer `W × D × H`, accessible vs. obscured depth, shelf/wall span).
2. Evaluate architecture upfront before committing to a standard grid:
   - Check whether standard grids (e.g., `42 mm` Gridfinity) leave excessive edge slop or awkward quantization for long/bulky items vs. **custom wall-to-wall interlocking X2D tiles** (`<= 245 × 245 mm` per plate) or a hybrid.
   - Look for spatial wins early: obscured back zones (great for sideways long tools or pull-out rear backstop bins), vertical blade/tool slots, and swappable flex bins for zones whose contents may evolve.

## Phase 2 — Visual Mockups *Before* Exact Measurements
Don't ask the user to measure 15 objects before they've picked a layout!
1. Draft **2–3 distinct, X2D-printable layout options** (`<= 245 mm` tiles, realistic wall thicknesses).
2. Present them visually before taking exact measurements:
   - **Interactive Scaled Layout Explorer** (standalone `generative_ui` HTML artifact): top-down exact-scale blueprint + rotatable 3D massing preview, X2D plate-split overlay, overhang/dead-zone overlay, and clickable compartment inspector.
   - **1–2 Photorealistic Concept Renders** (`image-generator` subagent) showing the top options in context (matching wood/wall/desk environment and filament color) so the user can react intuitively.
3. Converge on the winning layout and drop any unwanted items/features *before* creating the measurement form.

## Phase 3 — Local-First Google Sheet Measurement Intake (Minimal Prompts)
Once the layout direction is chosen, generate a clean, effortless measurement sheet saved in the project's subfolder under the user's **3D Printing** Google Drive folder (`1aJKtAWvQf212QndIWwLCGoR3UPNwtd_T`).

### Why Local-First (`.xlsx` → Single Upload)?
Building and formatting a spreadsheet via repeated `gsheets mutate` calls triggers many individual permission prompts. Instead:
1. **Build the formatted `.xlsx` locally in scratch** using Python (`openpyxl` if installed in `.venv`, or a lightweight pure-stdlib XML/ZIP `.xlsx` generator — runs 100% offline inside the sandbox with zero Drive/Sheets mutation prompts):
   - **Title banner + frozen header rows** (`Rows 1–3`)
   - **Clear sections** mapped to each printed zone/plate
   - **Color-coded Priority column** (`Required` / `Helpful` / `Optional`)
   - **Shaded user-input columns:** `Value (in)` (Col D) **or** `Or Value (mm)` (Col E), plus **`Auto CAD (mm)`** (Col F) using `=IF(E5<>"",E5,IF(D5<>"",ROUND(D5*25.4,1),""))` (note that fractions like `=13+15/16` work directly in Col D!)
   - **Explicit Feature-Split Rows (Critical Lesson):** Never ask only for overall `L × W × H` on cradled/slotted tools! Always include rows for **internal transitions**:
     - Knives: *overall length* **AND** *blade length vs. handle length* + *handle thickness*
     - Cutters / hand tools: *overall length* **AND** *shroud / guard / bulky-body span* + *asymmetric offset*
     - Electronics / chargers: *device size with case* **AND** *cable exit / connector bend clearance*
   - **Preferences section** at the bottom with dropdown validation (slot counts, orientation choices, filament/material) — keep non-dimensional counts/choices out of the `in → mm` formula column!
   - **Generous column widths & row heights** (e.g., `30+ px` rows, wide description/input columns) so wrapped text never clips.
2. **Upload in ONE command** as a native Google Sheet:
   ```bash
   gdrive mutate upload /path/to/measurements.xlsx --mime-type "application/vnd.google-apps.spreadsheet" --parent <PROJECT_FOLDER_ID>
   ```
   *(If the project subfolder doesn't exist yet, create it once with `gdrive mutate mkdir "<Project Name>" --parent 1aJKtAWvQf212QndIWwLCGoR3UPNwtd_T`, or upload directly to `1aJKtAWvQf212QndIWwLCGoR3UPNwtd_T` if the user wants minimum prompts.)*
3. **Verify visually (`readonly`, zero prompts):** Export page 1 via `gsheets readonly export <ID> <scratch>/preview.pdf --format pdf` (or `gdrive readonly export`) and inspect with `read_file` to confirm zero clipped lines or formula errors.
4. **Read back filled values (`readonly`, zero prompts):** When the user says they filled it in, read with `gsheets readonly read-all <ID> --json` (or `gdrive readonly export <ID> <scratch>/sheet.csv --format csv`).
5. **Link the Sheet & Drive folder in `MODELS.md`** so future sessions can always find them immediately.

## Phase 4 — Fit-Test First → Full Parametric Suite → Labeled Assembly Handoff
1. **Shared Parametric Config (`models/lib/<project>.py`):** Put every measured dimension, clearance, wall thickness, and seam coordinate in one frozen dataclass so revisions propagate cleanly across all plates.
2. **Apply "Tape-Measure Margin" to Outer Envelopes vs. Tight Tolerances to Mechanical Mounts:**
   - Treat casual tape-measure drawer/shelf/cabinet numbers as **±`1/8"` (`±3 mm`) approximations** — leave **`6 – 10 mm` (`1/4" – 3/8"`) total outer width/depth buffer** (`3 – 5 mm` per side) so slight wood taper, drawer slides, or rounding never jam a multi-plate organizer.
   - Reserve tight `0.15 – 0.25 mm` tolerances strictly for precision interfaces (Wall Control hooks, dovetail/bowtie keys, rim clips, charger pucks).
3. **Design Forgiving Cradles:** Leave reasonable tolerance so replacement tools/models still fit — avoid hyper-form-fitting unless the user asks for an exact press-fit (e.g., charging puck).
4. **Proactive Skeleton Fit-Test Strip:** Before printing any `> 100 g` plate with a brand-new tool cradle or comb, build a fast `~15–35 g` open-sided test strip (`models/<project>_<part>_test.py`, sliced at `0.28 mm` draft) preserving exact floor thickness, end length walls, and just the functional cradle.
5. **Build, Verify & Check Assembly Overlaps:**
   - Run `tools/inspect_part.py` on every printable plate and visually inspect all `renders/*_views.png` sheets.
   - Maintain a `models/<project>_assembly.py` reference script and verify **zero pairwise boolean overlaps** across all assembled plates and drop-in inserts.
6. **Labeled Multi-Plate Assembly Guide (`>= 3` plates):**
   - Generate a 2-panel color-coded PNG (`renders/<project>_assembly_guide.png`): **Top-Down Labeled Seam & Clip Map** + **Slightly Exploded 3D Isometric CAD Preview** rendered directly from the real models, with every part (`P1`–`Pn`), clip, and key clearly labeled.
7. **Stage Print-Ready Bundle:**
   - Copy the exact `.step` (and optionally `.3mf`) files needed right now into **`S:\prints\<project>\`** (fallback `exports/to_print/<batch_name>/` if the `studio` share isn't mounted) with quantity prefixes (`1x_`, `2x_`) + `PRINT_NOTES.txt` (settings, quantities, recommended print order), upload a Studio draft preview (`tools/studio_preview.py`), and update `MODELS.md`.
