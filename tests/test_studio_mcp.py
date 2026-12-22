"""Tests for Studio's Streamable HTTP MCP endpoint (/mcp)."""

from __future__ import annotations

import base64
import json
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient
from PIL import Image

from studio.app import create_app
from studio.config import Settings

REPO = Path(__file__).resolve().parent.parent

EXPECTED_TOOLS = {
    "list_models",
    "get_model_meta",
    "list_filaments",
    "get_printer_status",
    "list_library",
    "read_library_file",
    "list_previews",
    "delete_preview",
}


def _make_app(tmp_path: Path, *, with_library: bool = True):
    lib = tmp_path / "library"
    if with_library:
        lib.mkdir(exist_ok=True)
    settings = Settings(
        repo=REPO,
        data=tmp_path / "data",
        library=lib if with_library else None,
        git_url=None,
        git_branch="main",
        poll_minutes=0,
        build_on_start=False,
        python="python",
        version="test-mcp",
        commit="abc1234",
        printer_name="Demo X2D",
    )
    return create_app(settings, background=False)


def _rpc(client: TestClient, method: str, params: dict[str, Any] | None = None, req_id: Any = 1):
    payload: dict[str, Any] = {"jsonrpc": "2.0", "method": method}
    if req_id is not None:
        payload["id"] = req_id
    if params is not None:
        payload["params"] = params
    return client.post("/mcp", json=payload)


def _call_tool(client: TestClient, name: str, arguments: dict[str, Any] | None = None, req_id: int = 1):
    resp = _rpc(client, "tools/call", {"name": name, "arguments": arguments or {}}, req_id=req_id)
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["jsonrpc"] == "2.0"
    assert body["id"] == req_id
    assert "result" in body, body
    return body["result"]


