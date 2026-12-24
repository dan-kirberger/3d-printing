"""Playwright browser E2E smoke tests for the Studio 3D viewer, playback, and drag-to-fit."""

from __future__ import annotations

import base64
import io
import json
import socket
import sys
import threading
import time
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import httpx
import numpy as np
import pytest
import uvicorn
from PIL import Image
from playwright.sync_api import Page, sync_playwright

from studio.app import create_app
from studio.config import Settings
from tools import studio_export

pytestmark = pytest.mark.e2e

REPO = Path(__file__).resolve().parent.parent

# Fast 2-box synthetic assembly (stationary base + sliding top lid with 0.5 mm seated gap).
# Pushing u > 1.02 drives top_lid into base_unit for deterministic BVH clash testing.
MINI_ASSEMBLY_SCRIPT = """
from build123d import Box, Color, Compound, Location
from models.lib.assembly_spec import AssemblySpec, InsertionStep, PartSpec


def _build_base():
    a = Box(20, 20, 6).moved(Location((0, 0, 3)))
    a.color = Color(0.22, 0.25, 0.30)
    b = Box(10, 10, 4).moved(Location((0, 0, 8)))
    b.color = Color(0.45, 0.50, 0.56)
    return Compound(children=[a, b])


def _build_lid():
    lid = Box(20, 20, 4).moved(Location((0, 0, 12.5)))
    lid.color = Color(0.19, 0.71, 0.54)
    return lid


ASSEMBLY_SPEC = AssemblySpec(
    name="mini_assembly",
    parts=(
        PartSpec(
            id="base_unit",
            builder=_build_base,
            final_location=(0.0, -30.0, 0.0),
            insertion_order=0,
        ),
        PartSpec(
            id="top_lid",
            builder=_build_lid,
            final_location=(0.0, -30.0, 0.0),
            insertion_order=1,
            insertion_path=(
                InsertionStep(delta=(0.0, 0.0, -25.0), steps=5, label="Lower lid onto base"),
            ),
        ),
    ),
)


def build():
    return Compound(
        children=[
            _build_base().moved(Location((0, -30, 0))),
            _build_lid().moved(Location((0, -30, 0))),
        ]
    )
"""

CHROMIUM_ARGS = [
    "--use-gl=angle",
    "--use-angle=swiftshader",
    "--enable-webgl",
    "--ignore-gpu-blocklist",
    "--enable-unsafe-swiftshader",
]

RED_CLASH_HEX = 0xB91C1C


def _set_range(page: Page, selector: str, value: float) -> None:
    """Set a range input's value and fire a bubbling `input` event (without focusing)."""
    page.locator(selector).evaluate(
        """(el, val) => {
            el.value = String(val);
            el.dispatchEvent(new Event('input', { bubbles: true }));
        }""",
        value,
    )


def _viewer_state(page: Page) -> dict[str, Any]:
    return page.evaluate("() => window.__studioViewer.state()")


def _decode_png_data_url(data_url: str) -> np.ndarray:
    prefix = "data:image/png;base64,"
    assert data_url.startswith(prefix), f"Expected PNG data URL, got {data_url[:40]!r}"
    raw = base64.b64decode(data_url[len(prefix) :])
    with Image.open(io.BytesIO(raw)) as img:
        return np.asarray(img.convert("RGBA"))


@pytest.fixture(scope="module")
def studio_server(tmp_path_factory: pytest.TempPathFactory):
    """Export the synthetic mini_assembly bundle and serve it via the real FastAPI app."""
    root = tmp_path_factory.mktemp("studio_e2e")
    script = root / "mini_assembly.py"
    script.write_text(MINI_ASSEMBLY_SCRIPT, encoding="utf-8")

    data_dir = root / "data"
    out_dir = data_dir / "out"
    bundle_dir = out_dir / "models" / "mini_assembly" / "e2e"
    meta = studio_export.export_model(script, bundle_dir, "models/mini_assembly.py")
    assert meta["status"] == "PASS"
    assert meta["files"]["assembly"] == "assembly.json"
    meta["key"] = "e2e"
    meta["base"] = "models/mini_assembly/e2e/"

    catalog = {
        "version": studio_export.EXPORT_VERSION,
        "commit": "e2e0000",
        "commit_subject": "synthetic e2e fixture",
        "built_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "github": "https://github.com/dan-kirberger/3d-printing",
        "projects": [
            {
                "id": "mini-project",
                "title": "Mini Project",
                "status": "in_progress",
                "section": "In Progress",
                "models": ["mini_assembly"],
                "docs": [],
                "next_step": "Verify draft preview fit.",
            }
        ],
        "project_docs": {},
        "models": [meta],
    }
    (out_dir / "catalog.json").write_text(json.dumps(catalog), encoding="utf-8")

    settings = Settings(
        repo=REPO,
        data=data_dir,
        library=None,
        git_url=None,
        git_branch="main",
        poll_minutes=0,
        build_on_start=False,
        python=sys.executable,
        version="e2e",
        commit="e2e0000",
    )
    app = create_app(settings, background=False)

    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    sock.bind(("127.0.0.1", 0))
    sock.listen(128)
    port = sock.getsockname()[1]

    config = uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning")
    server = uvicorn.Server(config)
    server.install_signal_handlers = lambda: None  # type: ignore[method-assign]

    thread = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
    thread.start()

    base_url = f"http://127.0.0.1:{port}"
    deadline = time.monotonic() + 10.0
    while time.monotonic() < deadline:
        try:
            r = httpx.get(f"{base_url}/api/info", timeout=1.0)
            if r.status_code == 200:
                break
        except httpx.HTTPError:
            pass
        time.sleep(0.05)
    else:
        server.should_exit = True
        thread.join(timeout=5.0)
        sock.close()
        pytest.fail("Studio test server failed to start within 10 s")

    try:
        yield base_url, app, bundle_dir
    finally:
        server.should_exit = True
        thread.join(timeout=5.0)
        sock.close()


