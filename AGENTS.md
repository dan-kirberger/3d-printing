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
- **Dual-Nozzle Advantage**: Dedicated support-interface material on Nozzle 2 (e.g., PETG interface for PLA or vice versa, or Bambu Support filament) enables clean flat overhangs without heavy purge waste. Nozzle 2 is just as often used for a second color of the same material (text, details), so don't assume either use. The AMS HT feeds Nozzle 2 (right); the 4-slot AMS feeds only the main nozzle (left). The studio app's `GET /api/filaments/plan` lists which of these pairings are in stock right now (see the `bambu-x2d-slicing` skill), so check it before choosing material or support strategy.

## Workspace Layout
- `models/*.py` — Parametric `build123d` model scripts (version-controlled in Git). Every script should define a `build()` function returning a `Part`, `Solid`, or `Compound` oriented for printing with its bottom face resting flat on **`Z = 0`**.
- `models/lib/` — Shared reusable CAD building blocks (e.g., `models/lib/dovetail.py` for `DOVETAIL_STD`, `models/lib/kitchen_drawer.py` for thin-wall modular trays & flush rim bridge clips, `models/lib/wall_control.py` for Wall Control mounts, `models/lib/bt_gantry.py` for multi-color dual-nozzle parts), plus declarative assembly simulation & electronics registries (`models/lib/assembly_spec.py` for `ASSEMBLY_SPEC`, `models/lib/vendor_parts.json` / `vendor_parts.py` for verified vendor PCB/port datums, and `models/lib/snap_fit.py` for analytical cantilever snap-fit & Z-layer delamination checks).
- `docs/` — Project-specific idea hubs and mechanical reference notes (`docs/garage_ideas.md`, `docs/wall_control_system.md`, `docs/battletech_ideas.md`).
- `docs/projects/<project>.md` — Per-project handoff doc: current state, next steps, file map, version history, print results, decisions, and lessons learned (format and template in `docs/projects/README.md`).
- **Studio library (`<library>` / `STUDIO_LIBRARY`)**: photos, measurements, mockups, renders, print results, reference meshes, private notes, and other private or bulky project material go in the external Studio library directory (mounted at `/library` inside the Studio app; local/mounted path is configured outside this public repo via `STUDIO_LIBRARY` or your personal agent config), never in this public repo. Keep one folder per project at `<library>/projects/<project>/` (named like its `docs/projects/<project>.md`), put **print-ready exports** in **`<library>/prints/<project>/`** (easier to grab than digging into git worktrees), store **Bambu Studio X2D `.3mf` slicer templates** (embedded X2D machine, AMS/AMS HT filament slots, and process presets) in **`<library>/templates/`**, and use `<library>/inbox/` for unsorted drops and `<library>/downloads/` for third-party meshes. Code, the public handoff docs, and `MODELS.md` stay in git.
- `MODELS.md` — Tracked design backlog and status index of models to design/print.
- `import/` — Optional third-party downloaded meshes/STEP files used as reference geometry. **Git-ignored**.
- `exports/` — Generated `.step` (preferred for Bambu Studio GUI import/drag-and-drop), `.3mf` (preferred for CLI launch/info/slicing), and `.stl` files. **Git-ignored** so bulky binaries stay out of GitHub (archive milestone copies in `<library>/projects/<project>/` or regenerate anytime from `models/*.py`).
- **`<library>/prints/<project>/`** *(fallback: `exports/to_print/<batch_name>/` when no Studio library directory is mounted/configured)* — Print-ready staging folders created on handoff containing pure copies of the exact `.step` (and optionally `.3mf`) files to print right now (prefixed with quantity like `1x_` / `2x_`) plus a brief `PRINT_NOTES.txt`. Staging them in the Studio library avoids hunting inside ephemeral git worktrees and also exposes them under `/library/prints/<project>/` in Studio.
- `renders/` — 6-view shaded PNG contact sheets (`*_views.png`, including per-body RGB color shading for multi-color X2D `Compound` models) and multi-plate labeled assembly guides (`*_assembly_guide.png`) used for mandatory agent visual verification. **Git-ignored**.
- `tools/inspect_part.py` — Exports `.step`/`.stl`/`.3mf`, runs X2D printability checks (including independent per-child watertightness on multi-body/multi-color `Compound` models), and renders `renders/<name>_views.png` (supports `--exports-dir` and `--renders-dir` to write directly to an external folder such as `<library>`).
- `tools/simulate_assembly.py` & `tools/sim/` — Programmatic assembly simulator (`kinematics`, 6-DOF `retention`, `actuation`, port keep-out & 3D `cables`, `snap_fits` (beam formulas plus a check against the real CAD), spec `coverage` warnings, and headless MP4/GIF `video` rendering) driven by declarative `ASSEMBLY_SPEC` definitions (supports `--all --no-video` for CI).
- `tools/fetch_cad_part.py` — Fetches and SHA-256-verifies official vendor `.step` models from `models/lib/vendor_parts.json` into git-ignored `import/vendor_cad/`.
- `tools/validate_models.py` — Batch build, watertightness, Z=0 bed-seating, and X2D fit validator. Run it locally after changing shared code in `models/lib/` or upgrading `build123d`. GitHub checks on pull requests only lint and test the tools; they do **not** build or simulate models (that job is manual: Actions → CI → *Run workflow*).
- `tools/bambu_studio.py` — Cross-platform Bambu Studio helper (`open`, `info`, `slice`).
- `tools/check_3mf.py` — Local pre-flight `.3mf` & G-code sanity checker for Bambu Lab X2D slicer/filament gotchas (static `< 1s` linter + optional `--slice` / G-code support-spire, floating-tree, and `negative_part` cavity audit).
- `studio/` + `tools/studio_export.py` + `tools/studio_preview.py` — Studio web app (deployed on Unraid over Tailscale; live `<studio-url>` configured via `STUDIO_URL`, personal agent config, or `<library>/projects/studio/NOTES.md`): builds every `models/*.py` into a cached GLB + thumbnail + metrics bundle and shows it in a browser 3D viewer grouped by `MODELS.md` projects, plus the Studio library (`/library`), filament catalog, and live printer/AMS telemetry. Use `uv run python tools/studio_preview.py models/<name>.py --url <studio-url>` (or with `STUDIO_URL` set) to upload unmerged local models/assemblies as live 3D **Draft Previews** (`#/preview/<slug>`), and see `studio/README.md` for Studio's Streamable HTTP **MCP server** (`/mcp`). Keep `MODELS.md` links and project bullets (`- [/] **Title**`) in their current format, because the app parses them. Handoff: `docs/projects/studio.md`.
- `.agents/skills/build123d-design/` — Parametric CAD design, OCCT/build123d gotchas, digital interference checks, fit-test strips, and visual verification runbook.
- `.agents/skills/bambu-x2d-slicing/` — Bambu Studio CLI/GUI handoff, print-time diagnostics, and X2D dual-nozzle slicing runbook.
- `.agents/skills/preflight-3mf-check/` — Mandatory pre-flight `.3mf` & G-code audit workflow using `tools/check_3mf.py` with a simple, scannable user summary scorecard.
- `.agents/skills/custom-fit-workflow/` — End-to-end intake & prototyping playbook (concept mockups → local measurement sheet in `<library>` → skeleton fit-test → multi-plate assembly handoff).
- `.agents/skills/microcontroller-gadgets/` — RP2040/CircuitPython firmware, vendor STEP + port registry, and electronics enclosure co-design.
- `.agents/skills/workspace-publish/` — End-of-milestone handoff runbook: `<library>/prints/<project>/` bundle staging, archiving visuals/exports in `<library>/projects/<project>/`, `MODELS.md` indexing, and multi-session-safe Git commit & push.

