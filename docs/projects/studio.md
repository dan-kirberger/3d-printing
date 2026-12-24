# Studio — Project Handoff

A web app on the Unraid server, reached over Tailscale. It builds every model in this repo and shows it in a browser 3D viewer with its print checks and downloads, grouped by the projects in `MODELS.md`. It also has a library tab for the `studio` share. Reference: [studio/README.md](../../studio/README.md)

## Start here
**As of 2026-12-23:** milestone 1 is **deployed on Unraid** from the Unraid template, with image `ghcr.io/dan-kirberger/studio`, which is publicly pullable. It's reachable at `https://studio.<tailnet>.ts.net` through Tailscale Serve, which passes the caller's tailnet identity, and on the LAN at port `8790`. The first build on Unraid built all 42 models with 0 failures in about 70 s. The library is mounted from `/mnt/user/studio` to `/library`.

**Next steps, in order**
1. Setup is finished (key expiry off, permissions and git polling verified on 2026-12-20). Electronics/cable layers (v2), assembly playback + drag-to-fit (v3, #24), the Filaments inventory tab (#42), Live Printer Status & AMS Inventory (v3.3, #46), the filament color wall with nozzle pairings (v3.4, #47), filament finishes (v3.5), nozzle-aware AMS pairings (v3.6, #53), the compact color wall with loaded spools (v3.7), Draft Previews for unmerged models (v3.8, #56), the Streamable HTTP MCP endpoint (`/mcp`, v3.9, #57), and the print queue (v3.10) are implemented locally. Deploying them to Unraid needs the image update (*Check for Updates → apply update*) plus reinstalling the template if you want the new `STUDIO_PRINTER_*` fields pre-populated; the first build after it takes about 4–5 min because every bundle rebuilds and the LLM Deck re-simulates.
2. Reinstall the template from the repo if it changes: `wget -O /boot/config/plugins/dockerMan/templates-user/my-studio.xml https://raw.githubusercontent.com/dan-kirberger/3d-printing/main/studio/unraid/studio.xml` in the Unraid terminal.
3. Milestone 3, print effort scorecard: [#25](https://github.com/dan-kirberger/3d-printing/issues/25).
4. Milestone 4, workhorse GPU tasks: [#26](https://github.com/dan-kirberger/3d-printing/issues/26).
5. Project pages with issues, handoff doc and share photos: [#27](https://github.com/dan-kirberger/3d-printing/issues/27).
6. 3MF files that open with their print settings, for the queue to point at: [#60](https://github.com/dan-kirberger/3d-printing/issues/60) plans the template and merge helper for print estimates; the same helper could write a project 3MF per print, with the X2D presets and that part's own settings (walls, infill, supports). First decide with the user which print styles it should cover (fine detail, quick prints, etc.); then it needs an empty X2D project saved from Bambu Studio, and a check that a merged file keeps its settings in the Bambu Studio app, not just the CLI.

All studio follow-ups are GitHub issues labelled `studio`; the issue holds the detail, this list holds the order. Private setup details (server name, addresses, SMB user, update steps) live in `<library>/projects/studio/NOTES.md`.

**What works today**
- Exporter, API, UI, library uploads (to a scratch folder): **checked locally**, plus `tests/test_studio.py` and Playwright browser E2E tests in `tests/test_studio_e2e.py`
- Docker image on Unraid, Tailscale Serve with identity, LAN port, first build from the managed clone: **verified on Unraid** 2026-12-20
- Uploads over Tailscale and from a phone, SMB-editable uploads (files `Everyone:(R,W)`, folders `Everyone:(F)` from Windows), git polling (merge of #22 picked up and rebuilt in about 1 s, all 42 from the cache): **verified on Unraid** 2026-12-20

## Files and commands
| What | Where |
| --- | --- |
| Exporter & preview CLI | `tools/studio_export.py`, `tools/studio_preview.py` |
| App (FastAPI) | `studio/app.py`, `studio/builder.py`, `studio/previews.py`, `studio/mcp.py`, `studio/printer.py`, `studio/filaments.py`, `studio/filament_pairing.py`, `studio/print_queue.py`, `studio/library.py`, `studio/config.py` |
| UI | `studio/web/` (`app.js` views + router, `viewer.js` three.js viewer, `filaments.js` filament inventory, `filament-wall.js` color wall + pair panel, `swatch.js` shared swatch painting, `printer.js` live printer status & AMS, `queue.js` print queue) |
| Image / deploy | `studio/Dockerfile`, `studio/compose.yaml`, `studio/unraid/studio.xml`, `.github/workflows/studio-image.yml` |
| Tests | `tests/test_studio.py`, `tests/test_studio_mcp.py`, `tests/test_previews.py`, `tests/test_filaments.py`, `tests/test_printer.py`, `tests/test_print_queue.py`, `tests/test_studio_e2e.py` |

```bash
uv run python tools/studio_export.py         # expect "Done: N built, M cached, 0 failed"
uv run python -m studio                      # http://localhost:8790
STUDIO_URL=http://localhost:8790 uv run python tools/studio_preview.py models/desk_cable_clip.py
uv run pytest tests/test_studio.py tests/test_previews.py -q
uv run pytest tests/test_studio_e2e.py -v    # requires `uv run playwright install chromium`
docker build -f studio/Dockerfile -t studio:dev .
```

## Open questions
- Is OrcaSlicer's CLI close enough to Bambu Studio for X2D time and grams? Tracked in #25.
- Is there a URL scheme for "Open in Bambu Studio" from the desktop browser? Unverified, so not in the UI; tracked in #27.

## History
### v3.10 — 2026-12-23 — Print queue (checked locally)
- **Why:** a small reminder of what to print next and in which colors. Printing stays ad hoc, so there is no scheduling, status or history, and nothing is sent to the printer.
- **Changed:** new *Queue* tab (`#/queue`, `studio/web/queue.js`) and `studio/print_queue.py`, stored in `print-queue.json` on the share. A job has a name plus an optional project or model, print file, note, and catalog filaments marked main or second nozzle (the second color picked starts on the second nozzle). Loaded filaments show their AMS slot. Reorder by dragging or with the arrow keys; removing offers *Undo*. *Add to queue* links on project cards and model pages. `#/?p=<project id>` scrolls to a project card. On phones the six tabs share the row's width, and wrap if the device's font is wide.
- **Print files:** a job can link a file from `prints/` on the share. 3MFs saved from Bambu Studio are marked *Settings included*, detected by `Metadata/project_settings.config` inside. The ones staged there so far hold only geometry, which is why print settings have to be redone each time; making better ones is #60.
- **Result:** API and Playwright tests pass locally at 1280 and 390 px. Touch dragging has **not** been tried on a real phone. Not yet deployed.

### v3.9 — 2026-12-22 — Streamable HTTP MCP server endpoint (`/mcp`, #57, checked locally)
- **Why:** let agent sessions across Windows, macOS, and isolated worktrees inspect built CAD models, owned filaments/X2D nozzle pairings, live printer/AMS telemetry, library share files (without local SMB mounts), and draft 3D previews directly over MCP.
- **Changed:** added standalone `studio/mcp.py` (stateless Streamable HTTP JSON-RPC 2.0 MCP handler with zero new dependencies) and mounted it in `studio/app.py` at `/mcp` (`POST /mcp`, `GET /mcp` → `405`, `DELETE /mcp` → `204`). Exposed 8 tools operating directly on Studio's in-process stores: `list_models`, `get_model_meta`, `list_filaments` (with live loaded slots and optional X2D pairing `include_plan`), `get_printer_status`, `list_library`, `read_library_file` (text size cap + Pillow image metadata + optional base64 image block up to 2 MB), `list_previews`, and `delete_preview` (integrated directly with `PreviewStore` from #56 for TTL pruning, slug validation, and atomic deletion). Added unit/API coverage in `tests/test_studio_mcp.py` and documented connecting T3 Code, Antigravity, and Claude Code via `<studio-url>/mcp` in `studio/README.md`.
- **Result:** `uv run ruff check .`, `tests/test_studio_mcp.py`, `tests/test_studio.py`, and `tests/test_previews.py` pass locally. Not yet deployed to Unraid.

### v3.8 — 2026-12-22 — Draft previews upload API, UI, and CLI (#56, checked locally)
- **Why:** preview unmerged local CAD models and multi-part assemblies in Studio's full 3D viewer (Electronics/Cables layers, Simulation panel, assembly playback scrubber, and BVH drag-to-fit) before committing or merging a PR to `main`.
- **Changed:** added `studio/previews.py` (`PreviewStore` + FastAPI router mounted in `studio/app.py` with `POST /api/previews/{slug}`, `GET /api/previews`, `GET /api/previews/{slug}`, `DELETE /api/previews/{slug}`, and `/preview-bundle/{slug}/{filename}` with `Cache-Control: no-cache`), enforcing strict slug validation, flat-archive zip-slip/symlink/extension filtering, compressed and uncompressed zip-bomb size limits, automatic TTL pruning (default 7 days), and atomic directory replacement under `STUDIO_DATA/previews/<slug>/`. Updated `studio/web/app.js` and `studio/web/style.css` to render a **Draft Previews** section on both Projects (`#/`) and Models (`#/models`), add a `DRAFT` pill and draft tile inside matching project cards, support one-click deletion, and share the full 3D viewer on `#/preview/<slug>`. Added `tools/studio_preview.py` to export a single model locally via `tools/studio_export.py`, zip its bundle in a temp directory, upload to `STUDIO_URL` / `--url`, and print the direct `#/preview/<slug>` link. Added unit, security, API, and CLI tests in `tests/test_previews.py` plus Playwright browser E2E coverage in `tests/test_studio_e2e.py`.
- **Result:** `ruff check .`, `tests/test_previews.py`, `tests/test_studio.py`, and `tests/test_studio_e2e.py` all pass locally. Not yet deployed to Unraid.

### v3.7 — 2026-12-21 — Compact color wall with finishes, and what's loaded (checked locally)
- **Why:** seeing colors at a glance by material is the useful part of the Filaments tab, but the wall used space badly, finishes were hard to tell apart (matte looked like basic), and the loaded AMS colors were easy to miss.
- **Changed:** the color wall is now the default view (*Colors*), with small swatches grouped by material and then by labelled finish; the cards are *Details* (`#/filaments?v=cards`). Matte gets a paper grain and silk a stronger sheen. The nozzle pairing panel opens only when a swatch is picked, floating at the bottom, and no longer suggests a test print (still in `/api/filaments/plan`). Both views mark loaded spools with their slot, and there is a *Loaded* toggle (`l=1`); in *Details* the loaded ones come first. This uses the live printer snapshot, so it updates when a spool changes. A loaded spool with no catalog match still shows, with a link to save it from the Printer tab. Shared swatch helpers moved to `swatch.js`. The finish, brand and stock filters are folded behind a *Filters* button (remembered per device, and it shows a count when some are active), and out-of-stock filament is hidden by default unless it's loaded, with a *Show* link under the list. Add, import and export sit below the list, the summary is just filaments and spools in stock, and the phone header takes two rows instead of three on every tab.
- **Dropped:** a cards-only version without the wall, tried earlier the same day.
- **Fixed:** UI scripts and styles were served without `Cache-Control`, so a browser could keep running an old UI after an update. This is why a laptop and a phone showed different pages (a hard reload fixed the laptop). They now revalidate on every load, and moved from `/static` to `/ui` so copies already cached are not used. The tabs no longer overflow the page on a phone.
- **API change:** `GET /api/filaments` no longer includes `test_run`; `/api/filaments/plan` is unchanged.
- **Result:** unit, API and Playwright tests pass locally, including the loaded spools at 1280 and 390 px. Not yet deployed.

### v3.6 — 2026-12-21 — Which AMS feeds which nozzle, and two uses for the second one (#53, checked locally)
- **Why:** the color wall called two spools in the main AMS "loaded and ready", although the 4-slot AMS feeds only the main nozzle and the AMS HT feeds the second. It also treated the second nozzle as support-only, while a second color is just as common.
- **Changed:** `studio/printer.py` reads each unit's nozzle from bits 8–11 of its hex `info` field (Bambu Studio's decoding: extruder 0 is right/second, 1 is left/main) and falls back to AMS HT = second, regular AMS = main. The Printer tab shows it per unit. The pairing panel shows *Second color* (same material, strongest contrast) and *Support interface* side by side, and says when a spool sits in an AMS that feeds the wrong nozzle. What already feeds the second nozzle now ranks first, ahead of dedicated support filament.
- **API change:** `loaded` is `{id: [{slot, nozzle}]}`, `pairings` is `{id: {color, support}}`, and `/plan` adds `color_options`, `second_color`, `ready_for`, `loaded_nozzle` and `ready`.
- **Result:** unit, API and Playwright tests pass locally; checked with demo data in dark, light and phone widths. The `info` decoding comes from Bambu Studio's source and has **not** been checked against this printer's own messages yet: after deploying, confirm the Printer tab says AMS 1 feeds the main nozzle and AMS HT 1 the second.

### v3.5 — 2026-12-20 — Filament finishes and Bambu codes (checked locally)
- **Why:** a wider BambuMan export brought in Metal, Wood and Matte spools, but every finish looked the same and the export's Bambu filament codes were dropped.
- **Changed:** the importer reads `filament_code` into `material_number`, and rows whose RFID tag is already known now fill in missing details (never the spool count, never over existing values). Swatches in the cards, color wall and printer slots get a finish texture derived from the subtype (`finishClass` in `studio/web/filament-wall.js`). New finish filter that follows the chosen material, `facets.subtypes` in the API, and Silk+, Silk Multi-Color, Gradient, Galaxy and Tough+ as suggestions.
- **Result:** unit and Playwright tests pass locally. Not yet deployed. After deploying, import the same BambuMan CSV once more to add the codes to entries that lack them.

### v3.4 — 2026-12-20 — Filament color wall & X2D nozzle pairings (#47, checked locally)
- **Why:** see every color at a glance, and know which owned filaments work together on the two nozzles, both in the app and while designing.
- **Changed:** new `studio/filament_pairing.py` ranks in-stock support-interface filaments for each part filament: dedicated support filament first, then PETG for PLA (or PLA for PETG), then plain finishes and the color that shows least on the part. Fiber-filled filaments and TPU are never offered for the second nozzle. `GET /api/filaments` now includes `pairings`, `color_order` and `test_run`; new `GET /api/filaments/plan?material=` gives agents a summary. The Filaments tab gets a *Color wall* view (`#/filaments?v=wall`), each card names its best second-nozzle filament, "Insignia" is a suggested brand, and Clear filament no longer shows as black (Bambu tags store it as `#000000` with alpha 0).
- **Uses the live printer (#46):** when a catalog filament is loaded in the AMS or on an external spool, options show its slot, loaded filaments rank ahead of unloaded ones, and `test_run.ready_now` is true when both are loaded.
- **Fixed:** card chips were misaligned because the page-level `.brand` and `.sub` styles leaked into them; they now use `tag-*` class names.
- **Result:** unit, API and Playwright tests pass locally; checked in dark, light and phone widths with demo data. Not yet deployed. The pairing rules are from Bambu's docs and common practice, **not** from our own print results.

### v3.3 — 2026-12-20 — Live Printer Status & AMS Inventory (checked locally)
- **Why:** monitor live Bambu Lab X2D print progress, layers, ETA, dual-nozzle/bed/chamber temperatures, and loaded AMS spools directly inside Studio (and via a compact top-bar live pill from any tab) without leaving Bambu Cloud mode.
- **Changed:** added `paho-mqtt>=2.1.0` to the `studio` dependency group; added `STUDIO_PRINTER_HOST`, `STUDIO_PRINTER_SERIAL`, `STUDIO_PRINTER_ACCESS_CODE`, `STUDIO_PRINTER_NAME`, and `STUDIO_PRINTER_PORT` to `studio/config.py`, `studio/unraid/studio.xml` (access code masked), and `studio/compose.yaml`; created `studio/printer.py` (local TLS port `8883` read-only MQTT subscriber with `pushall` refresh, incremental dict deep-merge with wholesale list/vt_tray replacement so unloaded spools never linger, dual-nozzle H2D/X2D packed temperature & `snow` active-tray decoding alongside single-nozzle fallbacks, AMS / AMS 2 Pro / AMS HT & external spool parsing, FilamentStore RFID/color cross-referencing, and thread-safe SSE fan-out); wired `GET /api/printer`, `GET /api/printer/events` (SSE), and `POST /api/printer/refresh` in `studio/app.py`; built `studio/web/printer.js` (`#/printer` dashboard with job progress, model cross-link, dual-nozzle temps, AMS humidity/drying/slots, one-click *+ Save to Filaments*, and global top-bar live status pill); added unit/API tests (`tests/test_printer.py`) and Playwright E2E coverage (`tests/test_studio_e2e.py`).
- **Result:** `ruff check .`, unit/API tests, Playwright E2E tests, and a live local MQTT run against the physical X2D (Cloud mode, dual-nozzle + AMS 2 Pro + AMS HT + external spool + Filaments catalog matching) all pass. Not yet deployed to Unraid.

### v3.2 — 2026-12-20 — Filament Inventory tab & CSV import (#42, checked locally)
- **Why:** keep a lightweight catalog of owned filament brands, materials, finishes, and color swatches directly inside Studio without running Spoolman or tracking remaining gram usage, while still supporting BambuMan's Android NFC "No backend" CSV exports.
- **Changed:** added `studio/filaments.py` (atomic JSON store at `<library>/filaments.json` with Unraid `0o666` / `nobody:users` permissions, falling back to `STUDIO_DATA/filaments.json`; hex/RGBA normalization, multi-color `extra_colors`, material/subtype splitting, BambuMan/Bambuddy/generic CSV importer with dry-run preview and RFID UID deduplication, and CSV export), wired `/api/filaments` CRUD + `/api/filaments/import` + `/api/filaments/export.csv` in `studio/app.py`, built the responsive `#/filaments` UI in `studio/web/filaments.js` (swatch cards with multi-color gradients and translucent sheen, quick `−`/`+` spool steppers, search/material/brand/stock filters, add/edit modal, drag-and-drop/pasted CSV preview modal), and added unit/API tests (`tests/test_filaments.py`) plus a Playwright E2E test (`tests/test_studio_e2e.py`).
- **Result:** `ruff check .`, all unit/API tests (`tests/test_filaments.py` + `tests/test_studio.py`), and all 6 Playwright E2E tests pass locally. Not yet deployed to Unraid.

### v3.1 — 2026-12-20 — Playwright browser E2E tests (#39, checked locally)
- **Why:** catch browser/Three.js regressions (scrubber state sync, CDN importmap loading, `three-mesh-bvh` collision highlighting, WebGL canvas rendering) automatically in CI without building slow real models.
- **Changed:** added `playwright` (`e2e` dependency group, enabled in `default-groups`, excluded from `studio/Dockerfile`) and `e2e` pytest marker in `pyproject.toml`, exposed a frozen read-only `window.__studioViewer` inspection/capture hook in `studio/web/viewer.js` and `studio/web/app.js`, wrote `tests/test_studio_e2e.py` against a fast 2-box synthetic `ASSEMBLY_SPEC` served by the real FastAPI app on an ephemeral port under headless Chromium + SwiftShader WebGL, and added a parallel `studio-e2e` CI job in `.github/workflows/ci.yml`.
- **Result:** all 5 browser E2E tests (clean load, scrubber sync + 3D pose, play/pause/replay completion, drag-to-fit + BVH clash red emissive highlighting + reset, non-blank WebGL render diff) pass locally in ~12 s.

### v3 — 2026-12-20 — assembly playback and drag-to-fit (#24, checked locally)
- **Why:** watch multi-part assemblies go together in the browser and slide parts along their insertion axes with live collision highlighting to feel where they bind.
- **Changed:** added `export_assembly_keyframes` in `tools/sim/kinematics.py` to serialize `ASSEMBLY_SPEC` insertion paths (`delta`, `rotation_deg`, `insertion_order`, `rides_with`, `expect_detent` / detent timing, cable endpoint visibility) into `assembly.json` in each specced model bundle. `tools/studio_export.py` (bumped to `EXPORT_VERSION = 4`) now meshes printed parts from `spec.parts` for specced assemblies (and preserves parent `Compound.location` when unwrapping child bodies) so every GLB part ID and world pose matches `ASSEMBLY_SPEC` 1-to-1 while preserving multi-color leaf shading (e.g., `gantry_tower` and `gantry_tray`). Added `three-mesh-bvh` to `studio/web/index.html`, playback/scrubbing with step labels and detent snap/click feedback plus axis-constrained drag-to-fit with live BVH collision highlighting (amber for detent contact, red for hard clash) in `studio/web/viewer.js` and `studio/web/app.js`.
- **Result:** unit tests including GLB-vs-CAD bounds parity pass (`tests/test_studio.py`), JS syntax-checked, and `bt_gantry_assembly` + `llm_deck_assembly` verified live in the browser locally. Not yet deployed to Unraid.

### v2 — 2026-12-20 — electronics and cable layers (checked locally)
- **Why:** to see the boards and cables inside the enclosures, not just the printed shell.
- **Changed:** for models with an `ASSEMBLY_SPEC`, the exporter adds each `HardwareRef` (vendor STEP, placed like the simulator does) as an `electronics` part, runs `simulate_assembly` (no video), and adds each routed cable as a tube coloured by its slack check (`cable` parts). `meta.json` gets `kind` / `info` per part and a `simulation` block with check counts, messages and cable lengths and slack. The viewer has *Printed / Electronics / Cables* layer toggles, grouped parts with port and slack info, hover tooltips with that info, and a Simulation panel. X-ray fades only the printed parts and is on by default when electronics are present; cables stay put when exploding. Simulator files are part of the cache key only for specced models.
- **Result:** LLM Deck shows 4 boards and 3 cables (slack +17 / +26 / +61 mm), 45 pass / 1 warn. Export of that model takes about 3 min (the simulation), cached afterwards. Only `llm_deck_assembly` and `bt_gantry_assembly` have specs today; the T300RS case has no `ASSEMBLY_SPEC`, so no electronics show for it.

### v1 deployed — 2026-12-20 — running on Unraid
- **Changed:** installed the Unraid template. The image comes from the `Studio image` workflow on `main`.
- **Result:** live over Tailscale and the LAN; 42/42 models built on the server.

### v1 — 2026-12-20 — designed, checked locally
- **Why:** browse the models and their checks from any device, see how parts fit, and have one home for photos and downloaded meshes. Built to grow into assembly playback, effort scoring and workhorse GPU jobs.
- **Changed:** new `studio/` app and `tools/studio_export.py`; `pyproject.toml` gets a `studio` dependency group, which is on by default so CI runs its tests.
- **Result:** works locally; not deployed yet.

## Decisions
- App lives in this repo, not a generic standalone app: it's only for the owner's hobby, so no plugin or manifest layer.
- The Studio library (`/mnt/user/studio` on Unraid, mounted at `/library`) is the home for project notes, photos, measurements, mockups, renders, and private files going forward, one folder per project under `projects/`. Code and the public handoff docs stay in git; the upload API writes plain files into the library, never into a hidden store.
- Models build from a managed git clone in `/data/repo` that the app pulls, so model commits don't need a new image.
- Exporter tessellates like `inspect_part` (0.05 mm / 0.1 rad) and reuses `analyze_mesh` / `evaluate_metrics`, so the numbers in the app match what agents see. Assemblies skip overhang and bed-contact warnings, which only make sense for single printed parts.
- three.js from jsdelivr with no front-end build step, like workhorse's status page.
- Container runs as root (Unraid's Tailscale integration expects that, as with gifslop) and chowns what it writes to the share to 99:100.

## Lessons
- Serve UI files with `Cache-Control: no-cache`. Without it, browsers cache them by guesswork, and one device can run an old UI after a deploy.
- Files the app writes to an Unraid share need mode 666 (folders 777), not just `nobody:users` ownership. SMB users are mapped to their own Unraid user, so owner-only write bits block renames and deletes from Windows.
- Headless Chrome won't go narrower than about 500 px, so a 390 px screenshot looks cut off on the right even when the layout is fine. Test phone layouts at 520 px.