@pytest.fixture(scope="module")
def studio_server_url(studio_server) -> str:
    return studio_server[0]


@pytest.fixture(scope="module")
def browser_context():
    """Shared headless Chromium context with SwiftShader WebGL enabled."""
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True, args=CHROMIUM_ARGS)
        context = browser.new_context(viewport={"width": 1280, "height": 800})
        try:
            yield context
        finally:
            context.close()
            browser.close()


@pytest.fixture
def viewer_page(browser_context, studio_server_url: str):
    """Open /#/m/mini_assembly on a fresh page and wait for the 3D scene + assembly bar."""
    page = browser_context.new_page()
    console_errors: list[str] = []
    page_errors: list[str] = []

    page.on("console", lambda msg: console_errors.append(msg.text) if msg.type == "error" else None)
    page.on("pageerror", lambda err: page_errors.append(str(err)))

    page.goto(f"{studio_server_url}/#/m/mini_assembly", wait_until="domcontentloaded")
    page.locator("#loading").wait_for(state="detached", timeout=25_000)
    page.locator("#asm-bar").wait_for(state="visible", timeout=10_000)
    page.wait_for_function("() => Boolean(window.__studioViewer)", timeout=10_000)

    try:
        yield page, console_errors, page_errors
    finally:
        page.close()


def test_clean_load_zero_errors(viewer_page):
    page, console_errors, page_errors = viewer_page

    assert console_errors == [], f"Console errors on load: {console_errors}"
    assert page_errors == [], f"Page errors on load: {page_errors}"
    assert page.locator("#asm-play").inner_text() == "↻ Replay"
    assert "Assembled" in page.locator("#asm-step").inner_text()

    st = _viewer_state(page)
    assert set(st["parts"]) == {"base_unit", "top_lid"}
    assert st["parts"]["base_unit"]["visible"] is True
    assert st["parts"]["top_lid"]["visible"] is True
    assert st["parts"]["top_lid"]["position"] == pytest.approx([0.0, 0.0, 0.0], abs=1e-3)


def test_scrubber_sync_and_3d_pose(viewer_page):
    page, console_errors, page_errors = viewer_page

    # Scrub to t = 0.0 (start of insertion: +25 mm along Z)
    _set_range(page, "#asm-scrub", 0.0)
    assert float(page.locator("#asm-scrub").input_value()) == pytest.approx(0.0, abs=1e-3)
    assert "Start" in page.locator("#asm-step").inner_text()

    st0 = _viewer_state(page)
    assert st0["asmTime"] == pytest.approx(0.0, abs=1e-3)
    assert st0["parts"]["base_unit"]["position"] == pytest.approx([0.0, 0.0, 0.0], abs=1e-3)
    assert st0["parts"]["top_lid"]["position"] == pytest.approx([0.0, 0.0, 25.0], abs=1e-3)
    assert st0["parts"]["top_lid"]["worldMin"][2] == pytest.approx(35.5, abs=0.2)

    # Scrub to t = 0.5 (halfway down: +12.5 mm along Z) — confirm no snap-back
    _set_range(page, "#asm-scrub", 0.5)
    assert float(page.locator("#asm-scrub").input_value()) == pytest.approx(0.5, abs=1e-3)
    assert "Lower lid onto base" in page.locator("#asm-step").inner_text()

    st50 = _viewer_state(page)
    assert st50["asmTime"] == pytest.approx(0.5, abs=1e-3)
    assert st50["parts"]["top_lid"]["position"] == pytest.approx([0.0, 0.0, 12.5], abs=1e-3)
    assert st50["parts"]["top_lid"]["worldMin"][2] == pytest.approx(23.0, abs=0.2)

    assert console_errors == []
    assert page_errors == []


