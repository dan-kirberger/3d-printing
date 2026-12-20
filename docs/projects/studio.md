# Studio — Project Handoff

A web app on the Unraid server, reached over Tailscale. It builds every model in this repo and shows it in a browser 3D viewer with its print checks and downloads, grouped by the projects in `MODELS.md`. It also has a library tab for the `studio` share. Reference: [studio/README.md](../../studio/README.md)

## Start here
**As of 2026-12-20:** milestone 1 is **deployed on Unraid** from the Unraid template, with image `ghcr.io/dan-kirberger/studio`, which is publicly pullable. It's reachable at `https://studio.<tailnet>.ts.net` through Tailscale Serve, which passes the caller's tailnet identity, and on the LAN at port `8790`. The first build on Unraid built all 42 models with 0 failures in about 70 s. The library is mounted from `/mnt/user/studio`, which is the same share as `S:\` on the Windows PC.

**Next steps, in order**
1. Finish the setup checks: disable key expiry for the `studio` machine in the Tailscale admin. Upload a file in the Library tab and confirm it can be renamed or deleted from `S:\` (that tests the chown to `nobody:users`). Confirm a new commit to `main` shows up within about 5 minutes (that tests git polling).
2. Reinstall the template from the repo if it changes: `wget -O /boot/config/plugins/dockerMan/templates-user/my-studio.xml https://raw.githubusercontent.com/dan-kirberger/3d-printing/main/studio/unraid/studio.xml` in the Unraid terminal.
3. **Electronics and cables in the viewer** (asked for 2026-12-20): `build()` of an assembly returns only the printed parts. The vendor boards and cable routes live in `ASSEMBLY_SPEC` (hardware placed from verified vendor STEP files, `cables` as 3D polylines with bend radius). Plan: when a model has an `ASSEMBLY_SPEC`, the exporter adds each hardware solid as an extra part, plus each cable as a tube mesh along its route, tagged `kind: electronics` / `kind: cable` in `meta.json`. The viewer gets *Printed / Electronics / Cables* layer toggles, and the cables show bend-radius or slack warnings from the simulator in colour. Start with `llm_deck_assembly` and `t300rs_case_assembly`.
4. Milestone 2, assembly playback: have `simulate_assembly` write each `ASSEMBLY_SPEC` insertion path as keyframe JSON, then play/scrub it in the viewer. Add a drag-to-fit mode locked to the insertion axis, with live collision highlighting (three-mesh-bvh).
5. Milestone 3, effort scorecard: get real print time and grams from a headless slicer in the container (OrcaSlicer CLI is the easiest on Linux; Bambu Studio CLI on the desktop as an alternative). Add fit risk (unproven clearances, snap fits, fit tests) and design effort from git history.
6. Milestone 4, workhorse GPU tasks (separate repo `D:\t3\workhorse`): image-to-3D (Hunyuan3D / TRELLIS) for reference meshes from photos, Blender turntables, and vision-model review of render sheets. Each one is a new module in workhorse's `tasks/`, called with its `X-Token` / `X-Wait` / 503 contract over the LAN.

**What works today**
- Exporter, API, UI, library uploads (to a scratch folder): **checked locally**, plus `tests/test_studio.py`
- Docker image on Unraid, Tailscale Serve with identity, LAN port, first build from the managed clone: **verified on Unraid** 2026-12-20
- Uploads over Tailscale and from a phone: **verified on Unraid**. Files were owned by `nobody` but mode 644, so the SMB user couldn't delete them. Fixed to 666/777 (checked in the image, not yet on Unraid).
- Git polling for new commits: **assumed**, not yet checked on Unraid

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
### v1 deployed — 2026-12-20 — running on Unraid
- **Changed:** installed the Unraid template. The image comes from the `Studio image` workflow on `main`.
- **Result:** live over Tailscale and the LAN; 42/42 models built on the server.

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
- Files the app writes to an Unraid share need mode 666 (folders 777), not just `nobody:users` ownership. SMB users are mapped to their own Unraid user, so owner-only write bits block renames and deletes from Windows.
- Headless Chrome won't go narrower than about 500 px, so a 390 px screenshot looks cut off on the right even when the layout is fine. Test phone layouts at 520 px.
