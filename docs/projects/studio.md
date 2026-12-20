# Studio — Project Handoff

A web app on the Unraid server, reached over Tailscale. It builds every model in this repo and shows it in a browser 3D viewer with its print checks and downloads, grouped by the projects in `MODELS.md`. It also has a library tab for the `studio` share. Reference: [studio/README.md](../../studio/README.md)

## Start here
**As of 2026-12-20:** milestone 1 is built and works locally (`uv run python -m studio`). All 42 models export with 0 failures in about a minute. Headless screenshots checked the projects page, model pages (single parts and assemblies), the library and a 3MF opened from the library, at desktop and phone widths. The Docker image builds locally. **Not yet deployed to Unraid**, and the GHCR image only publishes after this merges to `main`.

**Next steps, in order**
1. Merge, let `.github/workflows/studio-image.yml` publish `ghcr.io/dan-kirberger/studio:latest`, then install the Unraid template (steps in `studio/README.md`). The `studio` share already exists (`S:\` on the Windows PC).
2. Check on Unraid: the first build finishes, Tailscale Serve gives `https://studio.<tailnet>.ts.net`, uploads land in `/mnt/user/studio` owned by `nobody:users`.
3. **Electronics and cables in the viewer** (asked for 2026-12-20): `build()` of an assembly returns only the printed parts. The vendor boards and cable routes live in `ASSEMBLY_SPEC` (hardware placed from verified vendor STEP files, `cables` as 3D polylines with bend radius). Plan: when a model has an `ASSEMBLY_SPEC`, the exporter adds each hardware solid as an extra part, plus each cable as a tube mesh along its route, tagged `kind: electronics` / `kind: cable` in `meta.json`. The viewer gets *Printed / Electronics / Cables* layer toggles, and the cables show bend-radius or slack warnings from the simulator in colour. Start with `llm_deck_assembly` and `t300rs_case_assembly`.
4. Milestone 2, assembly playback: have `simulate_assembly` write each `ASSEMBLY_SPEC` insertion path as keyframe JSON, then play/scrub it in the viewer. Add a drag-to-fit mode locked to the insertion axis, with live collision highlighting (three-mesh-bvh).
5. Milestone 3, effort scorecard: get real print time and grams from a headless slicer in the container (OrcaSlicer CLI is the easiest on Linux; Bambu Studio CLI on the desktop as an alternative). Add fit risk (unproven clearances, snap fits, fit tests) and design effort from git history.
6. Milestone 4, workhorse GPU tasks (separate repo `D:\t3\workhorse`): image-to-3D (Hunyuan3D / TRELLIS) for reference meshes from photos, Blender turntables, and vision-model review of render sheets. Each one is a new module in workhorse's `tasks/`, called with its `X-Token` / `X-Wait` / 503 contract over the LAN.

**What works today**
- Exporter, API, UI, library uploads (to a scratch folder): **checked locally**, plus `tests/test_studio.py`
- Docker image: **built locally**, not run on Unraid
- Tailscale Serve, chown to `nobody:users`, git polling: **assumed** (same pattern as gifslop, not yet run here)

## Files and commands
| What | Where |
| --- | --- |
| Exporter | `tools/studio_export.py` |
| App (FastAPI) | `studio/app.py`, `studio/builder.py`, `studio/library.py`, `studio/config.py` |
| UI | `studio/web/` (`app.js` views + router, `viewer.js` three.js viewer) |
| Image / deploy | `studio/Dockerfile`, `studio/compose.yaml`, `studio/unraid/studio.xml`, `.github/workflows/studio-image.yml` |
| Tests | `tests/test_studio.py` |

```bash
uv run python tools/studio_export.py         # expect "Done: N built, M cached, 0 failed"
uv run python -m studio                      # http://localhost:8790
uv run pytest tests/test_studio.py -q
docker build -f studio/Dockerfile -t studio:dev .
```

## Open questions
- Is OrcaSlicer's CLI close enough to Bambu Studio for X2D time and grams estimates, or should slicing run on the Windows box?
- Bambu Studio's "open in Bambu Studio" link handler: is there a URL scheme we can call from the browser on the desktop? (Unverified, so it's not in the UI.)
- Should the studio show each project's `S:\projects\<project>\` folder (photos, print results) on its project card?

## History
### v1 — 2026-12-20 — designed, checked locally
- **Why:** browse the models and their checks from any device, see how parts fit, and have one home for photos and downloaded meshes. Built to grow into assembly playback, effort scoring and workhorse GPU jobs.
- **Changed:** new `studio/` app and `tools/studio_export.py`; `pyproject.toml` gets a `studio` dependency group, which is on by default so CI runs its tests.
- **Result:** works locally; not deployed yet.

## Decisions
- App lives in this repo, not a generic standalone app: it's only for the owner's hobby, so no plugin or manifest layer.
- The `studio` share (`S:\` here, `/mnt/user/studio` on Unraid) is the home for project notes, photos, measurements and private files going forward, one folder per project under `projects/`. Code and the public handoff docs stay in git; the upload API writes plain files into the share, never into a hidden store.
- Models build from a managed git clone in `/data/repo` that the app pulls, so model commits don't need a new image.
- Exporter tessellates like `inspect_part` (0.05 mm / 0.1 rad) and reuses `analyze_mesh` / `evaluate_metrics`, so the numbers in the app match what agents see. Assemblies skip overhang and bed-contact warnings, which only make sense for single printed parts.
- three.js from jsdelivr with no front-end build step, like workhorse's status page.
- Container runs as root (Unraid's Tailscale integration expects that, as with gifslop) and chowns what it writes to the share to 99:100.

## Lessons
- Headless Chrome won't go narrower than about 500 px, so a 390 px screenshot looks cut off on the right even when the layout is fine. Test phone layouts at 520 px.
