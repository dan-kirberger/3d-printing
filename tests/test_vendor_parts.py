"""Unit tests for the verified vendor hardware registry and STEP fetcher."""

from __future__ import annotations

import hashlib
import io
import json
import math
import zipfile
from pathlib import Path
from typing import Any
from unittest.mock import patch

import pytest

from models.lib.vendor_parts import (
    PortMeta,
    build_proxy_solid,
    compute_port_world_pose,
    get_vendor_part,
    load_vendor_registry,
)
from tools import fetch_cad_part

STARTER_PART_IDS = (
    "adafruit_5768",
    "adafruit_938",
    "adafruit_5880",
    "adafruit_4980",
    "waveshare_rp2040_zero",
)


class _FakeHTTPResponse:
    """Minimal context-manager mock for `urllib.request.urlopen`."""

    def __init__(self, payload: bytes) -> None:
        self._payload = payload

    def read(self) -> bytes:
        return self._payload

    def __enter__(self) -> _FakeHTTPResponse:
        return self

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> bool:
        return False


def _write_temp_registry(tmp_path: Path, part_id: str, step_url: str, sha256: str | None) -> Path:
    reg_path = tmp_path / "vendor_parts.json"
    reg_path.write_text(
        json.dumps(
            {
                "schema_version": 1,
                "parts": [
                    {
                        "id": part_id,
                        "name": "Test Board",
                        "vendor": "TestVendor",
                        "product_url": "https://example.com/product",
                        "step_url": step_url,
                        "step_sha256": sha256,
                        "pcb_size_mm": [20.0, 15.0, 1.6],
                        "total_height_mm": 5.0,
                        "origin_convention": "pcb_center_bottom_z0",
                        "mounting_holes": [],
                        "viewport": None,
                        "actuation_datums": None,
                        "ports": {
                            "usb_c": {
                                "connector_type": "USB-C",
                                "origin": [-10.0, 0.0, 2.5],
                                "exit_dir": [-1.0, 0.0, 0.0],
                                "plug_keepout_box": [12.0, 7.0, 20.0],
                            }
                        },
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    return reg_path


def test_registry_loads_all_starter_parts() -> None:
    registry = load_vendor_registry()
    for part_id in STARTER_PART_IDS:
        assert part_id in registry
        meta = get_vendor_part(part_id)
        assert meta.id == part_id
        assert meta.name
        assert meta.vendor
        assert meta.product_url.startswith("https://")
        assert meta.step_url.startswith("https://")
        assert meta.origin_convention == "pcb_center_bottom_z0"
        if meta.step_sha256 is not None:
            assert len(meta.step_sha256) == 64
            int(meta.step_sha256, 16)

    with pytest.raises(KeyError, match="Unknown vendor part"):
        get_vendor_part("nonexistent_board_9999")


@pytest.mark.parametrize("part_id", STARTER_PART_IDS)
def test_registry_geometric_sanity(part_id: str) -> None:
    meta = get_vendor_part(part_id)
    pcb_x, pcb_y, pcb_z = meta.pcb_size_mm

    assert pcb_x > 0.0
    assert pcb_y > 0.0
    assert pcb_z > 0.0
    assert meta.total_height_mm >= pcb_z

    # Every mounting hole (including its radius) must lie strictly inside PCB bounds
    half_x = pcb_x / 2.0
    half_y = pcb_y / 2.0
    for hole in meta.mounting_holes:
        assert hole.diameter_mm > 0.0
        r = hole.diameter_mm / 2.0
        assert abs(hole.x) + r < half_x, f"{part_id} hole x={hole.x} exceeds PCB half_x={half_x}"
        assert abs(hole.y) + r < half_y, f"{part_id} hole y={hole.y} exceeds PCB half_y={half_y}"

    # Every port must have a unit-length exit_dir and strictly positive keep-out dimensions
    assert len(meta.ports) >= 1
    for port_name, port in meta.ports.items():
        assert port.name == port_name
        assert port.connector_type
        dx, dy, dz = port.exit_dir
        norm = math.sqrt(dx * dx + dy * dy + dz * dz)
        assert norm == pytest.approx(1.0, abs=1e-6)
        w, h, d = port.plug_keepout_box
        assert w > 0.0 and h > 0.0 and d > 0.0

    if meta.viewport is not None:
        vp = meta.viewport
        assert vp.size_xy[0] > 0.0 and vp.size_xy[1] > 0.0
        assert abs(vp.center_xy[0]) + vp.size_xy[0] / 2.0 <= half_x
        assert abs(vp.center_xy[1]) + vp.size_xy[1] / 2.0 <= half_y


def test_adafruit_938_stemma_qt_revision_exact_geometry() -> None:
    oled = get_vendor_part("adafruit_938")
    # Verified STEMMA QT revision: 35.56 x 33.02 mm (~35.6 x 33.0 mm)
    assert oled.pcb_size_mm[0] == pytest.approx(35.6, abs=0.05)
    assert oled.pcb_size_mm[1] == pytest.approx(33.0, abs=0.05)
    assert len(oled.mounting_holes) == 4

    xs = sorted({round(h.x, 2) for h in oled.mounting_holes})
    ys = sorted({round(h.y, 2) for h in oled.mounting_holes})
    assert len(xs) == 2 and len(ys) == 2
    assert (xs[1] - xs[0]) == pytest.approx(30.48, abs=0.02)
    assert (ys[1] - ys[0]) == pytest.approx(27.94, abs=0.02)

    assert oled.viewport is not None
    assert oled.viewport.size_xy[0] == pytest.approx(29.42, abs=0.1)
    assert oled.viewport.size_xy[1] == pytest.approx(14.7, abs=0.1)
    assert oled.ports["stemma_left"].exit_dir == pytest.approx((-1.0, 0.0, 0.0))
    assert oled.ports["stemma_right"].exit_dir == pytest.approx((1.0, 0.0, 0.0))


def test_starter_part_actuation_and_port_datums() -> None:
    feather = get_vendor_part("adafruit_5768")
    assert feather.pcb_size_mm[:2] == pytest.approx((50.8, 22.86), abs=0.05)
    assert feather.ports["usb_c"].exit_dir == pytest.approx((-1.0, 0.0, 0.0))
    assert {"usb_c", "stemma", "jst_ph_battery", "screw_terminal"}.issubset(feather.ports)

    enc = get_vendor_part("adafruit_5880")
    assert enc.pcb_size_mm[:2] == pytest.approx((25.4, 25.4), abs=0.05)
    assert enc.actuation_datums is not None
    assert enc.actuation_datums["shaft_diameter_mm"] == pytest.approx(6.0)
    assert enc.actuation_datums["shaft_protrusion_mm"] == pytest.approx(12.0)
    assert enc.actuation_datums["bushing_diameter_mm"] == pytest.approx(7.0)
    assert enc.actuation_datums["click_travel_mm"] == pytest.approx(1.5)
    assert {"stemma_left", "stemma_right"}.issubset(enc.ports)

    neokey = get_vendor_part("adafruit_4980")
    assert neokey.pcb_size_mm[:2] == pytest.approx((76.2, 21.59), abs=0.05)
    assert neokey.actuation_datums is not None
    centers = neokey.actuation_datums["switch_centers_xy"]
    assert len(centers) == 4
    pitches = [centers[i + 1][0] - centers[i][0] for i in range(3)]
    assert all(p == pytest.approx(19.05, abs=0.01) for p in pitches)

    zero = get_vendor_part("waveshare_rp2040_zero")
    assert zero.pcb_size_mm[:2] == pytest.approx((18.0, 23.5), abs=0.05)
    assert zero.ports["usb_c"].exit_dir == pytest.approx((0.0, -1.0, 0.0))


@pytest.mark.parametrize("part_id", STARTER_PART_IDS)
def test_build_proxy_solid_matches_bounds_and_is_watertight(part_id: str) -> None:
    meta = get_vendor_part(part_id)
    solid = build_proxy_solid(part_id)

    assert solid.is_valid
    assert solid.is_manifold
    assert len(solid.solids()) == 1
    assert solid.volume > 0.0
    # Verify every shell is manifold (watertight B-rep solid)
    assert all(shell.is_manifold for shell in solid.shells())

    bb = solid.bounding_box()
    assert bb.size.X == pytest.approx(meta.pcb_size_mm[0], abs=0.05)
    assert bb.size.Y == pytest.approx(meta.pcb_size_mm[1], abs=0.05)
    assert bb.size.Z == pytest.approx(meta.total_height_mm, abs=0.05)
    assert bb.min.Z == pytest.approx(0.0, abs=1e-4)
    assert (bb.min.X + bb.max.X) / 2.0 == pytest.approx(0.0, abs=1e-4)
    assert (bb.min.Y + bb.max.Y) / 2.0 == pytest.approx(0.0, abs=1e-4)


def test_compute_port_world_pose_translations_and_rotations() -> None:
    port = PortMeta(
        name="stemma_right",
        connector_type="STEMMA_QT",
        origin=(10.0, 2.0, 3.0),
        exit_dir=(1.0, 0.0, 0.0),
        plug_keepout_box=(7.0, 4.5, 12.0),
    )

    # Pure translation
    origin, direction = compute_port_world_pose(port, (100.0, -20.0, 5.0), (0.0, 0.0, 0.0))
    assert origin == pytest.approx((110.0, -18.0, 8.0), abs=1e-6)
    assert direction == pytest.approx((1.0, 0.0, 0.0), abs=1e-6)

    # +90 deg Z rotation: (x, y) -> (-y, x)
    origin, direction = compute_port_world_pose(port, (50.0, 10.0, 0.0), (0.0, 0.0, 90.0))
    assert origin == pytest.approx((48.0, 20.0, 3.0), abs=1e-6)
    assert direction == pytest.approx((0.0, 1.0, 0.0), abs=1e-6)

    # 180 deg Z rotation: (x, y) -> (-x, -y)
    origin, direction = compute_port_world_pose(port, (0.0, 0.0, 0.0), (0.0, 0.0, 180.0))
    assert origin == pytest.approx((-10.0, -2.0, 3.0), abs=1e-6)
    assert direction == pytest.approx((-1.0, 0.0, 0.0), abs=1e-6)

    # Compound 3D rotation matches build123d.Location exactly
    from build123d import Location, Vector

    loc = Location((12.5, -4.0, 7.25), (30.0, 45.0, 60.0))
    expected_pos = (loc * Location(Vector(*port.origin))).position
    origin_3d, dir_3d = compute_port_world_pose(port, (12.5, -4.0, 7.25), (30.0, 45.0, 60.0))
    assert origin_3d == pytest.approx((expected_pos.X, expected_pos.Y, expected_pos.Z), abs=1e-6)
    assert math.sqrt(sum(c * c for c in dir_3d)) == pytest.approx(1.0, abs=1e-6)


def test_fetch_vendor_step_cache_hit_force_and_sha_mismatch(tmp_path: Path) -> None:
    payload = b"ISO-10303-21;\nHEADER;\nENDSEC;\nDATA;\nENDSEC;\nEND-ISO-10303-21;\n"
    expected_sha = hashlib.sha256(payload).hexdigest()
    reg_path = _write_temp_registry(
        tmp_path,
        part_id="mock_board",
        step_url="https://example.com/mock_board.step",
        sha256=expected_sha,
    )
    cache_dir = tmp_path / "cache"

    # 1) Initial download populates cache
    with patch("tools.fetch_cad_part.urllib.request.urlopen") as mock_open:
        mock_open.return_value = _FakeHTTPResponse(payload)
        out_path = fetch_cad_part.fetch_vendor_step(
            "mock_board", cache_dir=cache_dir, registry_path=reg_path
        )
        assert mock_open.call_count == 1
        assert out_path == cache_dir / "mock_board.step"
        assert out_path.read_bytes() == payload

    # 2) Cache hit skips network completely
    with patch("tools.fetch_cad_part.urllib.request.urlopen") as mock_open:
        out_path_cached = fetch_cad_part.fetch_vendor_step(
            "mock_board", cache_dir=cache_dir, registry_path=reg_path
        )
        assert mock_open.call_count == 0
        assert out_path_cached == out_path

    # 3) force=True re-downloads even when cached
    with patch("tools.fetch_cad_part.urllib.request.urlopen") as mock_open:
        mock_open.return_value = _FakeHTTPResponse(payload)
        fetch_cad_part.fetch_vendor_step(
            "mock_board", cache_dir=cache_dir, force=True, registry_path=reg_path
        )
        assert mock_open.call_count == 1

    # 4) SHA-256 mismatch raises ValueError and leaves no corrupt file behind
    corrupt_cache = tmp_path / "corrupt_cache"
    with patch("tools.fetch_cad_part.urllib.request.urlopen") as mock_open:
        mock_open.return_value = _FakeHTTPResponse(b"CORRUPTED STEP DATA")
        with pytest.raises(ValueError, match="SHA-256 mismatch"):
            fetch_cad_part.fetch_vendor_step(
                "mock_board", cache_dir=corrupt_cache, registry_path=reg_path
            )
    assert not (corrupt_cache / "mock_board.step").exists()
    assert list(corrupt_cache.glob("*.tmp")) == []


def test_fetch_vendor_step_extracts_zip_payload(tmp_path: Path) -> None:
    step_payload = b"ISO-10303-21;\n/* zipped step */\nEND-ISO-10303-21;\n"
    expected_sha = hashlib.sha256(step_payload).hexdigest()

    zip_buf = io.BytesIO()
    with zipfile.ZipFile(zip_buf, "w") as zf:
        zf.writestr("RP2040_Zero.stp", step_payload)
    zip_bytes = zip_buf.getvalue()

    reg_path = _write_temp_registry(
        tmp_path,
        part_id="mock_zip_board",
        step_url="https://example.com/RP2040_Zero_stp.zip",
        sha256=expected_sha,
    )
    cache_dir = tmp_path / "zip_cache"

    with patch("tools.fetch_cad_part.urllib.request.urlopen") as mock_open:
        mock_open.return_value = _FakeHTTPResponse(zip_bytes)
        out_path = fetch_cad_part.fetch_vendor_step(
            "mock_zip_board", cache_dir=cache_dir, registry_path=reg_path
        )

    assert out_path.read_bytes() == step_payload
    assert fetch_cad_part.compute_sha256(out_path) == expected_sha


def test_load_vendor_part_proxy_fallback_and_strict_mode(tmp_path: Path) -> None:
    empty_cache = tmp_path / "empty_cache"

    shape, meta = fetch_cad_part.load_vendor_part(
        "adafruit_938", allow_proxy=True, cache_dir=empty_cache
    )
    assert meta.id == "adafruit_938"
    assert shape.is_valid
    assert shape.bounding_box().size.X == pytest.approx(meta.pcb_size_mm[0], abs=0.05)

    with pytest.raises(FileNotFoundError, match="Cached STEP"):
        fetch_cad_part.load_vendor_part(
            "adafruit_938", allow_proxy=False, cache_dir=empty_cache
        )


def test_cli_list_and_info_smoke(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    rc_list = fetch_cad_part.main(["--list", "--cache-dir", str(tmp_path)])
    assert rc_list == 0
    out_list = capsys.readouterr().out
    for part_id in STARTER_PART_IDS:
        assert part_id in out_list

    rc_info = fetch_cad_part.main(["--info", "adafruit_938", "--cache-dir", str(tmp_path)])
    assert rc_info == 0
    out_info = capsys.readouterr().out
    assert "adafruit_938" in out_info
    assert "stemma_left" in out_info
    assert "stemma_right" in out_info
    assert "35.56" in out_info

    rc_missing = fetch_cad_part.main(["--info", "does_not_exist", "--cache-dir", str(tmp_path)])
    assert rc_missing != 0


@pytest.mark.network
@pytest.mark.parametrize("part_id", STARTER_PART_IDS)
def test_live_fetch_and_step_bounding_box_match(part_id: str, tmp_path: Path) -> None:
    """Optional network test verifying live vendor STEP download + bounding-box parity."""
    step_path = fetch_cad_part.fetch_vendor_step(part_id, cache_dir=tmp_path)
    assert step_path.is_file()

    shape, meta = fetch_cad_part.load_vendor_part(
        part_id, allow_proxy=False, cache_dir=tmp_path
    )
    bb = shape.bounding_box()
    # Allow up to 2.0 mm overhang for board-edge connectors (e.g. USB-C shell protrusion)
    assert bb.size.X == pytest.approx(meta.pcb_size_mm[0], abs=2.0)
    assert bb.size.Y == pytest.approx(meta.pcb_size_mm[1], abs=2.0)
    assert bb.size.Z == pytest.approx(meta.total_height_mm, abs=1.0)
