# Project Handoff Docs

One file per project: `docs/projects/<project>.md`. A new session with no chat history should be able to read it and continue the work. Keep it true at all times, not just at milestones.

| Where | What goes there |
| --- | --- |
| `docs/projects/<project>.md` (here) | Current state, next steps, file map, open questions, history, decisions, lessons |
| `docs/<project>.md` | How it works: hardware, wiring, protocol, assembly steps |
| `MODELS.md` | One-line status and current dimensions |
| GitHub issues (labelled by project) | To-dos, ideas, bugs, prints waiting to be done. *Next steps* links them |
| PRs and commits | What changed and why |
| `S:\projects\<project>\` (`studio` share) | Photos, measurements, private notes and anything else that can't go in a public repo |
| `S:\prints\<project>\` (`studio` share) | Print-ready `.step`/`.3mf` bundles + `PRINT_NOTES.txt` (also reachable at `/library/prints/<project>/` in Studio) |
| Code comments | Why this specific number or shape |

**When to write**
- Read the doc before changing a project.
- Update *Start here* before ending any session that changed the project, including unfinished work. Anything only said in chat is lost.
- Add a history entry when a version is designed, a print comes back, or an approach is dropped.
- Leave no follow-up only in the doc or chat: open a labelled issue for it and link it from *Next steps*.
- Start a file the next time you touch a project that lacks one. Backfill only what Git, issues, or the user can confirm.

**How to write**
- Say how you know: **printed**, **simulated**, or **assumed**. Never assume a designed version was printed; ask.
- Give exact paths, commands, and expected results.
- Newest version first. Keep each entry to a few bullets.
- When a lesson applies to more than one project, also move it into `AGENTS.md` or the matching skill.
- This repo is public. Keep private names, images, and credentials out of files, commits, issues, and PRs. If a project has personalizations, add a note near the top pointing to the project's folder on the `studio` share (`S:\projects\<project>\` on Windows, `smb://<unraid>/studio` on the MacBook; older projects may still use `D:\t3\shared\`), without naming what is there.

## Template

```markdown
# <Project> — Project Handoff

<What it is, in one or two sentences.> Reference: [docs/<project>.md](../<project>.md)

## Start here
**As of <date>:** <current version; last thing printed and how it went>

**Next steps, in order**
1. <Concrete action>

**What works today**
- <Thing>: <printed / simulated / assumed>

**In progress** (omit if nothing is)
- <Half-finished change, where it lives, what is left>

## Files and commands
| What | Where |
| --- | --- |

<Commands to rebuild and check it, with the expected result>

## Open questions
- <What the next print or measurement needs to answer>

## History
### vN — <date> — <designed | simulated | printed>
- **Why:** <what prompted it>
- **Changed:** <what and why>
- **Result:** <outcome>

## Decisions
- <Choice> over <alternative>: <reason>

## Lessons
- <Reusable takeaway>
```
