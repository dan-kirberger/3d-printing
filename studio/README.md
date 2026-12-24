# studio

A web app for this repo. It builds every `models/*.py` and lets you browse them in a 3D viewer from any device on the tailnet:

- **Projects**: the projects in `MODELS.md`, grouped by status, with each model's thumbnail and its *Next step* line.
- **Models**: every script, searchable, with PASS/WARN/FAIL from the same checks as `tools/validate_models.py`.
- **Draft Previews**: upload unmerged local models or assemblies directly from a workstation via `tools/studio_preview.py` (or `POST /api/previews/<slug>`). Active drafts appear in a **Draft Previews** section on Projects and Models (plus a `DRAFT` badge on matching project cards) with branch/PR/timestamp metadata and one-click delete, and open at `#/preview/<slug>` in the full 3D viewer (including Electronics/Cables layers, Simulation panel, assembly playback scrubber, and BVH drag-to-fit) with automatic TTL expiry.
- **Model page**: orbit the model on an X2D 256 mm plate grid. You can toggle parts, solo one, explode assemblies, cut the model at a height, and switch on X-ray. It shows size, grams, X2D fit, bed contact and overhangs, and has STEP / 3MF / STL / GLB downloads.
- **Electronics and cables**: assemblies with an `ASSEMBLY_SPEC` (the LLM Deck today) also show their boards from the vendors' STEP files, plus each cable along the route the simulator found, coloured by its slack check. There are *Printed / Electronics / Cables* layer toggles; X-ray fades just the printed shell. A Simulation panel lists the `simulate_assembly` results, including each cable's length and slack.
- **Queue**: a to-do list of prints, as a reminder; it never talks to the printer. Each job has a name and, optionally, a project or model, a print file, a note, and filaments from the catalog marked main or second nozzle. Drag to reorder (or use the arrow keys on the handle); removing a job can be undone. *Add to queue* on a project card or model page fills the form in. Print files come from `prints/` on the share, and a 3MF saved from Bambu Studio is marked *Settings included*, because it opens with its print settings (the 3MFs our CAD scripts export hold only geometry). Stored as `print-queue.json` on the `studio` share (or `STUDIO_DATA`).
- **Filaments**: lightweight brand/material/subtype/color swatch catalog stored as `filaments.json` on the `studio` share (or `STUDIO_DATA`), with quick spool `−`/`+` steppers, filters, CSV export, and a preview-first CSV importer for BambuMan ("No backend" NFC export), Bambuddy, or spreadsheets (with automatic RFID tag deduplication; re-importing a known tag only fills in missing details such as the Bambu filament code). Swatches hint at the finish (matte, wood, metal, silk, sparkle, marble, CF/GF), and a finish filter narrows the list. The default *Colors* view is a compact color wall grouped by material and finish; picking a swatch shows what to load in the X2D's second nozzle, either as a second color (same material) or as support interface (dedicated support filament first, then PETG for PLA or PLA for PETG). *Details* shows full cards for editing and spool counts. With a live printer, both views mark loaded spools with their AMS slot, a *Loaded* toggle shows only those, and spool changes appear without a reload. A loaded spool that isn't in the catalog still shows up. Out-of-stock filament is hidden by default; finish, brand and stock filters sit behind a *Filters* button.
- **Printer**: live read-only Bambu Lab telemetry over local MQTT (TLS port `8883`, streamed to the browser via Server-Sent Events). Works even while the printer stays in **Bambu Cloud mode** with Bambu Handy enabled (no LAN-Only Mode required). Shows print progress, layer count, ETA, dual-nozzle/bed/chamber temperatures, fans, HMS alerts, and live AMS / AMS HT / external spool inventory cross-referenced with Studio's Filaments catalog (with one-click *+ Save to Filaments*). A live status pill also appears in the top bar from any tab.
- **Library**: the `studio` Unraid share. Upload by dragging files onto the page, make folders, and view STL / 3MF / OBJ / GLB / PLY files in the same viewer (with their measured size).
- **MCP server (`/mcp`)**: Streamable HTTP JSON-RPC 2.0 endpoint for agent sessions (T3 Code, Antigravity, Claude Code) across Windows, macOS, and worktrees to query the model catalog, filament inventory, live printer/AMS status, library share files (without needing local SMB mounts), and draft 3D previews.

It runs on the Unraid server. The container keeps a clone of this repo in `/data/repo` and checks GitHub every 5 minutes. When there's a new commit it pulls and rebuilds only the models whose inputs changed. A model's inputs are its file, the model files it imports, `models/lib/` and the export tools. A full rebuild of all 42 models takes about a minute.