def test_play_pause_and_replay_completion(viewer_page):
    page, console_errors, page_errors = viewer_page

    # Clicking Replay from t = 1.0 resets to 0.0 and begins playback
    page.locator("#asm-play").click()
    assert page.locator("#asm-play").inner_text() == "⏸ Pause"
    assert _viewer_state(page)["asmPlaying"] is True

    # Timeline advances smoothly past 0.15
    page.wait_for_function("() => window.__studioViewer.state().asmTime >= 0.15", timeout=5_000)
    mid = _viewer_state(page)
    assert 0.15 <= mid["asmTime"] < 0.99
    assert 0.0 < mid["parts"]["top_lid"]["position"][2] < 25.0

    # Pause mid-playback and verify timeline holds steady
    page.locator("#asm-play").click()
    assert page.locator("#asm-play").inner_text() == "▶ Play"
    t_paused = _viewer_state(page)["asmTime"]
    assert _viewer_state(page)["asmPlaying"] is False
    page.wait_for_timeout(250)
    assert _viewer_state(page)["asmTime"] == pytest.approx(t_paused, abs=1e-3)

    # Resume and wait for completion at t = 1.0
    page.locator("#asm-play").click()
    page.wait_for_function(
        "() => !window.__studioViewer.state().asmPlaying && window.__studioViewer.state().asmTime >= 0.999",
        timeout=12_000,
    )
    assert page.locator("#asm-play").inner_text() == "↻ Replay"
    assert "Assembled" in page.locator("#asm-step").inner_text()
    assert _viewer_state(page)["parts"]["top_lid"]["position"] == pytest.approx([0.0, 0.0, 0.0], abs=1e-3)

    assert console_errors == []
    assert page_errors == []


def test_drag_to_fit_and_bvh_collision_highlighting(viewer_page):
    page, console_errors, page_errors = viewer_page

    # Enable drag-to-fit mode
    page.locator("#asm-drag").click()
    page.locator("#drag-bar").wait_for(state="visible", timeout=5_000)
    assert _viewer_state(page)["dragMode"] is True
    assert (page.locator("#drag-hit").text_content() or "").strip() == "Clear"

    # Slide to u = 0.5 (clear of base)
    _set_range(page, "#drag-slider", 0.5)
    assert (page.locator("#drag-hit").text_content() or "").strip() == "Clear"
    assert "sim-PASS" in (page.locator("#drag-hit").get_attribute("class") or "")
    st_clear = _viewer_state(page)
    assert st_clear["collidingParts"] == []
    assert st_clear["parts"]["top_lid"]["position"] == pytest.approx([0.0, 0.0, 12.5], abs=1e-3)
    assert RED_CLASH_HEX not in st_clear["parts"]["top_lid"]["emissiveHex"]
    assert RED_CLASH_HEX not in st_clear["parts"]["base_unit"]["emissiveHex"]

    # Push past seated to u = 1.10 (top_lid penetrates 2.0 mm into base_unit)
    _set_range(page, "#drag-slider", 1.10)
    hit_text = (page.locator("#drag-hit").text_content() or "").strip()
    assert hit_text.startswith("Clash ·"), f"Expected Clash pill, got {hit_text!r}"
    assert "base unit" in hit_text
    assert "sim-FAIL" in (page.locator("#drag-hit").get_attribute("class") or "")

    st_clash = _viewer_state(page)
    assert set(st_clash["collidingParts"]) == {"top_lid", "base_unit"}
    assert st_clash["detentHighlight"] is False
    assert st_clash["parts"]["top_lid"]["position"] == pytest.approx([0.0, 0.0, -2.5], abs=1e-3)
    assert all(h == RED_CLASH_HEX for h in st_clash["parts"]["top_lid"]["emissiveHex"])
    assert all(h == RED_CLASH_HEX for h in st_clash["parts"]["base_unit"]["emissiveHex"])

    # Reset snaps back to u = 1.0 and clears collision + red highlight
    page.locator("#drag-reset").click()
    assert float(page.locator("#drag-slider").input_value()) == pytest.approx(1.0, abs=1e-3)
    assert (page.locator("#drag-hit").text_content() or "").strip() == "Clear"
    st_reset = _viewer_state(page)
    assert st_reset["collidingParts"] == []
    assert st_reset["parts"]["top_lid"]["position"] == pytest.approx([0.0, 0.0, 0.0], abs=1e-3)
    assert RED_CLASH_HEX not in st_reset["parts"]["top_lid"]["emissiveHex"]
    assert RED_CLASH_HEX not in st_reset["parts"]["base_unit"]["emissiveHex"]

    assert console_errors == []
    assert page_errors == []


def test_webgl_render_sanity_non_blank_and_changes(viewer_page):
    page, console_errors, page_errors = viewer_page

    _set_range(page, "#asm-scrub", 0.0)
    img0 = _decode_png_data_url(page.evaluate("() => window.__studioViewer.capturePngDataUrl()"))

    _set_range(page, "#asm-scrub", 1.0)
    img1 = _decode_png_data_url(page.evaluate("() => window.__studioViewer.capturePngDataUrl()"))

    assert img0.shape == img1.shape
    h, w, _ = img0.shape
    assert w > 100 and h > 100

    # Each render must be non-blank and non-uniform
    for label, img in (("t=0", img0), ("t=1", img1)):
        opaque_px = int(np.count_nonzero(img[:, :, 3] > 0))
        rgb_std = float(img[:, :, :3].astype(np.float32).std())
        assert opaque_px > 500, f"Canvas at {label} appears blank ({opaque_px} non-transparent pixels)"
        assert rgb_std > 1.0, f"Canvas at {label} appears uniform (RGB std={rgb_std:.3f})"

    # Moving top_lid by 25 mm must visibly change the rendered framebuffer
    diff = np.abs(img0.astype(np.int16) - img1.astype(np.int16))
    changed_px = int(np.count_nonzero(diff.max(axis=2) > 5))
    assert changed_px > 500, f"Expected visible WebGL change between t=0 and t=1, got {changed_px} changed pixels"

    assert console_errors == []
    assert page_errors == []


