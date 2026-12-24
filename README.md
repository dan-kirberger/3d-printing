# Maker & Hardware Projects Studio (3D Printing + Microcontrollers)

An AI-assisted maker workspace combining **parametric Python CAD (`build123d`)** for a **Bambu Lab X2D** dual-nozzle 3D printer with **microcontroller & CircuitPython gadget firmware** (RP2040 USB HID devices, custom electronics, and 3D-printed enclosures). Configured for seamless collaboration with Antigravity (see [AGENTS.md](AGENTS.md) and `.agents/skills/`).

## Quickstart (macOS & Windows)

1. Install [uv](https://docs.astral.sh/uv/) (and **Bambu Studio** for 3D printing).
2. Clone this repo and sync the Python 3.12 environment:
   ```bash
   uv sync
   ```

### 3D Printing (`models/` + Bambu Lab X2D)
Build, verify printability, and render a 6-view inspection sheet for any parametric part:
```bash
uv run python tools/inspect_part.py models/desk_cable_clip.py
```
Outputs (git-ignored):
- `exports/<name>.step` — native B-rep CAD (preferred for Bambu Studio GUI drag-and-drop)
- `exports/<name>.3mf` — high-res 3MF (for Bambu Studio CLI or double-click)
- `exports/<name>.stl` — backup STL mesh
- `renders/<name>_views.png` — 6-view shaded contact sheet with mm axes and X2D diagnostics

Bambu Studio helper:
```bash
uv run python tools/bambu_studio.py info exports/desk_cable_clip.3mf
uv run python tools/bambu_studio.py open exports/desk_cable_clip.3mf
uv run python tools/bambu_studio.py slice exports/desk_cable_clip.3mf --arrange --orient
```

### Microcontroller Gadgets (`firmware/` + CircuitPython)
Flash CircuitPython, install matching Adafruit libraries, and deploy firmware to boards like the Waveshare RP2040-Zero-M:
```bash
# Check connected RPI-RP2 bootloader, CIRCUITPY drive, and serial ports
uv run python tools/flash_circuitpython.py status

# Auto-flash CircuitPython + install libs + deploy code.py
uv run python tools/flash_circuitpython.py deploy firmware/t300rs_pedals --auto-flash

# Fast subsequent code.py deploys
uv run python tools/flash_circuitpython.py deploy firmware/t300rs_pedals
```
Downloaded `.uf2` images and CircuitPython library bundles are cached locally in `.cache/circuitpython/` (git-ignored).

## Workspace Structure

```text
├── AGENTS.md                                       # Hardware profiles, FDM tolerances, workflow rules
├── MODELS.md                                       # Tracked 3D print design backlog & status index
├── pyproject.toml                                  # Python 3.12 + build123d/trimesh/matplotlib deps
├── tools/
│   ├── inspect_part.py                             # STEP/3MF/STL export + X2D printability + 6-view render
│   ├── simulate_assembly.py                        # Declarative assembly simulator CLI (single & --all CI mode)
│   ├── sim/                                        # Kinematics, 6-DOF retention, cables, report & video renderers
│   ├── fetch_cad_part.py                           # SHA-256 verified vendor STEP CAD fetcher & local cache
│   ├── validate_models.py                          # Batch build, watertightness & X2D fit validator
│   ├── bambu_studio.py                             # Cross-platform Bambu Studio CLI & GUI helper
│   ├── studio_export.py                            # Builds every model into GLB/thumbnail/metrics bundles for studio/
│   └── flash_circuitpython.py                      # Cross-platform CircuitPython flash & deploy helper
├── .agents/skills/
│   ├── build123d-design/SKILL.md                   # Parametric CAD + visual verification skill
│   ├── bambu-x2d-slicing/SKILL.md                  # Bambu Studio & X2D dual-nozzle slicing skill
│   ├── custom-fit-workflow/SKILL.md                # Layout mockups, measurement intake & fit-tests
│   ├── microcontroller-gadgets/SKILL.md            # RP2040, CircuitPython, macOS USB HID & case co-design
│   └── workspace-publish/SKILL.md                  # Print staging, Studio library archiving & safe Git publish
├── studio/                                         # Web app (Unraid + Tailscale): 3D model browser, checks, library share
├── models/                                         # Parametric build123d CAD scripts & shared lib/
├── tests/                                          # Pytest unit, CAD integration & assembly regression suites
├── firmware/                                       # Self-contained microcontroller projects (manifest + code)
│   └── t300rs_pedals/                              # Thrustmaster T300RS pedals -> USB-C HID (RP2040-Zero-M)
├── docs/                                           # Project idea hubs & mechanical reference notes
├── exports/                                        # Generated STEP/3MF/STL exports & to_print/ (git-ignored)
└── renders/                                        # Generated 6-view PNGs & assembly guides (git-ignored)
```

### Studio (browse the models in 3D)
`studio/` is a small web app that builds every model and shows it in a browser 3D viewer with its print checks, part toggles, explode/cut controls and STEP/3MF downloads, grouped by the projects in `MODELS.md`. It runs on the Unraid server over Tailscale; see [studio/README.md](studio/README.md).
```bash
uv run python -m studio          # local: http://localhost:8790 (builds .cache/studio/ on first start)
```

### Testing & Automated Validation (CI)
GitHub Actions runs `ruff` and the tests on every pull request. Building and simulating real models is done locally while designing (or manually: Actions → CI → *Run workflow*):
```bash
# Lint Python tooling, shared CAD libraries, and tests
uv run ruff check .

# Fast unit tests (inspect_part, shared libs, validator, firmware manifests)
uv run pytest -m "not slow and not network"

# Full pytest suite including end-to-end CAD export/render & assembly fit checks
uv run pytest

# Build & printability validation across all models/*.py (or pass --changed-from origin/main)
uv run python tools/validate_models.py

# Programmatic assembly simulation across all ASSEMBLY_SPEC models (or a single assembly with --video)
uv run python tools/simulate_assembly.py --all --no-video
uv run python tools/simulate_assembly.py models/bt_gantry_assembly.py --video

# List or fetch verified off-the-shelf vendor STEP CAD parts
uv run python tools/fetch_cad_part.py --list
```

### Keeping GitHub Lightweight
`exports/`, `renders/`, `import/`, and `.cache/` are git-ignored so GitHub stays fast and clean with source code, parametric CAD scripts, firmware, tooling, and skills. Visual renders, mockups, measurements, and milestone exports live in the external Studio library directory (`STUDIO_LIBRARY`).

### Secret scanning (gitleaks)

This repo uses a tracked Git pre-commit hook (`.githooks/pre-commit`) to block accidental secret commits on Windows, macOS, and Linux, plus a CI check (`.github/workflows/gitleaks.yml`).

- Install `gitleaks`: `winget install Gitleaks.Gitleaks` (Windows), `brew install gitleaks` (macOS), or from [gitleaks releases](https://github.com/gitleaks/gitleaks/releases) (Linux).
- Enable hooks once per clone: `git config core.hooksPath .githooks`.
- Emergency bypass: `SKIP_GITLEAKS=1 git commit ...`.