```
GitHub ──pull──► studio container (Unraid) ──► browser, over Tailscale (https://studio.<tailnet>.ts.net) or the LAN (:8790)
                   /data     clone, bundles, logs
                   /library  the studio share (also mapped as a drive over SMB)
```

## Run it on Unraid

1. **Share**: create a share called `studio` (*Shares → Add Share*). Under *SMB Security Settings* set it to Private, with Read/Write for your SMB user.
2. **Template**: copy [unraid/studio.xml](unraid/studio.xml) to `/boot/config/plugins/dockerMan/templates-user/my-studio.xml`, then go to *Docker → Add Container → Template: studio → Apply*. The defaults map `/mnt/user/studio` → `/library` and `/mnt/user/appdata/studio` → `/data`.
3. **First start only**: the container log says *To authenticate, visit …*. Open that link to add the `studio` device to your tailnet, then in the Tailscale admin turn on *Disable key expiry* for it.
4. Open **https://studio.&lt;tailnet&gt;.ts.net** (the container's WebUI menu entry), or `http://<unraid>:8790` on the LAN. The first build starts on its own; the chip at the top right shows progress, and clicking it opens the log.

The template turns on Unraid 7's **Use Tailscale** with **Serve**, the same way gifslop does it. This needs MagicDNS and HTTPS certificates enabled for the tailnet. Uploads record who added them from the `Tailscale-User-*` headers (LAN callers are recorded by IP) in `/data/uploads.jsonl`.

The container runs as root, like gifslop. Files it writes to the share are handed to `nobody:users` (99:100), so they're editable over SMB like anything you drop in yourself.

**Updating**: model changes need nothing; the app pulls them. App changes (`studio/`, `tools/`, `uv.lock`) publish a new `ghcr.io/dan-kirberger/studio:latest` from `.github/workflows/studio-image.yml`, and Unraid's Docker tab shows *apply update*. If `uv.lock` changes but the image hasn't updated yet, builds may fail until it has.

## Configuration

| Variable | Default | |
| --- | --- | --- |
| `STUDIO_GIT_URL` | this repo (in the image) | clone to keep in `/data/repo`; unset = build `STUDIO_REPO` as it is |
| `STUDIO_GIT_BRANCH` | `main` | branch to build (handy for trying a branch before it merges) |
| `STUDIO_POLL_MINUTES` | `5` (template) | how often to check for commits; `0` = only the Rebuild button |
| `STUDIO_LIBRARY` | `/library` | the share; unset hides the Library tab |
| `STUDIO_DATA` | `/data` | app state (everything in it except the Tailscale state can be deleted and rebuilt) |
| `STUDIO_BUILD_ON_START` | `1` | build at startup (with a git URL: always; without: only if nothing is built yet) |
| `STUDIO_UID` / `STUDIO_GID` | `99` / `100` | owner given to files the app writes to the share |
| `STUDIO_PRINTER_HOST` | *(unset)* | LAN IP of the Bambu Lab printer (must be reachable from the container on TCP port `8883`) |
| `STUDIO_PRINTER_SERIAL` | *(unset)* | printer serial number (used for `device/<serial>/report` MQTT subscription) |
| `STUDIO_PRINTER_ACCESS_CODE` | *(unset)* | 8-character local Access Code from the printer screen (read-only MQTT password; keeps Bambu Cloud enabled) |
| `STUDIO_PRINTER_NAME` | `Bambu Lab X2D` | display name shown in the Printer tab |
| `STUDIO_PRINTER_PORT` | `8883` | local MQTT over TLS port |

## Run it locally

```bash
uv run python -m studio                         # http://localhost:8790, builds this checkout into .cache/studio/
STUDIO_LIBRARY=S:/ uv run python -m studio      # with the mapped studio share as the library
uv run python tools/studio_export.py            # just the build (all models; cached ones are skipped)
uv run python tools/studio_export.py llm_deck_body --force
STUDIO_URL=http://localhost:8790 uv run python tools/studio_preview.py models/desk_cable_clip.py --notes "WIP fit check"
docker compose -f studio/compose.yaml up -d --build   # the real image
```

## MCP Server (`/mcp`)

Studio exposes a lightweight, stateless **Streamable HTTP MCP** (JSON-RPC 2.0) endpoint at `<studio-url>/mcp` (for example `http://localhost:8790/mcp` locally or `https://<studio-url>/mcp` over Tailscale). It runs directly in-process with zero extra container dependencies.

### Exposed tools