def _fil_card(page: Page, color_name: str):
    """A card by its title: other cards may name the same color in their "Support interface" line."""
    return page.locator(".fil-card", has=page.locator("h3", has_text=color_name))


def test_filaments_tab_add_step_filter_and_csv_import(browser_context, studio_server_url: str):
    """Browser E2E for the Filaments tab: add modal, +/- stepper, filters, and CSV preview/import."""
    page = browser_context.new_page()
    console_errors: list[str] = []
    page_errors: list[str] = []
    page.on("console", lambda msg: console_errors.append(msg.text) if msg.type == "error" else None)
    page.on("pageerror", lambda err: page_errors.append(str(err)))

    try:
        page.goto(f"{studio_server_url}/#/filaments?v=cards", wait_until="domcontentloaded")
        page.locator("#fil-add-btn").wait_for(state="visible", timeout=10_000)

        # Add a filament through the modal
        page.locator("#fil-add-btn").click()
        page.locator("#fil-edit-dialog").wait_for(state="visible", timeout=5_000)
        page.fill("#fe-brand", "Bambu Lab")
        page.fill("#fe-material", "PLA")
        page.fill("#fe-subtype", "Matte")
        page.fill("#fe-color-name", "Charcoal")
        page.fill("#fe-color-hex", "#2B2B2B")
        page.fill("#fe-spools", "1")
        page.locator("#fe-save").click()

        _fil_card(page, "Charcoal").wait_for(state="visible", timeout=5_000)
        assert "1 spool" in _fil_card(page, "Charcoal").inner_text()

        # Increment spool count via the '+' stepper
        _fil_card(page, "Charcoal").locator('button[data-step="1"]').click()
        page.locator(".fil-card", has_text="2 spools").wait_for(state="visible", timeout=5_000)

        # Import a BambuMan-style CSV with preview -> commit
        sample_csv = (
            "brand,material,subtype,color_name,rgba,tray_uid\n"
            "Bambu Lab,PETG,Translucent,Clear,FFFFFF44,TAG100\n"
            "Polymaker,PLA,Basic,Army Green,4B5320FF,\n"
            "Bambu Lab,PLA,Wood,Rosewood,3F231CFF,TAG101\n"
        )
        page.locator("#fil-import-btn").click()
        page.locator("#fil-import-dialog").wait_for(state="visible", timeout=5_000)
        page.fill("#fi-text", sample_csv)
        page.locator("#fi-preview-btn").click()
        page.locator("#fi-preview .fi-table tbody tr").first.wait_for(state="visible", timeout=5_000)
        assert page.locator("#fi-preview .fi-table tbody tr").count() == 3
        page.locator("#fi-commit").click()

        _fil_card(page, "Army Green").wait_for(state="visible", timeout=5_000)
        assert page.locator(".fil-card").count() == 4

        # Filter by material PETG -> only Translucent Clear remains
        page.locator('#fil-mat button[data-mat="PETG"]').click()
        assert page.locator(".fil-card").count() == 1
        assert "Clear" in page.locator(".fil-card").first.inner_text()

        # The finish filter offers only what the chosen material comes in, and resets when it can't apply
        finish = page.locator("#fil-finish")
        assert finish.is_hidden()
        page.locator("#fil-more-btn").click()
        assert finish.locator("option").all_inner_texts() == ["All finishes", "Translucent"]
        page.locator('#fil-mat button[data-mat="PLA"]').click()
        finish.select_option("Wood")
        assert page.locator(".fil-card h3").all_inner_texts() == ["Rosewood"]
        assert page.locator(".fil-swatch.fin-wood").count() == 1
        assert "f=Wood" in page.url
        # Folding the filters away leaves a count, so an active one can't be forgotten
        page.locator("#fil-more-btn").click()
        assert finish.is_hidden() and page.locator("#fil-more-btn").inner_text() == "Filters · 1"
        page.locator("#fil-more-btn").click()
        page.locator('#fil-mat button[data-mat="PETG"]').click()
        assert finish.input_value() == "all"
        assert page.locator(".fil-card h3").all_inner_texts() == ["Clear"]

        # Reset material filter and verify search
        page.locator('#fil-mat button[data-mat="all"]').click()
        page.fill("#fil-q", "polymaker")
        assert page.locator(".fil-card").count() == 1
        assert "Army Green" in page.locator(".fil-card").first.inner_text()
        page.fill("#fil-q", "")

        # Chips on a card share one height and baseline (page-level .brand/.sub styles must not leak in)
        boxes = _fil_card(page, "Charcoal").locator(".fil-tag").evaluate_all(
            "els => els.map(e => { const r = e.getBoundingClientRect(); return [Math.round(r.top), Math.round(r.height)]; })"
        )
        assert len(boxes) == 3 and len({tuple(b) for b in boxes}) == 1, boxes

        # Nothing is loaded without a printer, and the Loaded filter says so
        assert page.locator(".fil-slot").count() == 0
        page.locator("#fil-loaded").click()
        assert "isn't reporting any loaded spools" in page.locator("#fil-grid").inner_text()
        page.locator("#fil-loaded").click()

        # Out of stock is hidden by default, with a way to bring it back
        assert page.locator("#fil-hidden").inner_text() == ""
        _fil_card(page, "Rosewood").locator('button[data-step="-1"]').click()
        _fil_card(page, "Rosewood").wait_for(state="detached", timeout=5_000)
        assert "1 out of stock hidden" in page.locator("#fil-hidden").inner_text()
        page.locator("#fil-show-out").click()
        assert "s=all" in page.url
        _fil_card(page, "Rosewood").locator('button[data-step="1"]').click()
        page.locator(".fil-card.fil-out").wait_for(state="detached", timeout=5_000)
        page.locator('#fil-stock button[data-stock="in"]').click()
        assert page.locator(".fil-card").count() == 4

        # Color wall: grouped by material and finish, with both uses of the 2nd nozzle for a picked PLA
        page.locator('#fil-view button[data-view="wall"]').click()
        assert "v=cards" not in page.url
        assert page.locator(".fw-tile").count() == 4
        assert page.locator(".fw-group").count() == 2
        assert sorted(page.locator(".fw-finish h3").all_inner_texts()) == ["Basic", "Matte", "Translucent", "Wood"]
        assert page.locator(".fw-swatch.fin-matte").count() == 1
        assert page.locator(".fw-pair").count() == 0
        page.locator(".fw-tile", has_text="Army Green").click()
        assert "Army Green" in page.locator(".fw-pair .fw-use").first.inner_text()
        assert "Charcoal" in page.locator('.fw-use[data-role="color"]').inner_text()
        assert "PETG" in page.locator('.fw-use[data-role="support"]').inner_text()
        assert "Charcoal" in page.locator(".fw-tile.is-color").inner_text()
        assert "Clear" in page.locator(".fw-tile.is-support").inner_text()
        page.locator(".fw-pair [data-edit]").click()
        assert page.locator("#fe-color-name").input_value() == "Army Green"
        page.locator("#fe-cancel").click()
        page.locator("[data-clear-pair]").click()
        assert page.locator(".fw-pair").count() == 0

        assert console_errors == [], f"Console errors: {console_errors}"
        assert page_errors == [], f"Page errors: {page_errors}"
    finally:
        page.close()


