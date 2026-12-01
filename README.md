# Bambu Lab X2D — Agentic 3D Printing Studio

A parametric Python CAD (`build123d`) + visual-verification + Bambu Studio workspace tailored for the **Bambu Lab X2D** dual-nozzle printer. Designed for AI-assisted design iteration with Antigravity (see [AGENTS.md](AGENTS.md) and `.agents/skills/`).

## Quickstart (macOS & Windows)

1. Install [uv](https://docs.astral.sh/uv/) and **Bambu Studio**.
2. Clone this repo and install the Python 3.12 CAD environment:
   ```bash
   uv sync
   ```
3. Build, check printability, and render the sample parametric part:
   ```bash
   uv run python tools/inspect_part.py models/desk_cable_clip.py
   ```
   This generates:
   - `exports/desk_cable_clip.step` — native B-rep CAD (drag-and-drop into Bambu Studio)
   - `exports/desk_cable_clip.3mf` — high-res 3MF (for Bambu Studio CLI or double-click)
   - `exports/desk_cable_clip.stl` — backup STL mesh
   - `renders/desk_cable_clip_views.png` — 6-view shaded contact sheet with mm axes and X2D diagnostics

## Bambu Studio Helper

```bash
# Inspect mesh metadata via Bambu Studio CLI
uv run python tools/bambu_studio.py info exports/desk_cable_clip.3mf

# Open in Bambu Studio GUI (macOS LaunchServices or local Windows shell)
uv run python tools/bambu_studio.py open exports/desk_cable_clip.3mf

# Headless CLI slicing (works best with a .3mf containing embedded X2D presets)
uv run python tools/bambu_studio.py slice exports/desk_cable_clip.3mf --arrange --orient
```

## Workspace Structure

```text
├── AGENTS.md                         # Bambu X2D specs, FDM tolerances, workflow rules
├── pyproject.toml                    # Python 3.12 + build123d/trimesh/matplotlib deps
├── tools/
│   ├── inspect_part.py               # STEP/3MF/STL export + X2D printability + 6-view render
│   └── bambu_studio.py               # Cross-platform Bambu Studio CLI & GUI helper
├── .agents/skills/
│   ├── build123d-design/SKILL.md     # Parametric CAD + visual verification skill
│   └── bambu-x2d-slicing/SKILL.md    # Bambu Studio & X2D dual-nozzle slicing skill
├── models/
│   └── desk_cable_clip.py            # Parametric build123d scripts (tracked in Git)
├── exports/                          # Generated STEP/3MF/STL exports (git-ignored)
└── renders/                          # Generated 6-view PNGs (git-ignored)
```

### Syncing Exports Across Machines (Google Drive)
`exports/` and `renders/` are git-ignored so GitHub stays lightweight with only text code, tooling, and skills (while parametric scripts in `models/*.py` stay version-controlled). To share or archive exported `.step`/`.3mf` files across machines, symlink `exports/` to a Google Drive folder or pass `--exports-dir` to `tools/inspect_part.py`.