def _tool_json(client: TestClient, name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    res = _call_tool(client, name, arguments)
    assert res["isError"] is False, res
    return json.loads(res["content"][0]["text"])


def _seed_catalog(tmp_path: Path) -> None:
    out = tmp_path / "data" / "out"
    asm_dir = out / "models" / "demo_box_assembly" / "deadbeef"
    asm_dir.mkdir(parents=True)
    (asm_dir / "assembly.json").write_text(
        json.dumps(
            {
                "version": 1,
                "parts": {"base": {"steps": []}, "lid": {"steps": [{"delta": [0, 0, -20]}]}},
                "phases": [
                    {
                        "label": "Snap lid onto base",
                        "carrier_ids": ["lid"],
                        "part_ids": ["lid"],
                        "expect_detent": True,
                    }
                ],
                "cables": [{"name": "usb_lead"}],
            }
        ),
        encoding="utf-8",
    )

    catalog = {
        "version": 4,
        "commit": "abc1234",
        "built_at": "2026-12-22T12:00:00+00:00",
        "projects": [
            {
                "id": "demo-project",
                "title": "Demo Project",
                "status": "in_progress",
                "section": "In Progress",
                "models": ["demo_clip", "demo_box_assembly"],
                "docs": ["docs/projects/demo.md"],
                "next_step": "Print v2 lid.",
            },
            {
                "id": "other-project",
                "title": "Other Project",
                "status": "done",
                "section": "Completed",
                "models": ["demo_bracket"],
                "docs": [],
                "next_step": None,
            },
        ],
        "models": [
            {
                "name": "demo_clip",
                "path": "models/demo_clip.py",
                "summary": "Parametric desk clip.",
                "is_assembly": False,
                "status": "PASS",
                "errors": [],
                "warnings": [],
                "metrics": {
                    "extents_mm": {"x": 40.0, "y": 25.0, "z": 18.0},
                    "est_pla_grams_typical": 12.5,
                    "fits_x2d_single_nozzle": True,
                    "fits_x2d_dual_nozzle": True,
                    "is_watertight": True,
                },
                "parts": [{"name": "demo_clip", "nodes": ["p0_m0"], "kind": "printed"}],
                "simulation": None,
                "files": {"glb": "model.glb", "step": "demo_clip.step"},
                "base": "models/demo_clip/11111111/",
            },
            {
                "name": "demo_box_assembly",
                "path": "models/demo_box_assembly.py",
                "summary": "Two-part electronics enclosure assembly.",
                "is_assembly": True,
                "status": "WARN",
                "errors": [],
                "warnings": ["Tight cable clearance near port."],
                "metrics": {
                    "extents_mm": {"x": 120.0, "y": 80.0, "z": 45.0},
                    "est_pla_grams_typical": 95.0,
                    "fits_x2d_single_nozzle": True,
                    "fits_x2d_dual_nozzle": True,
                    "is_watertight": True,
                },
                "parts": [
                    {"name": "base", "nodes": ["p0_m0"], "kind": "printed"},
                    {"name": "lid", "nodes": ["p1_m0"], "kind": "printed"},
                ],
                "simulation": {"passed": 12, "warned": 1, "failed": 0},
                "files": {"glb": "model.glb", "assembly": "assembly.json", "step": "demo_box_assembly.step"},
                "base": "models/demo_box_assembly/deadbeef/",
            },
            {
                "name": "demo_bracket",
                "path": "models/demo_bracket.py",
                "summary": "Oversized wall bracket.",
                "is_assembly": False,
                "status": "FAIL",
                "errors": ["Exceeds X2D build volume."],
                "warnings": [],
                "metrics": {
                    "extents_mm": {"x": 300.0, "y": 40.0, "z": 30.0},
                    "est_pla_grams_typical": 140.0,
                    "fits_x2d_single_nozzle": False,
                    "fits_x2d_dual_nozzle": False,
                    "is_watertight": True,
                },
                "parts": [{"name": "demo_bracket", "nodes": ["p0_m0"], "kind": "printed"}],
                "simulation": None,
                "files": {"glb": "model.glb"},
                "base": "models/demo_bracket/22222222/",
            },
        ],
    }
    (out / "catalog.json").write_text(json.dumps(catalog), encoding="utf-8")


# ---------------------------------------------------------------------------
# Protocol handshake & JSON-RPC transport
# ---------------------------------------------------------------------------


def test_mcp_initialize_ping_notifications_and_http_methods(tmp_path):
    app = _make_app(tmp_path)
    with TestClient(app) as client:
        # Negotiates supported version
        r = _rpc(client, "initialize", {"protocolVersion": "2025-03-26", "clientInfo": {"name": "pytest"}})
        assert r.status_code == 200
        assert r.headers["cache-control"] == "no-cache"
        result = r.json()["result"]
        assert result["protocolVersion"] == "2025-03-26"
        assert result["serverInfo"] == {"name": "studio", "version": "test-mcp"}
        assert "tools" in result["capabilities"]

        # Falls back cleanly for unsupported client protocol version
        r_fallback = _rpc(client, "initialize", {"protocolVersion": "1999-01-01"}, req_id=2)
        assert r_fallback.json()["result"]["protocolVersion"] == "2025-03-26"

        # Notification returns 202 Accepted with no body
        r_notif = _rpc(client, "notifications/initialized", req_id=None)
        assert r_notif.status_code == 202
        assert r_notif.content == b""

        # Ping
        r_ping = _rpc(client, "ping", req_id="p1")
        assert r_ping.json() == {"jsonrpc": "2.0", "id": "p1", "result": {}}

        # Batch requests & notification-only batch
        r_batch = client.post(
            "/mcp",
            json=[
                {"jsonrpc": "2.0", "method": "notifications/initialized"},
                {"jsonrpc": "2.0", "id": 10, "method": "ping"},
            ],
        )
        assert r_batch.status_code == 200
        assert r_batch.json() == [{"jsonrpc": "2.0", "id": 10, "result": {}}]

        r_batch_notif = client.post(
            "/mcp",
            json=[{"jsonrpc": "2.0", "method": "notifications/cancelled"}],
        )
        assert r_batch_notif.status_code == 202

        # Streamable HTTP GET (405) & DELETE (204)
        r_get = client.get("/mcp")
        assert r_get.status_code == 405
        assert "POST" in r_get.headers["allow"]
        assert client.delete("/mcp").status_code == 204


def test_mcp_protocol_error_handling(tmp_path):
    app = _make_app(tmp_path)
    with TestClient(app) as client:
        # Invalid JSON -> -32700
        r_bad = client.post("/mcp", content=b"{not-json", headers={"Content-Type": "application/json"})
        assert r_bad.status_code == 400
        assert r_bad.json()["error"]["code"] == -32700

        # Empty batch -> -32600
        assert client.post("/mcp", json=[]).json()["error"]["code"] == -32600

        # Unknown method -> -32601
        assert _rpc(client, "unknown/method").json()["error"]["code"] == -32601

        # Unknown tool -> -32602
        assert _rpc(client, "tools/call", {"name": "no_such_tool"}).json()["error"]["code"] == -32602

        # Invalid arguments type -> -32602
        assert _rpc(client, "tools/call", {"name": "list_models", "arguments": ["bad"]}).json()["error"][
            "code"
        ] == -32602


def test_mcp_tools_list(tmp_path):
    app = _make_app(tmp_path)
    with TestClient(app) as client:
        r = _rpc(client, "tools/list")
        assert r.status_code == 200
        tools = r.json()["result"]["tools"]
        names = {t["name"] for t in tools}
        assert names == EXPECTED_TOOLS
        for tool in tools:
            assert tool["description"]
            assert tool["inputSchema"]["type"] == "object"
            assert "annotations" in tool


# ---------------------------------------------------------------------------
# Catalog & model metadata tools
# ---------------------------------------------------------------------------


def test_mcp_models_tools(tmp_path):
    app = _make_app(tmp_path)
    with TestClient(app) as client:
        # Empty catalog works gracefully
        empty = _tool_json(client, "list_models")
        assert empty["models"] == []
        assert empty["projects"] == []

        _seed_catalog(tmp_path)

        all_data = _tool_json(client, "list_models")
        assert all_data["total_models"] == 3
        assert all_data["returned_models"] == 3
        assert len(all_data["projects"]) == 2

        by_project = _tool_json(client, "list_models", {"project": "demo-project", "include_projects": False})
        assert [m["name"] for m in by_project["models"]] == ["demo_clip", "demo_box_assembly"]
        assert "projects" not in by_project

        by_status = _tool_json(client, "list_models", {"status": "FAIL"})
        assert [m["name"] for m in by_status["models"]] == ["demo_bracket"]

        by_search = _tool_json(client, "list_models", {"search": "enclosure"})
        assert [m["name"] for m in by_search["models"]] == ["demo_box_assembly"]

        # get_model_meta accepts bare stem or models/<stem>.py
        meta = _tool_json(client, "get_model_meta", {"name": "models/demo_box_assembly.py"})
        assert meta["name"] == "demo_box_assembly"
        assert meta["status"] == "WARN"
        assert meta["warnings"] == ["Tight cable clearance near port."]
        assert meta["simulation"] == {"passed": 12, "warned": 1, "failed": 0}
        assert meta["projects"] == ["demo-project"]
        assert meta["download_urls"]["step"] == "/bundle/models/demo_box_assembly/deadbeef/demo_box_assembly.step"
        assert meta["assembly_summary"]["phase_count"] == 1
        assert meta["assembly_summary"]["cable_count"] == 1

        # Missing model -> isError
        err = _call_tool(client, "get_model_meta", {"name": "does_not_exist"})
        assert err["isError"] is True
        assert "not found" in err["content"][0]["text"].lower()


# ---------------------------------------------------------------------------
# Filaments & live printer tools
# ---------------------------------------------------------------------------


def test_mcp_filaments_and_printer_status(tmp_path):
    app = _make_app(tmp_path)
    with TestClient(app) as client:
        # Unconfigured printer returns safe baseline snapshot
        snap0 = _tool_json(client, "get_printer_status")
        assert snap0["configured"] is False
        assert snap0["connected"] is False
        assert snap0["name"] == "Demo X2D"

        # Seed filaments directly via FilamentStore
        pla = app.state.filaments.create(
            {
                "brand": "Bambu Lab",
                "material": "PLA",
                "subtype": "Matte",
                "color_name": "Charcoal",
                "color_hex": "#222222",
                "spools": 2,
                "rfid_uids": ["AABBCCDDEEFF0011"],
            }
        )
        app.state.filaments.create(
            {
                "brand": "Polymaker",
                "material": "PETG",
                "subtype": "Basic",
                "color_name": "Clear",
                "color_hex": "#FFFFFF",
                "spools": 1,
            }
        )
        app.state.filaments.create(
            {
                "brand": "Bambu Lab",
                "material": "PLA",
                "subtype": "Silk",
                "color_name": "Gold",
                "color_hex": "#D4AF37",
                "spools": 0,
            }
        )

        # Ingest synthetic X2D dual-nozzle telemetry
        app.state.printer.ingest_message(
            {
                "print": {
                    "gcode_state": "RUNNING",
                    "stg_cur": 0,
                    "subtask_name": "demo_clip.gcode.3mf",
                    "mc_percent": 42,
                    "mc_remaining_time": 18,
                    "layer_num": 50,
                    "total_layer_num": 120,
                    "bed_temper": 60.0,
                    "bed_target_temper": 60.0,
                    "device": {
                        "extruder": {
                            "state": 16,
                            "info": [
                                {"id": 0, "temp": (0 << 16) | 28, "snow": 255},
                                {"id": 1, "temp": (220 << 16) | 220, "snow": 0},
                            ],
                        }
                    },
                    "ams": {
                        "tray_now": "0",
                        "ams": [
                            {
                                "id": "0",
                                "info": "0100",
                                "humidity": "4",
                                "temp": "24.5",
                                "tray": [
                                    {
                                        "id": "0",
                                        "tray_type": "PLA",
                                        "tray_sub_brands": "PLA Matte",
                                        "tray_color": "222222FF",
                                        "tray_uuid": "AABBCCDDEEFF0011",
                                        "remain": 75,
                                    },
                                    {"id": "1"},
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

        snap = _tool_json(client, "get_printer_status")
        assert snap["connected"] is True
        assert snap["telemetry"]["job"]["name"] == "demo_clip"
        assert snap["telemetry"]["job"]["progress_pct"] == 42
        tray0 = snap["telemetry"]["ams"]["units"][0]["trays"][0]
        assert tray0["catalog_match"]["id"] == pla["id"]
        assert tray0["catalog_match"]["match"] == "rfid"

        # Filter filaments: material + in_stock + loaded + plan
        in_stock_pla = _tool_json(
            client,
            "list_filaments",
            {"material": "PLA", "in_stock_only": True, "include_plan": True},
        )
        assert in_stock_pla["count"] == 1
        assert in_stock_pla["items"][0]["id"] == pla["id"]
        assert in_stock_pla["items"][0]["loaded_slots"] == [{"slot": "A1", "nozzle": "main"}]
        assert "plan" in in_stock_pla
        assert in_stock_pla["plan"]["printer"]["name"] == "Bambu Lab X2D"

        loaded_only = _tool_json(client, "list_filaments", {"loaded_only": True})
        assert [i["id"] for i in loaded_only["items"]] == [pla["id"]]

        by_brand = _tool_json(client, "list_filaments", {"brand": "polymaker"})
        assert [i["material"] for i in by_brand["items"]] == ["PETG"]


# ---------------------------------------------------------------------------
# Library share tools
# ---------------------------------------------------------------------------


def test_mcp_library_tools(tmp_path):
    app = _make_app(tmp_path, with_library=True)
    lib = tmp_path / "library"
    proj = lib / "projects" / "demo-project"
    proj.mkdir(parents=True)
    (proj / ".hidden").write_text("secret", encoding="utf-8")
    (proj / "NOTES.md").write_text("Line 1: 42 mm clearance.\nLine 2: verified.\n", encoding="utf-8")
    (proj / "mesh.stl").write_bytes(b"\x00" * 128)

    img_path = proj / "reference.png"
    Image.new("RGB", (32, 24), color=(10, 120, 200)).save(img_path)

    with TestClient(app) as client:
        root_list = _tool_json(client, "list_library")
        assert [e["name"] for e in root_list["entries"]] == ["projects"]

        proj_list = _tool_json(client, "list_library", {"path": "projects/demo-project"})
        names = [e["name"] for e in proj_list["entries"]]
        assert names == ["mesh.stl", "NOTES.md", "reference.png"]
        notes_entry = next(e for e in proj_list["entries"] if e["name"] == "NOTES.md")
        assert notes_entry["url"] == "/library/projects/demo-project/NOTES.md"

        # Read text file (full + truncated)
        notes = _tool_json(client, "read_library_file", {"path": "projects/demo-project/NOTES.md"})
        assert notes["is_binary"] is False
        assert notes["truncated"] is False
        assert "42 mm clearance" in notes["content"]

        short = _tool_json(
            client,
            "read_library_file",
            {"path": "projects/demo-project/NOTES.md", "max_bytes": 10},
        )
        assert short["truncated"] is True
        assert short["bytes_read"] == 10
        assert short["content"] == "Line 1: 42"

        # Read image metadata only vs with image data block
        img_meta = _tool_json(client, "read_library_file", {"path": "projects/demo-project/reference.png"})
        assert img_meta["kind"] == "image"
        assert img_meta["image"] == {"width": 32, "height": 24, "format": "PNG", "mode": "RGB"}
        assert img_meta["image_included"] is False

        img_res = _call_tool(
            client,
            "read_library_file",
            {"path": "projects/demo-project/reference.png", "include_image_data": True},
        )
        assert img_res["isError"] is False
        assert len(img_res["content"]) == 2
        assert img_res["content"][1]["type"] == "image"
        assert img_res["content"][1]["mimeType"] == "image/png"
        assert base64.b64decode(img_res["content"][1]["data"]) == img_path.read_bytes()

        # Binary STL returns metadata only
        stl_meta = _tool_json(client, "read_library_file", {"path": "projects/demo-project/mesh.stl"})
        assert stl_meta["is_binary"] is True
        assert stl_meta["kind"] == "model"
        assert stl_meta["viewable"] is True

        # Path traversal & invalid paths rejected
        for bad_path in ("../pyproject.toml", "projects/../../etc/passwd"):
            assert _call_tool(client, "list_library", {"path": bad_path})["isError"] is True
            assert _call_tool(client, "read_library_file", {"path": bad_path})["isError"] is True

        # Folder or missing file rejected by read_library_file
        assert _call_tool(client, "read_library_file", {"path": "projects/demo-project"})["isError"] is True
        assert _call_tool(client, "read_library_file", {"path": "projects/missing.md"})["isError"] is True


def test_mcp_library_disabled(tmp_path):
    app = _make_app(tmp_path, with_library=False)
    with TestClient(app) as client:
        res = _call_tool(client, "list_library")
        assert res["isError"] is True
        assert "not configured" in res["content"][0]["text"]


# ---------------------------------------------------------------------------
# Draft previews tools (filesystem fallback + #56 store interop)
# ---------------------------------------------------------------------------


def test_mcp_previews_filesystem_and_delete(tmp_path):
    app = _make_app(tmp_path)
    with TestClient(app) as client:
        # Gracefully returns empty list when previews directory doesn't exist yet
        empty = _tool_json(client, "list_previews")
        assert empty == {"count": 0, "previews": []}

        # Create two synthetic draft previews under STUDIO_DATA/previews/
        previews_root = tmp_path / "data" / "previews"
        p1 = previews_root / "llm-deck-v3-draft"
        p2 = previews_root / "desk-clip-test"
        hidden = previews_root / ".staging-tmp"
        p1.mkdir(parents=True)
        p2.mkdir(parents=True)
        hidden.mkdir(parents=True)

        (p1 / "preview.json").write_text(
            json.dumps(
                {
                    "slug": "llm-deck-v3-draft",
                    "title": "LLM Deck v3 Draft",
                    "project": "llm-deck",
                    "branch": "feat/deck-v3",
                    "pr": 60,
                    "notes": "Testing tighter snap detent",
                    "created_by": "agent",
                    "created_at": "2026-12-22T15:00:00+00:00",
                    "updated_at": "2026-12-22T15:00:00+00:00",
                }
            ),
            encoding="utf-8",
        )
        (p1 / "meta.json").write_text(
            json.dumps(
                {
                    "name": "llm_deck_assembly",
                    "status": "PASS",
                    "is_assembly": True,
                    "warnings": [],
                    "errors": [],
                    "metrics": {"extents_mm": {"x": 110.0, "y": 70.0, "z": 35.0}},
                }
            ),
            encoding="utf-8",
        )
        (p1 / "model.glb").write_bytes(b"glTF")

        (p2 / "preview.json").write_text(
            json.dumps(
                {
                    "slug": "desk-clip-test",
                    "title": "Desk Clip",
                    "project": "desk",
                    "created_at": "2026-12-22T14:00:00+00:00",
                    "updated_at": "2026-12-22T14:00:00+00:00",
                }
            ),
            encoding="utf-8",
        )
        (p2 / "meta.json").write_text(
            json.dumps({"name": "desk_clip", "status": "PASS", "warnings": [], "errors": []}),
            encoding="utf-8",
        )

        listed = _tool_json(client, "list_previews")
        assert listed["count"] == 2
        assert [p["slug"] for p in listed["previews"]] == ["llm-deck-v3-draft", "desk-clip-test"]
        first = listed["previews"][0]
        assert first["viewer_route"] == "#/preview/llm-deck-v3-draft"
        assert first["status"] == "PASS"
        assert first["extents_mm"] == {"x": 110.0, "y": 70.0, "z": 35.0}

        filtered = _tool_json(client, "list_previews", {"project": "llm-deck"})
        assert [p["slug"] for p in filtered["previews"]] == ["llm-deck-v3-draft"]

        # Reject invalid / path-traversal slugs
        for bad_slug in ("../out", "a/b", ".staging-tmp", ""):
            assert _call_tool(client, "delete_preview", {"slug": bad_slug})["isError"] is True

        # Delete an existing preview
        deleted = _tool_json(client, "delete_preview", {"slug": "desk-clip-test"})
        assert deleted == {"deleted": "desk-clip-test", "removed": True}
        assert not p2.exists()
        assert p1.exists()

        # Deleting again fails cleanly
        assert _call_tool(client, "delete_preview", {"slug": "desk-clip-test"})["isError"] is True


def test_mcp_previews_delegates_to_app_state_store_when_present(tmp_path):
    app = _make_app(tmp_path)

    class FakePreviewStore:
        def __init__(self) -> None:
            self.items = [{"slug": "branch-draft", "project": "studio", "title": "Branch Draft"}]

        def list_previews(self) -> list[dict[str, Any]]:
            return list(self.items)

        def delete(self, slug: str) -> bool:
            before = len(self.items)
            self.items = [i for i in self.items if i["slug"] != slug]
            return len(self.items) < before

    app.state.previews = FakePreviewStore()
    with TestClient(app) as client:
        listed = _tool_json(client, "list_previews")
        assert listed["count"] == 1
        assert listed["previews"][0]["slug"] == "branch-draft"

        deleted = _tool_json(client, "delete_preview", {"slug": "branch-draft"})
        assert deleted == {"deleted": "branch-draft", "removed": True}
        assert _tool_json(client, "list_previews")["count"] == 0