def test_printer_tab_live_sse_progress_ams_and_save_to_filaments(browser_context, studio_server):
    """Browser E2E for live Printer status: unconfigured setup, SSE live update, header pill, AMS, and save."""
    base_url, app, _ = studio_server
    page = browser_context.new_page()
    console_errors: list[str] = []
    page_errors: list[str] = []
    page.on("console", lambda msg: console_errors.append(msg.text) if msg.type == "error" else None)
    page.on("pageerror", lambda err: page_errors.append(str(err)))

    try:
        page.goto(f"{base_url}/#/printer", wait_until="domcontentloaded")
        page.locator(".pr-setup").wait_for(state="visible", timeout=10_000)
        assert page.locator("#printer-pill").is_hidden()

        # Push a live dual-nozzle X2D telemetry payload over SSE (no page reload!)
        app.state.printer.ingest_message(
            {
                "print": {
                    "gcode_state": "RUNNING",
                    "stg_cur": 0,
                    "subtask_name": "mini_assembly_plate1.gcode.3mf",
                    "mc_percent": 64,
                    "mc_remaining_time": 72,
                    "layer_num": 128,
                    "total_layer_num": 200,
                    "spd_lvl": 2,
                    "spd_mag": 100,
                    "bed_temper": 60.0,
                    "bed_target_temper": 60.0,
                    "cooling_fan_speed": "12",
                    "device": {
                        "extruder": {
                            "state": 16,
                            "info": [
                                {"id": 0, "temp": (0 << 16) | 40, "snow": (0 << 8) | 1},
                                {"id": 1, "temp": (220 << 16) | 220, "snow": (0 << 8) | 0},
                            ],
                        },
                        "nozzle": {
                            "info": [
                                {"id": 0, "diameter": 0.4},
                                {"id": 1, "diameter": 0.4},
                            ]
                        },
                        "ctc": {"info": {"temp": (45 << 16) | 44}},
                    },
                    "ams": {
                        "tray_now": "0",
                        "ams": [
                            {
                                "id": "0",
                                "humidity": "5",
                                "humidity_raw": "22",
                                "temp": "26.5",
                                "tray": [
                                    {
                                        "id": "0",
                                        "tray_type": "PLA",
                                        "tray_sub_brands": "PLA Matte",
                                        "tray_color": "31B48AFF",
                                        "tray_info_idx": "GFA01",
                                        "tray_uuid": "RFID-E2E-MINT",
                                        "remain": 82,
                                    },
                                    {
                                        "id": "1",
                                        "tray_type": "PETG",
                                        "tray_sub_brands": "PETG HF",
                                        "tray_color": "FF6B35FF",
                                        "remain": 45,
                                    },
                                    {"id": "2"},
                                    {"id": "3"},
                                ],
                            }
                        ],
                    },
                }
            },
            connected=True,
        )

        # Header live pill & dashboard update automatically via SSE
        page.locator("#printer-pill").wait_for(state="visible", timeout=5_000)
        assert "64%" in page.locator("#printer-pill").inner_text()
        page.locator(".pr-pct", has_text="64%").wait_for(state="visible", timeout=5_000)
        assert "Left Nozzle" in page.locator(".pr-temps").inner_text()
        assert "Right Nozzle" in page.locator(".pr-temps").inner_text()
        assert "220°C / 220°C" in page.locator(".pr-temps").inner_text()
        assert "mini assembly" in page.locator(".pr-model-link").inner_text().lower()

        # AMS 1 shows 2 loaded slots + 2 empty slots
        assert page.locator(".pr-slot").count() == 4
        assert page.locator(".pr-slot.active").count() == 2
        assert "main nozzle" in page.locator(".pr-feeds").inner_text().lower()

        # Save A1 spool to Filaments in one click -> updates slot card to "In Filaments"
        page.locator('.pr-save-fil[data-save-unit="0"][data-save-tray="0"]').click()
        page.locator(".pr-cat-match", has_text="Bambu Lab").wait_for(state="visible", timeout=5_000)

        # Incremental SSE progress update propagates live
        app.state.printer.ingest_message({"print": {"mc_percent": 75, "mc_remaining_time": 45}}, connected=True)
        page.locator(".pr-pct", has_text="75%").wait_for(state="visible", timeout=5_000)
        assert "75%" in page.locator("#printer-pill").inner_text()

        assert console_errors == [], f"Console errors: {console_errors}"
        assert page_errors == [], f"Page errors: {page_errors}"
    finally:
        page.close()