## Design-for-FDM Guidelines (Default 0.4 mm Nozzle)
1. **Units & Coordinates**: Always model in **millimeters (mm)** with Z-up and the print bed at `Z = 0`.
2. **Clearances & Tolerances** (parameterize at top of each script):
   - **Precision mechanical interfaces** (dovetails, clips, pegboard/Wall Control mounts, electronics/charger pockets):
     - Press / tight fit: `0.10 – 0.15 mm` per side
     - Snug / slip fit: `0.20 mm` per side
     - Free sliding / moving clearance: `0.25 – 0.35 mm` per side
     - Threaded / M3–M5 clearance holes: nominal diameter + `0.3 – 0.4 mm` (e.g., `3.4 mm` for M3)
   - **Tape-measure furniture / storage envelopes** (wooden drawers, cabinets, shelves — usually measured casually with a tape measure, ±`1/8"`):
     - Default to **`6 – 10 mm` (`1/4" – 3/8"`) total outer clearance** (`3 – 5 mm` per side) rather than `2 – 3 mm`. A tiny visible gap along a drawer wall is harmless, whereas `1 mm` too wide ruins a multi-hour print. Reserve tight sub-millimeter tolerances for mechanical mounts (Wall Control, dovetails, snap clips) and calibrated pockets.
3. **Walls & Features**:
   - Minimum structural wall thickness: `1.6 mm` (4 perimeters at 0.4 mm line width); `2.4 mm+` for load-bearing clips/brackets.
   - Prefer **45° chamfers** on bottom edges touching `Z = 0` instead of fillets (avoids steep bottom overhangs and compensates for elephant's foot).
   - Keep unsupported overhangs `<= 45°` where practical; if steep overhangs are unavoidable, note whether X2D dual-nozzle support interface should be enabled in Bambu Studio.
4. **Standardized Modular Joinery**:
   - **Heavy / Thick-Wall Modular Dovetail (`models/lib/dovetail.py` → `DOVETAIL_STD`)**: Import `DOVETAIL_STD` for controller cradles, desk stand extensions, and thick-walled bases (`>= 10 mm` wall depth). Standard v1 profile (prints vertically along `Z`, zero overhangs): **`14.0 mm` outer throat / `22.0 mm` inner width / `6.0 mm` depth** (`≥ 4.0 mm` solid backing wall), **`8.0 mm` closed bottom floor stop**, **`0.20 mm` perpendicular flank clearance** + **`0.40 mm` inner tip clearance**.
     - **Nominal Female / Toleranced Male**: Keep all female `DOVETAIL_STD` channels at exact nominal dimensions and place all clearance tuning on male tongues/keys so printed bases stay compatible forever.
     - **Female-to-Female + Drop-In Bowtie Key for Side/Right-Angle Adapters**: When attaching a flat table-resting adapter to an existing closed-stop (`Z = 8 mm`) female channel, cut a matching female channel (`Z = 8 mm` stop) on the adapter and join both with a drop-in double-male bowtie key (`models/controller_stand_connector.py`). Avoids floating `Z = 8 mm` overhangs and lets both parts rest flat on the table (zero supports, zero cantilever sag).
   - **Thin-Wall Tray Joinery (`models/lib/kitchen_drawer.py`, verified on X2D)**: For `2.0–2.4 mm` thin-walled modular organizers where `DOVETAIL_STD` is too bulky:
     - **Flush Top-Rim Bridge Clips**: U-clips printed **on their side** (continuous perimeter loops around the U-bend for spring strength; `0.20 mm` clearance per side; `2.0 mm` flush top-rim notch; `8.0 mm` leg drop). Leaves zero interior bumps and lets individual trays lift out vertically for washing. Always place clip notches centered on open wall spans (clear of internal dividers) and keep any drop-in sub-bin rims below `H - clip_leg_drop`.
     - **Open-Center Wall-Splice Bowtie Keys**: Local `9.6 mm` inward wall pad + vertical drop-in bowtie pocket (`Z = H - 26 .. H`) to join coplanar walls end-to-end with 100% flush outer faces when a bin spans wider than the X2D `256 mm` plate.
5. **Measure Feature Splits & Favor Forgiving Fits**:
   - Never rely on overall `L × W × H` alone for tools going into slotted or cradled pockets — capture **sub-feature transitions** (e.g., knife blade vs. handle length, cutter shroud/guard span, plug/cord bend radius, or a quick photo next to a ruler).
   - Avoid hyper-form-fitting a specific brand model when a slightly forgiving cradle (e.g., `7 mm` flared pinch slot + open shroud zone) holds cleanly *and* still fits future replacement tools.
6. **Lean Print Geometry & Fast Fit-Test Strips**:
   - Whenever a large plate (`> 100 g`) introduces a new custom tool cradle, comb, or snug mount, proactively offer a cheap `~10–35 g` (~15–20 min at `0.24–0.28 mm` draft) test strip preserving exact floor thickness, reference end walls, and just the functional opening/cradle before printing the full plate.
   - **Skip debossed text on throwaway fit tests**: Tiny top-surface text balloons mesh density and adds 5–6 min/layer of slow perimeter moves. Keep flat fit gauges **`4 mm` tall** with simple geometric **through-hole pips** (`1 hole` vs `2 holes`) to identify clearance variants.
   - **Avoid solid wedges behind tilted walls**: On tall tilted stands (`10°–15°`), follow the lean angle with a uniform `4.5–4.8 mm` rear wall and add a **flared `45°` anti-tip base heel** (`Z = 0..12 mm`) instead of filling the entire back straight vertically — cuts ~40% of print time and filament with identical stability.
   - **Rubber foot recesses (`10.5 mm × 1.2 mm`)**: Each circular ceiling adds `86.6 mm²` (`346.2 mm²` for 4 corners) to `inspect_part.py`'s `>60°` overhang report; these tiny flat pockets bridge cleanly support-free.
7. **Export Formats**:
   - **`.step`** is best for dragging/importing into Bambu Studio GUI (exact B-rep curves, zero mesh faceting).
   - **`.3mf`** (exported at `0.05 mm` linear / `0.1 rad` angular deflection) is required for Bambu Studio CLI arguments (`--info`, `--slice`, CLI launch), because Bambu Studio CLI rejects `.step` command-line arguments.

## Platform Notes (Bambu Studio Handoff)
- **Windows (Antigravity agent terminal)**: Commands run on an isolated Windows desktop (`WinSta0\exebox-...`), so launching the Bambu Studio GUI from the agent terminal opens invisibly. Deliver clickable links to `exports/<name>.step` / `.3mf` for drag-and-drop, or let the user run `tools/bambu_studio.py open` from their own interactive terminal. Headless CLI (`--info`, `--slice`) works directly.
- **macOS**: `tools/bambu_studio.py info` runs directly inside the sandbox. `tools/bambu_studio.py open exports/<name>.3mf` uses `open -a BambuStudio <file>` via LaunchServices and **requires unsandboxed execution (`BypassSandbox: true`)** (sandboxed calls fail with `Unable to find application named 'BambuStudio'`). Bambu Studio's *"Only color and geometry data was loaded"* notice on CAD-exported `.3mf` files is normal and harmless — it simply preserves the user's active X2D presets.

## Multi-Session Git & Studio Library Conventions
- **Parallel-Session Git Hygiene**: Multiple Antigravity sessions may work on different projects concurrently in this repo. Always inspect `git status -s` and stage **only the specific files belonging to the current task** — never run `git add -A` or `git add .`. On macOS, read-only `git` commands run sandboxed; `git add`, `git commit`, and `git push` require `BypassSandbox: true`.
- **Canonical Project Archive (`<library>/projects/<project>/`)**: Store concept mockups, 6-view renders, measurement sheets, photos, and milestone `.step` files in the project's folder inside the Studio library (`<library>/projects/<project>/`) so GitHub stays lightweight. Keep machine-specific mount paths and private server URLs in your personal agent config or `<library>/projects/studio/NOTES.md`, never in this repo.

## Project Handoff Docs (Read First, Update Last)
`docs/projects/<project>.md` must always be enough for a new session with no chat history to continue the work.
- **Before changing a project**, read its doc, especially *Start here*, *Open questions*, and *Decisions*. If it has none, start one from the template in `docs/projects/README.md`.
- **Before ending any session that changed a project**, update *Start here* (state, next steps, unfinished work) and add a history entry for any design change, print result, or dropped approach. Mark results as **printed**, **simulated**, or **assumed**, and never assume a designed version was printed.
- **When the user reports how a print fits**, record it there, and add reusable clearances to the Calibration Log below.
- **Where things are recorded** (one home each, so nothing lives only in chat):
  - **To-dos, ideas, bugs, prints to do**: GitHub issues, labelled with the project (`studio`, `llm-deck`, `kitchen`, `controller-stand`, `garage`, `battletech`, `t300rs`, `charging-stand`, …) plus `idea`, `bug` or `print` where it fits. Open one for any follow-up you leave behind, and close it with the PR that finishes it. Long brainstorm lists stay in the hub docs (`docs/garage_ideas.md` etc.); file an issue when an idea is picked.
  - **Current state and order of work**: the project's handoff doc. Its *Next steps* link the issues rather than copy them.
  - **What changed and why**: PR descriptions and commit messages, plus a history entry in the handoff doc for design changes and print results.
  - **Rules and how-tos**: this file and `.agents/skills/`.
  - **Anything private or bulky** (photos, measurements, personal names, server names and addresses, credentials): `<library>/projects/<project>/` in the Studio library, never the repo, issues or PRs.

## Mandatory Visual Verification Loop
Before telling the user a part is ready to print:
1. Run `uv run python tools/inspect_part.py models/<name>.py`.
2. Check the printed diagnostics (watertight, dimensions, X2D single/dual fit, bed contact area, overhangs).
3. Inspect `renders/<name>_views.png` with `read_file` to verify geometry, orientation, cutouts, and proportions across all 6 views.
4. Optionally run `uv run python tools/bambu_studio.py info exports/<name>.3mf` to confirm Bambu Studio parses the mesh cleanly as manifold. Whenever handing off a packaged, sliced, or downloaded `.3mf` / `.gcode`, run `uv run python tools/check_3mf.py <file>` (with `--slice` for supported/multi-material/negative-part prints) and include the concise summary scorecard per `.agents/skills/preflight-3mf-check/SKILL.md`.
5. **Digital Assembly & Programmatic Simulation Check (Mating Parts / Multi-Part Assemblies)**: Whenever a new part connects to an existing model or multi-plate/electronics enclosure, verify **`0.000 mm³` boolean intersection** and realistic air gaps — for multi-part mechanical or electronics assemblies, declare an `ASSEMBLY_SPEC` in `models/<project>_assembly.py` and run `uv run python tools/simulate_assembly.py models/<project>_assembly.py --video` to validate swept insertion, 6-DOF retention, actuation travel, port/cable slack, snap-fit strain, and inspect the rendered assembly animation before handoff. Run `tools/fetch_cad_part.py <part_id>` for each vendor board first. **A green run only covers what the spec declares**: work through *What a green run does not prove* in `.agents/skills/build123d-design/SKILL.md` before calling a part ready to print.
6. Fix any visual or printability issues and re-verify before handing off.
7. **Multi-Plate Labeled Assembly Guide**: For any `>= 3`-plate modular build, generate a color-coded labeled 2D+3D assembly diagram (`renders/<project>_assembly_guide.png`) showing piece labels, orientations, and connector/clip locations at a glance.
8. **Stage a Print-Ready Bundle & Studio Draft Preview**: Whenever handing off a part or multi-part batch that is ready to print, copy the exact `.step` (and optionally `.3mf`) files needed for that print into **`<library>/prints/<project>/`** in the Studio library (using quantity prefixes like `1x_<part>.step` / `2x_<part>.step`) along with a concise `PRINT_NOTES.txt` (quantities, material, layer height, walls, infill, supports, and any optional parts) — fall back to `exports/to_print/<batch_name>/` only when no Studio library directory is mounted/configured. For unmerged designs, also upload a live 3D draft preview to Studio with `uv run python tools/studio_preview.py models/<name>.py --url <studio-url>` (or with `STUDIO_URL` set; `<studio-url>` comes from personal agent config or `<library>/projects/studio/NOTES.md`) so the user can orbit the model in the browser before printing.

## X2D Printer Calibration Log
Recorded real-world fit results from this Bambu Lab X2D (`0.4 mm` hardened-steel nozzle):

| Material | Feature / Joint | Clearance Used | Verified Result |
|---|---|---|---|
| **PLA** | `DOVETAIL_STD` bowtie keys & slide-in cradles | `0.20 mm` / flank (+`0.40 mm` tip) | Snug, clean slide-in fit; pull-test verified on remote stand, controller stand & right-angle adapter |
| **PLA** | Thin-wall Flush Top-Rim Bridge Clips (`2.4 mm` walls) | `0.20 mm` / side (`5.2 mm` channel for `4.8 mm` paired walls) | Snug, secure snap-on fit (verified on kitchen drawer P3↔P4) |
| **PLA** | Corner rubber-foot recesses (`10.5 mm × 1.2 mm`) | `+0.25 mm` radial on `10 mm` (`3/8"`) pads | Bridges cleanly support-free; pads seat flush & resist side shear |
| **PETG** | `WALL_CONTROL_STD` dovetail mounts & hooks | `0.25 mm` / flank (+`0.20 mm` depth) | Smooth, clean slide-in fit (`0.35 mm` felt too loose); verified on X2D via `wall_control_petg_fit_test.py` |

## Ideas & Next Tweaks to Explore
- **X2D Template `.3mf` Library (`<library>/templates/`)**: Empty Bambu Studio project `.3mf` templates with X2D machine, AMS/AMS HT filament slots, and process settings live in `<library>/templates/` so agents can package single- or multi-color models (with pre-assigned per-body `extruder` mappings, native `negative_part`/`support_blocker` volumes, and tuned support settings) into ready-to-print `.3mf` projects and verify them headlessly with Bambu Studio CLI (`--slice`). Expand as needed by saving empty AMS-synced plates from Bambu Studio (e.g., `x2d_pla_020_standard.3mf`, `x2d_petg_020_standard.3mf`).
- **Optional Future Add-ons**:
  - Organic / sculptural modeling: **Blender** + `mcp-for-blender` (`uvx mcp-for-blender`) or the **Meshy** plugin.
  - Direct printer telemetry/control: `griches/bambu-mcp` (requires LAN Only + Developer Mode on the X2D if you want MQTT write commands, which disables Bambu Cloud/Handy).