| Tool | Purpose |
| --- | --- |
| `list_models` | Browse built CAD models and `MODELS.md` projects (filter by `project`, `status`, `search`). |
| `get_model_meta` | Inspect a model's dimensions, X2D fit, warnings/errors, parts, simulation results, assembly phases, and download URLs. |
| `list_filaments` | Query owned filaments (filter by `material`, `brand`, `subtype`, `in_stock_only`, `loaded_only`) with optional X2D dual-nozzle `include_plan` pairings. |
| `get_printer_status` | Read live Bambu Lab X2D job progress, ETA, temps, fans, HMS alerts, and loaded AMS/external spools matched to the filament catalog. |
| `list_library` | Browse `/library/projects/<project>/` and other share folders without needing SMB mounted locally. |
| `read_library_file` | Read text notes/CSV/JSON files (with safe `max_bytes` cap) or inspect image/binary metadata (optional `include_image_data=true` for images <= 2 MB). |
| `list_previews` | List active draft 3D previews under `STUDIO_DATA/previews/` (returns an empty list if none exist). |
| `delete_preview` | Remove a draft 3D preview by safe `slug`. |

### Connecting agent clients

Replace `<studio-url>` with your Studio base URL (e.g. `http://localhost:8790` locally or your Tailscale Studio URL).

- **Claude Code:**
  ```bash
  claude mcp add --transport http studio <studio-url>/mcp
  ```
- **T3 Code:** Add a Streamable HTTP MCP server named `studio` pointing to `<studio-url>/mcp` (via T3 Code's MCP server settings / `t3_mcp_server_update`).
- **Antigravity:** Add a remote HTTP MCP server entry to your Antigravity MCP config (`mcp_config.json`):
  ```json
  {
    "mcpServers": {
      "studio": {
        "serverUrl": "<studio-url>/mcp"
      }
    }
  }
  ```

## How it fits together

| File | What it does |
| --- | --- |
| `tools/studio_export.py` | builds models into `<out>/models/<stem>/<key>/` (GLB with one node per body, thumbnail, STEP/3MF/STL, `meta.json`) and writes `catalog.json` (models plus `MODELS.md` projects) and `status.json` (progress) |
| `tools/studio_preview.py` | exports one local model script in a temp dir, zips the bundle, uploads it to `POST /api/previews/<slug>` (`--url` or `STUDIO_URL`), and prints the `#/preview/<slug>` link |
| `studio/previews.py` | thread-safe atomic draft preview store (`STUDIO_DATA/previews/<slug>/`) with slug/zip-slip/size validation, TTL pruning, CRUD API (`/api/previews`), and `/preview-bundle/<slug>/...` serving |
| `studio/builder.py` | pulls the managed clone and runs the exporter in a subprocess, one build at a time |
| `studio/app.py` | FastAPI: `/api/catalog`, `/api/status`, `/api/log`, `POST /api/rebuild`, `/bundle/...`, `/api/previews` + `/preview-bundle/...`, `/api/filaments` (CRUD + CSV import/export), `/api/filaments/plan` (what's in stock, nozzle pairings and a suggested test-print combo; `?material=PLA` narrows it), `/api/queue` (list, add, edit, remove) + `PUT /api/queue/order`, `/api/printer` + `/api/printer/events` (SSE) + `POST /api/printer/refresh`, library list/upload/mkdir and `/library/...` downloads, plus `/mcp` mount |
| `studio/mcp.py` | stateless Streamable HTTP JSON-RPC 2.0 MCP server (`/mcp`) exposing catalog, filament, printer, library, and draft preview tools |
| `studio/printer.py` | local read-only Bambu MQTT TLS client (`paho-mqtt`), dual-nozzle (X2D/H2D) & single-nozzle telemetry parser, AMS inventory + filament catalog cross-referencing, and SSE fan-out |
| `studio/filaments.py` | thread-safe JSON filament catalog (`filaments.json`), BambuMan/Bambuddy CSV importer with RFID deduplication, and CSV exporter |
| `studio/filament_pairing.py` | X2D dual-nozzle rules: ranks in-stock second colors and support-interface filaments for each part filament and builds the `/plan` payload |
| `studio/print_queue.py` | the print queue: ordered jobs in `print-queue.json`, the list of files in `prints/`, and the `/api/queue` routes |
| `studio/library.py` | library path safety (nothing escapes the share), listings, upload names |
| `studio/web/` | the UI: plain ES modules and three.js from a CDN, no build step |

The GLB uses the CAD's own coordinates: Z-up, millimetres, with the parts already in place. `meta.json` maps each part to its mesh nodes (`p<part>_m<body>`) and colours, and the viewer groups them from that.