@pytest.mark.parametrize("width", [1280, 390])
def test_filaments_list_shows_what_is_loaded_and_follows_the_printer(browser_context, studio_server, width):
    """Loaded spools lead the list with their slot, at laptop and phone width, and update without a reload."""
    base_url, app, _ = studio_server

    def load(*colors: str) -> None:
        trays = [{"id": str(n), "tray_type": "PLA", "tray_color": f"{c}FF"} for n, c in enumerate(colors)]
        trays += [{"id": str(n)} for n in range(len(colors), 4)]
        ht = {"id": "128", "tray": [{"id": "0", "tray_type": "PETG", "tray_sub_brands": "PETG HF", "tray_color": "123456FF"}]}
        report = {"print": {"ams": {"ams": [{"id": "0", "tray": trays}, ht]}}}
        app.state.printer.ingest_message(report, connected=True)

    dual = {"extruder": {"info": [{"id": 0, "temp": 30}, {"id": 1, "temp": 30}]}}
    app.state.printer.ingest_message({"print": {"device": dual}}, connected=True)
    ids = [
        app.state.filaments.create({"material": "PLA", "color_name": name, "color_hex": hx})["id"]
        for name, hx in (("Aqua Test", "#00A0A1"), ("Spare Test", "#0A0B0C"), ("Zinc Test", "#70707A"))
    ]
    app.state.filaments.update(ids[0], {"spools": 0})  # loaded beats out of stock, so Aqua still shows
    page = browser_context.new_page()
    page.set_viewport_size({"width": width, "height": 800})
    titles = page.locator(".fil-card h3")
    try:
        load("70707A", "00A0A1")
        page.goto(f"{base_url}/#/filaments?v=cards", wait_until="domcontentloaded")
        page.locator(".fil-slot").first.wait_for(state="visible", timeout=10_000)
        # Slot order beats list order, and a loaded spool missing from the catalog still shows up
        assert titles.all_inner_texts()[:3] == ["Zinc Test", "Aqua Test", "PETG HF"]
        assert page.locator(".fil-slot").all_inner_texts() == ["AMS A1", "AMS A2", "AMS HT 1 · 2nd nozzle"]
        total = titles.count()

        page.locator("#fil-loaded").click()
        assert titles.count() == 3 < total
        assert "l=1" in page.url
        assert "Save it from the Printer tab" in page.locator(".fil-card").nth(2).inner_text()
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")

        # The color wall marks the same spools
        page.locator('#fil-view button[data-view="wall"]').click()
        assert page.locator(".fw-tile.loaded").count() == page.locator(".fw-tile").count() == 3
        assert "AMS A1" in page.locator(".fw-tile", has_text="Zinc Test").inner_text()
        assert page.locator("a.fw-tile").get_attribute("href") == "#/printer"
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        page.locator('#fil-view button[data-view="cards"]').click()

        load("00A0A1")
        page.locator(".fil-card", has_text="Zinc Test").wait_for(state="detached", timeout=5_000)
        assert titles.all_inner_texts() == ["Aqua Test", "PETG HF"]
        assert page.locator(".fil-slot").first.inner_text() == "AMS A1"
    finally:
        page.close()
        for item_id in ids:
            app.state.filaments.delete(item_id)


