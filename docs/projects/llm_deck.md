# LLM Deck — Project Handoff

USB-C desk console for an LLM coding app: OLED session counter, two alarm domes ("Needs You" and "Done"), and a push/twist knob. Reference: [docs/llm_deck.md](../llm_deck.md) (hardware, wiring, USB protocol, assembly steps).

> **Note from the author:** this is the generic version. Personalizations (the specific app it connects to, logo, images) live in my private "shared" project, at `D:\t3\shared\` on the Windows machine. Read them there, and keep those names and images out of this repo, including commits, issues, and PRs.

## Start here
**As of 2026-12-16:** v3.2 is designed and simulated. No v3.x part has been printed. The last print was v2, which was abandoned.

**Next steps, in order**
1. Print the faceplate, knob, and base first (about `30 g`). They test the encoder mount that failed in v2 and need no LED strip.
2. Measure the LED strip (see Open questions). If it differs, change `strip_w` / `strip_stack_t` / `strip_space_t` in `models/lib/llm_deck.py` and rebuild the shell.
3. Print the shell and domes, then assemble using section 5 of the reference doc.
4. Hook up the real app with `firmware/llm_deck/electron_bridge.ts`.

**What works today**
- Electronics bench test (Feather, OLED, encoder) over USB: verified on hardware, before the rename. The renamed boot screen has not been flashed.
- OLED window and pin spacing: verified with the printed `models/llm_deck_oled_test.py` coupon.
- Enclosure v3.2: simulated only.

**In progress**
- v3.2 and the simulator improvements are on branch `feat/llm-deck-v3.2`. Check whether its PR has merged.
- That PR is the first GitHub run of the CI fix that fetches vendor STEP files before simulating (`.github/workflows/ci.yml`).

## Files and commands
| What | Where |
| --- | --- |
| Every dimension | `models/lib/llm_deck.py` (`CFG`) |
| Printed parts | `models/llm_deck_{body,base,faceplate,knob,domes}.py` |
| Assembly and simulation spec | `models/llm_deck_assembly.py` |
| Firmware, desktop bridge, host simulator | `firmware/llm_deck/` (`mock_host.py` runs on macOS/Linux only) |
| v1/v2 simulator regression models | `tests/fixtures/llm_deck.py` |
| Print files and settings | `exports/to_print/llm_deck_v3_2/` (git-ignored) |
| Private images, old renders | Outside the repo, in `D:\t3\shared\` (Windows machine) |

```bash
uv run python tools/fetch_cad_part.py --all        # once per machine, before simulating
uv run python tools/inspect_part.py models/llm_deck_base.py
uv run python tools/simulate_assembly.py models/llm_deck_assembly.py --video
uv run pytest -q
```

Expected simulation result: no failures, and one deliberate warning (the knob pulls off by friction).

## Open questions
- **LED strip size.** The design assumes `10.0 mm` wide and `1.9 mm` thick overall; the shell lips leave `2.2 mm`.
- **Encoder mount.** Is the knob click solid with the sled bracing the board? Fallback: if the encoder came with an M7 panel nut, clamp it to the faceplate. There is `4.4 mm` between faceplate and knob, or `2.9 mm` with the knob pressed. Measure the nut first.
- **Knob fit.** The bore has `0.20 mm` total clearance on the D-shaft. Never confirmed on a print.
- **Spring feel.** Feather latch, rear detents, and dome twist (`dome_nub_bite`, `0.15 mm`) are calculated only.

## History
### v3.2 — 2026-12-16 — designed, simulated
- **Why:** a review of v3.1 found faults the simulator had passed, because the spec never asked about them.
- **Changed:**
  - Feather latch was fused to the board ledge. Split the ledge and made the latch a free `16 mm` beam with a deeper tooth.
  - OLED had only pin friction behind it. Added backstop ribs.
  - Rear detent springs were anchored at both ends. Opened one end.
  - Nothing held up the LED strip (LEDs face up, so its adhesive faces away from the deck). Added lips, and openings for its leads.
  - Domes lifted straight out. Added a drop-in + twist lock.
  - Only the two rear corners kept the sled in the shell when lifted. Added front ears.
  - Removed the `RESET` pinhole: it missed the board, and the buttons press downward.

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
- Print the riskiest small parts before the big ones.
