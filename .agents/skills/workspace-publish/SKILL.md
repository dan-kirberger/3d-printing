---
name: workspace-publish
description: >-
  Use this skill when staging a print-ready bundle, archiving mockups/renders/exports
  in the Studio library, updating MODELS.md, or committing and pushing changes in this
  3D-printing workspace when multiple parallel sessions may be active.
---

# Print Staging, Studio Library Archiving & Safe Git Publish

Follow this checklist whenever finishing a design milestone, handing off files to print, archiving visuals/exports to the Studio library, or committing/pushing to GitHub.

---

## 1. Stage a Print-Ready Bundle (`<library>/prints/<project>/`)
Whenever handing off a part or multi-part batch ready for the Bambu Lab X2D:
1. Create/use the project subfolder in the Studio library: **`<library>/prints/<project>/`** (also browsable at `/library/prints/<project>/` in Studio; resolve `<library>` from `STUDIO_LIBRARY` or your personal agent config). Only fall back to local `exports/to_print/<batch_name>/` when no Studio library directory is mounted/configured.
2. Copy (pure copies — duplicates are intentional so parallel sessions never collide) ONLY the exact `.step` (and optionally `.3mf`) files needed for this print, prefixed with quantities:
   - e.g. `1x_remote_controller_adapter.step`, `1x_controller_stand_connector.step`, `2x_kitchen_drawer_p4_flex_bin.step`
3. Write a concise `PRINT_NOTES.txt` inside the folder covering:
   - Required vs. optional parts and estimated filament weight
   - Recommended settings (material, layer height, wall loops, infill, supports ON/OFF)
   - Brief assembly / hardware notes (e.g., rubber bumper pad size, clip/key orientation)
4. If staging any `.3mf` files (packaged from `<library>/templates/` or saved from Bambu Studio), run the pre-flight check (`uv run python tools/check_3mf.py <file>.3mf`, with `--slice` for supported/multi-material/negative-part prints) per the `preflight-3mf-check` skill and include its short summary scorecard in your handoff message.
5. Verify the folder contents and include clickable links to the folder, `.step` / `.3mf` files, and `PRINT_NOTES.txt` in your handoff message.
6. For unmerged work, also upload a live 3D draft preview to Studio with `uv run python tools/studio_preview.py models/<name>.py --url <studio-url>` (or with `STUDIO_URL` set; `<studio-url>` comes from personal agent config or `<library>/projects/studio/NOTES.md`).

---

## 2. Archive Mockups, Renders & Milestone Exports in the Studio Library
Keep GitHub lightweight (parametric Python scripts & docs only) while archiving visual history, measurements, and optional binaries in the external Studio library:
- **Canonical Project Folder**: **`<library>/projects/<project>/`** (named to match `docs/projects/<project>.md`, browsable at `/library/projects/<project>/` in Studio).
- **Archiving checklist**:
  1. Reuse or create `<library>/projects/<project>/`.
  2. Use clean, human-readable filenames (avoid raw timestamped image filenames like `*_1796096522187.jpg`).
  3. Copy concept mockups, 6-view renders (`*_views.png`), assembly guides, measurement sheets, photos, and any milestone `.step` files into `<library>/projects/<project>/`.
  4. Never copy private photos, personal notes, server addresses, or credentials into the git repository, issues, or PRs.

---

## 3. Update the Project Handoff Doc & `MODELS.md`
Update `docs/projects/<project>.md` so a new session could continue from it alone: refresh *Start here* and *Open questions*, and add what changed, why, and the result (**printed**, **simulated**, or **assumed**). Template: `docs/projects/README.md`.

Keep `MODELS.md` accurate as the living project index:
- Move completed & verified prints to `## Completed` (`[x]`) and active designs to `## In Progress` (`[/]`).
- Include clickable relative links to `models/<name>.py`, companion fit tests, and `docs/<project>.md` / `docs/projects/<project>.md` (if any).
- Summarize key verified dimensions, weight estimate, joinery standard (`DOVETAIL_STD`, thin-wall clips, Wall Control), and next steps.

---

## 4. Multi-Session-Safe Git Commit & Push (macOS Notes)
Because multiple Antigravity sessions often edit different projects in this workspace concurrently:
1. **Always inspect before staging**: Run `git status -s` (runs sandboxed) and identify ONLY the files belonging to the current session/request.
2. **Never run `git add -A` or `git add .`** — explicitly list only your session's files so unrelated work-in-progress files from parallel sessions aren't swept into your commit.
3. **macOS Sandbox Handling**:
   - Read-only `git status` / `git diff` / `git log` succeed inside the sandbox.
   - `git add`, `git commit` (`.git/index.lock`), and `git push` (network) require `BypassSandbox: true`. Split them into separate prefix-matchable commands (`git add ...`, `git commit -m "..."`, `git push origin main`).
4. **Verify**: Run `git log -n 2 --oneline && git status -s` to confirm the commit landed cleanly and untouched parallel-session files remain intact.