def test_draft_previews_upload_view_3d_and_delete(browser_context, studio_server):
    """Browser E2E for draft previews: upload zip, see Draft Previews section + project DRAFT badge,
    open #/preview/<slug> with full 3D playback & drag-to-fit BVH clash, and delete from UI."""
    base_url, _app, bundle_dir = studio_server

    # Ensure meta.json is included alongside exported bundle files when zipping
    meta_path = bundle_dir / "meta.json"
    if not meta_path.exists():
        cat = httpx.get(f"{base_url}/api/catalog", timeout=5.0).json()
        meta_path.write_text(json.dumps(cat["models"][0]), encoding="utf-8")

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for file_path in sorted(bundle_dir.iterdir()):
            if file_path.is_file():
                zf.write(file_path, arcname=file_path.name)

    resp = httpx.post(
        f"{base_url}/api/previews/e2e-draft",
        files={"bundle": ("e2e-draft.zip", buf.getvalue(), "application/zip")},
        data={
            "title": "Mini Assembly Draft",
            "project": "Mini Project",
            "branch": "feat/e2e-draft",
            "pr": "56",
            "notes": "Verify lid travel and BVH clash in draft preview.",
        },
        timeout=10.0,
    )
    assert resp.status_code == 201, resp.text

    page = browser_context.new_page()
    console_errors: list[str] = []
    page_errors: list[str] = []
    page.on("console", lambda msg: console_errors.append(msg.text) if msg.type == "error" else None)
    page.on("pageerror", lambda err: page_errors.append(str(err)))

    try:
        # 1. Projects (catalog home) shows Draft Previews section + DRAFT badge on matching project
        page.goto(f"{base_url}/#/", wait_until="domcontentloaded")
        page.locator("#draft-previews .draft-card").first.wait_for(state="visible", timeout=10_000)
        card = page.locator('.draft-card[data-draft-slug="e2e-draft"]')
        assert "Mini Assembly Draft" in card.inner_text()
        assert "DRAFT" in card.inner_text()
        assert "feat/e2e-draft" in card.inner_text()
        assert "PR #56" in card.inner_text()

        # Matching project card displays DRAFT pill and a draft tile
        proj_card = page.locator(".project", has_text="Mini Project")
        assert proj_card.locator(".pill.draft").count() == 1
        assert proj_card.locator("a.tile.is-draft").count() == 1

        # 2. Models view also shows the Draft Previews section
        page.goto(f"{base_url}/#/models", wait_until="domcontentloaded")
        page.locator('#draft-previews .draft-card[data-draft-slug="e2e-draft"]').wait_for(
            state="visible", timeout=10_000
        )

        # 3. Click through to #/preview/e2e-draft and verify full 3D viewer features
        page.locator('.draft-card[data-draft-slug="e2e-draft"] .draft-card-link').click()
        page.wait_for_url("**/preview/e2e-draft", timeout=10_000)
        page.locator("#loading").wait_for(state="detached", timeout=25_000)
        page.locator("#asm-bar").wait_for(state="visible", timeout=10_000)
        page.wait_for_function("() => Boolean(window.__studioViewer)", timeout=10_000)

        assert "Mini Assembly Draft" in page.locator(".side h1").inner_text()
        assert page.locator(".side .pill.draft").inner_text().strip() == "DRAFT"
        assert "feat/e2e-draft" in page.locator(".preview-meta-line").inner_text()
        assert "Verify lid travel" in page.locator(".preview-notes").inner_text()

        # Assembly scrubber works against /preview-bundle/e2e-draft/assembly.json
        _set_range(page, "#asm-scrub", 0.0)
        st0 = _viewer_state(page)
        assert st0["parts"]["top_lid"]["position"] == pytest.approx([0.0, 0.0, 25.0], abs=1e-3)

        # Drag-to-fit BVH clash highlighting works identically on draft previews
        page.locator("#asm-drag").click()
        page.locator("#drag-bar").wait_for(state="visible", timeout=5_000)
        _set_range(page, "#drag-slider", 1.10)
        assert (page.locator("#drag-hit").text_content() or "").strip().startswith("Clash ·")
        st_clash = _viewer_state(page)
        assert set(st_clash["collidingParts"]) == {"top_lid", "base_unit"}
        assert all(h == RED_CLASH_HEX for h in st_clash["parts"]["top_lid"]["emissiveHex"])

        # Non-blank WebGL render
        img = _decode_png_data_url(page.evaluate("() => window.__studioViewer.capturePngDataUrl()"))
        assert int(np.count_nonzero(img[:, :, 3] > 0)) > 500

        # 4. Return to catalog home and delete the draft preview with one click
        page.goto(f"{base_url}/#/", wait_until="domcontentloaded")
        page.locator('.draft-del[data-del-preview="e2e-draft"]').wait_for(state="visible", timeout=10_000)
        page.locator('.draft-del[data-del-preview="e2e-draft"]').click()
        page.locator('.draft-card[data-draft-slug="e2e-draft"]').wait_for(state="detached", timeout=5_000)
        assert httpx.get(f"{base_url}/api/previews", timeout=5.0).json() == {"previews": []}
        assert httpx.get(f"{base_url}/api/previews/e2e-draft", timeout=5.0).status_code == 404

        assert console_errors == [], f"Console errors: {console_errors}"
        assert page_errors == [], f"Page errors: {page_errors}"
    finally:
        page.close()
        httpx.delete(f"{base_url}/api/previews/e2e-draft", timeout=5.0)


