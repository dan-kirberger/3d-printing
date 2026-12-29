---
name: preflight-3mf-check
description: >-
  MANDATORY pre-flight sanity check before handing off, staging, slicing, or
  recommending any `.3mf`, `.gcode.3mf`, or `.gcode` file for the Bambu Lab X2D
  (packaged from `<library>/templates/`, exported from Bambu Studio, or
  downloaded from MakerWorld). Runs `tools/check_3mf.py` and presents a simple,
  easy-to-read summary scorecard to the user.
---

# Pre-Flight `.3mf` & G-Code Sanity Check (`tools/check_3mf.py`)

Always run this pre-flight gate before telling the user a `.3mf`, `.gcode.3mf`, or `.gcode` file is ready to print on the **Bambu Lab X2D**. It catches slicer, support, dual-nozzle, and filament gotchas that pure mesh checks miss.

---

## 1. When This Skill Must Run
Run `tools/check_3mf.py` whenever you:
- Package a print-ready `.3mf` from `<library>/templates/` or stage `.3mf` files into `<library>/prints/<project>/`.
- Inspect, modify, or recommend a `.3mf` / `.gcode.3mf` downloaded from MakerWorld or saved from Bambu Studio.
- Slice a plate via Bambu Studio CLI or audit a `.gcode` file for support stability or negative-part cavities.

---

## 2. Commands to Run

### Fast static check (`< 1s`, also checks embedded G-code automatically if already sliced)
```powershell
uv run python tools/check_3mf.py path/to/project.3mf --summary
```

### Full static + G-code support-stability audit (slices via Bambu Studio CLI)
Use `--slice` whenever the print has **supports enabled**, **tall parts**, **multi-material support interfaces**, or **`negative_part` cavities** (e.g., underside weight pockets) and Bambu Studio CLI is installed:
```powershell
uv run python tools/check_3mf.py path/to/project.3mf --slice --summary
```
*(To inspect a standalone G-code file directly: `uv run python tools/check_3mf.py path/to/plate_1.gcode --summary`. Omit `--summary` for plain terminal formatting, or pass `--json` for structured output.)*

---

## 3. How to Act on the Verdict
- **`FAIL` (`errors > 0`, exit code `1`)**: **Do not** hand off as print-ready. Fix the underlying slicer/template setting (e.g., `Top Z = 0`, `Interface spacing = 0`, move TPU off Right Bowden nozzle, add a `support_blocker` over `negative_part` cavities, fix floating on-model tree trunks) and re-run until `FAIL` clears. If inspecting a user-supplied file you are not editing, block print sign-off and lead with the required fixes.
- **`WARN` (`warnings > 0`)**: Fix automatically if you packaged the `.3mf` yourself; otherwise flag each warning clearly with its recommended fix so the user can approve or adjust before printing.
- **`PASS`**: Proceed with staging/handoff and include the short pass summary below.

---

## 4. Simple, Easy-to-Read Output Format for the User
Always summarize the tool's output to the user using this compact, scannable format (do **not** dump raw JSON or long terminal logs):

```markdown
### Pre-Flight Check: `<filename>` — **PASS** / **WARN** / **FAIL**
- **Audit:** Static + G-code *(or Static only)* · **Profile:** `<layer> mm`, `<infill>`, supports `<mode>` · **Filaments:** `<slots>` · **Est. time:** `<time>` *(omit if unsliced)*
- **Issues to fix:** *(omit this section when verdict is PASS)*
  - **FAIL** — `<short title>`: `<concise reason with key numbers>` → **Fix:** `<1-line action>`
  - **WARN** — `<short title>`: `<concise reason with key numbers>` → **Fix:** `<1-line action>`
- **Passed:** `<short comma-separated list of passed checks>`
```

### Example Output (WARN)
> ### Pre-Flight Check: `bookend_pair.3mf` — **WARN**
> - **Audit:** Static + G-code · **Profile:** `0.2 mm`, `grid`, supports `tree(auto)` · **Filaments:** Slot 1 (Ext 1): PLA Wood; Slot 2 (Ext 2): PETG HF · **Est. time:** `16h 30m`
> - **Issues to fix:**
>   - **WARN** — **X2D Left vs Right nozzle `support_speed` mismatch**: Left Direct Drive is `150 mm/s` while Right Bowden is `80 mm/s` → **Fix:** Set `support_speed` to `80–100 mm/s` on both Left (idx 0) and Right (idx 3) extruders.
>   - **WARN** — **Curved overhangs over PETG interface**: `88%` of overhangs are sloped `25°–75°` → **Fix:** Use same-material breakaway supports (`Top Z = 0.20 mm`) instead of PETG interface.
> - **Passed:** Support interface settings, G-code negative_part cavities clear of supports

### Example Output (PASS)
> ### Pre-Flight Check: `bracket_v2.3mf` — **PASS**
> - **Audit:** Static + G-code · **Profile:** `0.2 mm`, `gyroid`, supports `normal(auto) / snug` · **Filaments:** Slot 1 (Ext 1): PLA Basic; Slot 2 (Ext 2): PETG HF · **Est. time:** `2h 15m`
> - **Passed:** Support interface settings, Overhang geometry vs. support interface, X2D dual-nozzle support speed symmetry, Filament guardrails, Plate packing & print-time risk, G-code support spire stability, G-code floating on-model tree check
