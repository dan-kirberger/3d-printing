# LLM Deck — Project Handoff

USB-C desk console for an LLM coding app: OLED session counter, two alarm domes ("Needs You" and "Done"), and a push/twist knob. Reference: [docs/llm_deck.md](../llm_deck.md) (hardware, wiring, USB protocol, assembly steps).

> **Note from the author:** this is the generic version. Personalizations (the specific app it connects to, logo, images) live outside this public repo in the private project folder (see `<library>/projects/llm_deck/` or your personal agent config). Read them there, and keep those names and images out of this repo, including commits, issues, and PRs.

## Start here
**As of 2026-12-17 (evening):** the deck is assembled with the strip in place and printed domes in an opaque filament (the user is printing new domes). Firmware v0.2.1 (protocol v2) is flashed and was driven by `mock_host.py` on macOS. Knob press and twist are coded but **not yet confirmed on hardware** (no one pressed the knob during the test).

**Next steps, in order**
1. Run `uv run firmware/llm_deck/mock_host.py`, press and twist the knob, and confirm `open_needs_you` / `page` / `mute` events arrive. Check twist direction and whether one detent moves one page. [#28](https://github.com/dan-kirberger/3d-printing/issues/28)
2. Re-tune `COLOR_NEEDS_YOU` / `COLOR_UNREAD` once the new domes are printed. [#28](https://github.com/dan-kirberger/3d-printing/issues/28)
3. Write the real host app with `firmware/llm_deck/deck_client.py` (Python + pyserial). The personal app name and labels stay in the private share. [#29](https://github.com/dan-kirberger/3d-printing/issues/29)
4. Work mode is **on** (`WORK_STEALTH_MODE = True`, flashed 2026-12-17): the deck is one serial port, no drive. To deploy, first send `{"dev_mode": true}` on the data port (or hold the knob while plugging in), then deploy; the next reboot returns to work mode. The user is testing it on the work computer next.
5. Possible third page: pull request stats (mergeable, has review feedback). Not designed; noted in [#29](https://github.com/dan-kirberger/3d-printing/issues/29).

**What works today**
- LED map (verified on hardware 2026-12-17 with a per-LED color test): dome LEDs are `3–5` and `9–11` (0-based); the strip is longer than 8. Brightness pinned at 100%.
- Home and usage pages render in `preview_oled.py`; on hardware the deck accepted counts and budgets from `mock_host.py` with no errors (screen not yet reviewed by the user).
- Optional private `brand.py` on CIRCUITPY gives a personal boot splash (name + logo); kept in the private share, never in this repo.
- Recovering the CIRCUITPY drive without opening the case: in work mode send `{"dev_mode": true}` (verified on hardware); in dev mode, if macOS stops showing the drive, run `import microcontroller; microcontroller.reset()` from the REPL console port.
- Enclosure v3.2: printed and assembled.

## Files and commands
| What | Where |
| --- | --- |
| Every dimension | `models/lib/llm_deck.py` (`CFG`) |
| Printed parts | `models/llm_deck_{body,base,faceplate,knob,domes}.py` |
| Assembly and simulation spec | `models/llm_deck_assembly.py` |
| Firmware, host client, dummy host, screen preview | `firmware/llm_deck/` (`code.py`, `deck_client.py`, `mock_host.py`, `preview_oled.py`) |
| v1/v2 simulator regression models | `tests/fixtures/llm_deck.py` |
| Print files and settings | `exports/to_print/llm_deck_v3_2/` (git-ignored) |
| Private images, old renders | Outside the repo, in `<library>/projects/llm_deck/` (or legacy private folder per personal agent config) |

```bash
uv run python tools/fetch_cad_part.py --all        # once per machine, before simulating
uv run python tools/inspect_part.py models/llm_deck_base.py
uv run python tools/simulate_assembly.py models/llm_deck_assembly.py --video
uv run pytest -q
```

Expected simulation result: no failures, and one deliberate warning (the knob pulls off by friction).

## Open questions
Checklist for these on the printed v3.2: [#30](https://github.com/dan-kirberger/3d-printing/issues/30).
- **LED strip wire joint.** The strip is measured, but the bend next to it is only modeled: the first LED section curves down the left wall at about `5 mm` radius. Check that it bends without stressing the joint. The plugs and the `5 mm` cable jacket must come off; they do not fit past the faceplate.
- **Faceplate feel with the shell on.** It is loose on the bare sled, and the whole front flexes a little on a knob press. The simulation gives `0.2 mm` of play once the shell is on; confirm on the print before adding any clip.
- **Cable slack.** The Feather-OLED cable bows out past the tray wall, where the shell could catch it. The OLED-encoder cable shows through the floor opening under the faceplate.
- **Knob fit.** The bore has `0.20 mm` total clearance on the D-shaft. It went on; grip is not reported.
- **Spring feel.** Feather latch, rear detents, and dome twist (`dome_nub_bite`, `0.15 mm`) are calculated only.

## History
### Firmware 0.2.1 — 2026-12-17 — flashed
- **Changed:** usage page is now one 0–100% bar per budget instead of a spend-vs-pace graph (user: a bar is enough). Two budgets for now, Copilot and Anthropic; the protocol drops `elapsed` and `history`.

### Firmware 0.2.0 — 2026-12-17 — flashed, knob events not yet confirmed
- **Why:** the deck now serves a harness that runs many sessions, so it shows counts per state instead of one in-flight number.
- **Changed:** removed the ticker graph and dimmer. Home page shows active / needs you (flashing) / unread; usage page shows up to 3 budget graphs. Knob press asks the host to open a Needs You session, twist changes page, hold mutes. Protocol v2 (partial `sessions` / `budgets` updates). New cross-platform `deck_client.py` and a fake-harness `mock_host.py`.
- **LEDs (hardware):** domes map to LEDs `3–5` and `9–11`; colors tuned to red `(255, 18, 0)` and deep emerald `(0, 120, 40)` through opaque domes.

### v3.2 — 2026-12-16 — front parts printed 2026-12-17
- **Why:** a review of v3.1 found faults the simulator had passed, because the spec never asked about them.
- **Changed:**
  - Feather latch was fused to the board ledge. Split the ledge and made the latch a free `16 mm` beam with a deeper tooth.
  - OLED had only pin friction behind it. Added backstop ribs.
  - Rear detent springs were anchored at both ends. Opened one end.
  - Nothing held up the LED strip (LEDs face up, so its adhesive faces away from the deck). Added lips, and openings for its leads.
  - Domes lifted straight out. Added a drop-in + twist lock.
  - Only the two rear corners kept the sled in the shell when lifted. Added front ears.
  - Removed the `RESET` pinhole: it missed the board, and the buttons press downward.
- **Result (printed, from user report and photos):** faceplate, knob, and base assembled with no visible breakage. All boards fit, both `50 mm` cables reach, and the USB-C port lines up with its opening. Fitting the encoder's panel nut secured it much better than the cradle alone. The unit runs over USB, and the knob clicks with the nut fitted.
- **Problems (printed):** the Feather slides `1-2 mm` when the USB cable is pushed or pulled. Assembly order was not obvious: the user could not tell what snaps and what slides.
- **Fixed in CAD 2026-12-17, not printed:** the Feather's front stop was sized for PCB plus USB-C overhang, but the connector passes through the wall opening. Moved the stop back `1.2 mm`, cutting play from `1.6` to `0.4 mm`. The printed base can take a `1.2 mm` shim between the board's front edge and the stop instead of a reprint.
- **LED strip measured 2026-12-17:** `9.25 mm` wide, `1.27 mm` at an LED (the design assumed `10.0 x 1.9`). Narrowed the shell channel from `10.6` to `9.85 mm`; in the old one, a strip pushed to one side would have slipped off the opposite lip. Not printed.
- **Spare LED for the wire joint, 2026-12-17:** the joint is `2 mm` thick, its sleeve `4 mm`, the cable `5 mm`. A 7-LED strip ended `6.7 mm` from the wall, too close for the sleeve to turn. Now 8 LEDs with the first one dark and bent down the wall (user's idea); opened the left end of the channel and thinned that wall by `1.4 mm`. Simulated, not printed.
- **Simulator:** added `max_play_mm` to retention checks. The old check only asked whether a part was blocked within `1.5 mm`, so it passed this.

### v3.1 — 2026-12-16 — designed, simulated, not printed
- **Why:** first pass through the assembly simulator with real Adafruit STEP files.
- **Changed:** removed the faceplate snap tabs. The encoder now sits in a plain cradle, and four pads on the sled brace its board corners from behind. Added the Feather latch and relieved the knob around the encoder bushing.
- **Result:** every check passed, yet see v3.2.

### v3 — designed, not printed
- **Changed:** switched to an open sled and slide-over shell, so all boards are wired in the open and never unplugged.

### v2 — printed, abandoned
- **Result (printed):** the small snap tabs broke right away, as the design review had warned, and the knob never attached to the front plate.
- **Led to:** v3.1 dropping the tabs.

### v1 → v2
Four faults got past static overlap checks in v1 and prompted the simulator (issue #1):
- The faceplate could fall forward and the base could slide back out.
- The knob bottomed out on the faceplate, so it could not be pressed.
- The Feather sat too far from the OLED for a `50 mm` cable, and a wall blocked its port.
- The OLED was modeled from specs for an older, non-STEMMA board.

## Decisions
- **No small printed snap tabs.** v2 proved they break. Trap parts between two larger pieces instead.
- **Springs bend in the XY plane**, never across print layers.
- **Use the encoder's panel nut.** Confirmed on the v3.2 print; the sled braces are now a backup.
- **Sled + slide-over shell:** wiring happens on an open desk.
- **Twist-lock domes:** `0.20 mm` per side is a slip fit on this printer, and the domes should still come off for LED access.
- **No reset pinhole:** holding the knob while plugging in recovers the board.
- **Generic in public, personal in private:** see the author's note at the top.

## Lessons
- Act on a layer-direction warning before printing. The v2 tabs were flagged and still printed.
- A passing simulation only answers the questions in the spec. Probe every loose part in every direction.
- Typed-in spring dimensions prove nothing about the CAD. Link each one with `root_center`.
- Model the real assembly order, including wires and parts that ride along on a carrier.
- Use the vendor's STEP file, not reseller dimensions.
- "Blocked" is not "snug". Set `max_play_mm` on every captured part.
- Print the riskiest small parts before the big ones.