@pytest.mark.parametrize("width", [1280, 390])
def test_print_queue_add_reorder_edit_and_undo(browser_context, studio_server, width):
    """Browser E2E for the Queue tab, at laptop and phone width."""
    base_url, app, _ = studio_server
    fils = [
        app.state.filaments.create({"material": "PLA", "color_name": name, "color_hex": hx})["id"]
        for name, hx in (("Queue Red", "#C01010"), ("Queue White", "#FFFFFF"))
    ]
    page = browser_context.new_page()
    page.set_viewport_size({"width": width, "height": 800})
    errors: list[str] = []
    page.on("pageerror", lambda err: errors.append(str(err)))
    titles = page.locator(".q-row h3")

    def stored() -> list[str]:
        return [i["title"] for i in app.state.queue.items()]

    def wait_stored(expected: list[str]) -> None:
        deadline = time.monotonic() + 5
        while stored() != expected and time.monotonic() < deadline:
            page.wait_for_timeout(25)
        assert stored() == expected

    try:
        # From a model page: the form opens with the model filled in
        page.goto(f"{base_url}/#/m/mini_assembly", wait_until="domcontentloaded")
        page.get_by_role("link", name="Add to queue").click()
        page.locator("#q-dialog").wait_for(state="visible", timeout=10_000)
        assert page.input_value("#q-title") == "mini assembly"
        page.fill("#q-note", "Waiting for parts")
        page.get_by_role("button", name="Queue Red PLA").click()
        page.get_by_role("button", name="Queue White PLA").click()
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        page.locator("#q-dialog [type=submit]").click()
        page.locator(".q-row").wait_for(state="visible", timeout=5_000)
        assert page.url.endswith("#/queue")
        row = page.locator(".q-row").first.inner_text()
        assert "Waiting for parts" in row and "Queue Red PLA" in row and "2nd nozzle" in row
        assert [f["nozzle"] for f in app.state.queue.items()[0]["filaments"]] == ["main", "second"]

        # Freeform jobs
        for name in ("Benchy", "Hooks"):
            page.locator("#q-add").click()
            page.fill("#q-title", name)
            page.locator("#q-dialog [type=submit]").click()
            page.locator(".q-row", has_text=name).wait_for(state="visible", timeout=5_000)

        # Drag the last one above the first, then nudge it down with the keyboard
        grip = page.locator(".q-row", has_text="Hooks").locator(".q-grip").bounding_box()
        top = page.locator(".q-row").first.bounding_box()
        page.mouse.move(grip["x"] + 10, grip["y"] + 10)
        page.mouse.down()
        page.mouse.move(grip["x"] + 10, top["y"] + 40, steps=8)
        page.mouse.move(grip["x"] + 10, top["y"] + 2, steps=4)
        page.mouse.up()
        assert titles.all_inner_texts() == ["Hooks", "mini assembly", "Benchy"]
        wait_stored(["Hooks", "mini assembly", "Benchy"])
        page.locator(".q-row", has_text="Hooks").locator(".q-grip").focus()
        page.keyboard.press("ArrowDown")
        page.keyboard.press("ArrowDown")  # focus stays on the grip
        assert titles.all_inner_texts() == ["mini assembly", "Benchy", "Hooks"]
        wait_stored(["mini assembly", "Benchy", "Hooks"])

        # Edit, then remove and undo: it comes back in the same place
        page.get_by_role("button", name="Edit Benchy").click()
        page.fill("#q-title", "Benchy again")
        page.locator("#q-dialog [type=submit]").click()
        page.get_by_role("button", name="Remove Benchy again").click()
        page.locator(".q-row", has_text="Benchy").wait_for(state="detached", timeout=5_000)
        page.get_by_role("button", name="Undo").click()
        page.locator(".q-row", has_text="Benchy again").wait_for(state="visible", timeout=5_000)
        wait_stored(["mini assembly", "Benchy again", "Hooks"])

        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        # Fonts differ by device, so the tabs must also fit when their text is much wider
        page.add_style_tag(content=".top nav a { letter-spacing: 2px; }")
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        assert errors == []
    finally:
        page.close()
        for item in app.state.queue.items():
            app.state.queue.delete(item["id"])
        for item_id in fils:
            app.state.filaments.delete(item_id)
