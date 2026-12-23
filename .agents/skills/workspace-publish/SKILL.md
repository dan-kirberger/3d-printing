---
name: workspace-publish
description: >-
  Use this skill when staging a print-ready bundle, archiving mockups/renders/exports
  to Google Drive, updating MODELS.md, or committing and pushing changes in this
  3D-printing workspace when multiple parallel sessions may be active.
---

# Print Staging, Google Drive Archiving & Safe Git Publish

Follow this checklist whenever finishing a design milestone, handing off files to print, archiving visuals to Google Drive, or committing/pushing to GitHub.

---

## 1. Stage a Print-Ready Bundle (`S:\prints\<project>\`)
Whenever handing off a part or multi-part batch ready for the Bambu Lab X2D:
1. Create/use the project subfolder on the `studio` share: **`S:\prints\<project>\`** on Windows (`smb://<unraid>/studio/prints/<project>/` on macOS, also browsable at `/library/prints/<project>/` in Studio). Only fall back to local `exports/to_print/<batch_name>/` when the `studio` share is not mounted.
2. Copy (pure copies — duplicates are intentional so parallel sessions never collide) ONLY the exact `.step` (and optionally `.3mf`) files needed for this print, prefixed with quantities:
   - e.g. `1x_remote_controller_adapter.step`, `1x_controller_stand_connector.step`, `2x_kitchen_drawer_p4_flex_bin.step`
3. Write a concise `PRINT_NOTES.txt` inside the folder covering:
   - Required vs. optional parts and estimated filament weight
   - Recommended settings (material, layer height, wall loops, infill, supports ON/OFF)
   - Brief assembly / hardware notes (e.g., rubber bumper pad size, clip/key orientation)
4. Verify the folder contents and include clickable `file://` links to the folder, `.step` files, and `PRINT_NOTES.txt` in your handoff message.
5. For unmerged work, also upload a live 3D draft preview to Studio with `uv run python tools/studio_preview.py models/<name>.py --url <studio-url>` (live URL in `S:\projects\studio\NOTES.md`).

---

## 2. Archive Mockups, Renders & Milestone Exports to Google Drive
Keep GitHub lightweight (parametric Python scripts & docs only) while archiving visual history and optional binaries in Google Drive:
- **Canonical Root Folder**: **`My Drive / 3D Printing`** — Folder ID `1aJKtAWvQf212QndIWwLCGoR3UPNwtd_T`.
  - **NEVER** store project folders inside `Gemini Notebooks` (deleting a Gemini Notebook risks losing files).
- **Project Subfolder**:
  1. Check existing subfolders first (`gdrive readonly ls 1aJKtAWvQf212QndIWwLCGoR3UPNwtd_T --max 50`).
  2. Reuse the project's existing subfolder, or create one (`gdrive mutate mkdir "<Project Name>" --parent 1aJKtAWvQf212QndIWwLCGoR3UPNwtd_T`).
  3. Copy files to clean, human-readable filenames in `<Artifact Directory>/scratch/drive_upload/` before uploading (avoid raw timestamped image filenames like `*_1796096522187.jpg`).
  4. Upload concept mockups, 6-view renders (`*_views.png`), assembly guides, and milestone `.step` files using `gdrive mutate upload "<staged_file>" --parent <PROJECT_FOLDER_ID>`.
  5. Verify with `gdrive readonly tree <PROJECT_FOLDER_ID>` and record the folder URL (`https://drive.google.com/drive/folders/<ID>`) in `MODELS.md`.

---

## 3. Update the Project Handoff Doc & `MODELS.md`
Update `docs/projects/<project>.md` so a new session could continue from it alone: refresh *Start here* and *Open questions*, and add what changed, why, and the result (**printed**, **simulated**, or **assumed**). Template: `docs/projects/README.md`.

Keep `MODELS.md` accurate as the living project index:
- Move completed & verified prints to `## Completed` (`[x]`) and active designs to `## In Progress` (`[/]`).
- Include clickable relative links to `models/<name>.py`, companion fit tests, `docs/<project>.md` (if any), and the Google Drive archive folder URL.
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
