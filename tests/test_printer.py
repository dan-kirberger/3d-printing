"""Unit and API tests for live Bambu Lab MQTT printer telemetry and AMS inventory."""

from __future__ import annotations

import asyncio
import json
from datetime import datetime, timezone
from pathlib import Path

from fastapi.testclient import TestClient

from studio import filaments, printer
from studio.app import create_app
from studio.config import Settings

REPO = Path(__file__).resolve().parent.parent


def _settings(
    tmp_path: Path,
    *,
    host: str = "",
    serial: str = "",
    access_code: str = "",
    name: str = "Bambu Lab X2D",
) -> Settings:
    return Settings(
        repo=REPO,
        data=tmp_path / "data",
        library=None,
        git_url=None,
        git_branch="main",
        poll_minutes=0,
        build_on_start=False,
        python="python",
        version="test",
        commit="",
        printer_host=host,
        printer_serial=serial,
        printer_access_code=access_code,
        printer_name=name,
    )


def _dual_nozzle_payload() -> dict:
    """Realistic Bambu Lab X2D / H2D dual-nozzle MQTT report payload."""
    return {
        "print": {
            "gcode_state": "RUNNING",
            "stg_cur": 0,
            "subtask_name": "llm_deck_body_plate1.gcode.3mf",
            "mc_percent": 64,
            "mc_remaining_time": 72,
            "layer_num": 128,
            "total_layer_num": 200,
            "spd_lvl": 2,
            "spd_mag": 100,
            "wifi_signal": "-49dBm",
            "cooling_fan_speed": "12",
            "big_fan1_speed": "6",
            "big_fan2_speed": "3",
            "bed_temper": 60.2,
            "bed_target_temper": 60.0,
            "device": {
                "extruder": {
                    # active extruder = 1 (left) -> (1 << 4) = 16
                    "state": 16,
                    "info": [
                        {
                            "id": 0,  # Right nozzle: actual 42, target 0
                            "temp": (0 << 16) | 42,
                            "snow": (0 << 8) | 1,  # AMS 0, slot 1 (A2)
                        },
                        {
                            "id": 1,  # Left nozzle: actual 220, target 220
                            "temp": (220 << 16) | 220,
                            "snow": (0 << 8) | 0,  # AMS 0, slot 0 (A1)
                        },
                    ],
                },
                "nozzle": {
                    "info": [
                        {"id": 0, "diameter": 0.4, "type": "hardened_steel"},
                        {"id": 1, "diameter": 0.4, "type": "hardened_steel"},
                    ]
                },
                "ctc": {
                    "info": {
                        "temp": (45 << 16) | 44,  # chamber actual 44, target 45
                    }
                },
            },
            "ams": {
                "tray_now": "0",
                "ams": [
                    {
                        "id": "0",
                        "info": "1103",  # bits 8-11 = extruder 1 (left, main nozzle)
                        "humidity": "5",
                        "humidity_raw": "21",
                        "temp": "26.4",
                        "dry_time": 0,
                        "tray": [
                            {
                                "id": "0",
                                "tray_type": "PLA",
                                "tray_sub_brands": "PLA Matte",
                                "tray_color": "2B2B2BFF",
                                "tray_info_idx": "GFA01",
                                "tray_uuid": "RFID-CHARCOAL-001",
                                "remain": 78,
                                "nozzle_temp_min": "190",
                                "nozzle_temp_max": "230",
                            },
                            {
                                "id": "1",
                                "tray_type": "PETG",
                                "tray_sub_brands": "PETG Translucent",
                                "tray_color": "E6F2FF88",
                                "tray_info_idx": "GFG01",
                                "tray_uuid": "00000000000000000000000000000000",
                                "remain": -1,
                            },
                            {
                                "id": "2",
                                "tray_type": "PLA",
                                "tray_sub_brands": "PLA Silk Dual",
                                "tray_color": "1A4B8CFF",
                                "cols": ["1A4B8CFF", "D4AF37FF"],
                                "remain": 50,
                            },
                            {"id": "3"},  # Empty slot
                        ],
                    },
                    {
                        "id": "128",  # AMS HT (single slot + active drying)
                        "info": "2004",  # bits 8-11 = extruder 0 (right, second nozzle)
                        "humidity": "4",
                        "humidity_raw": "18",
                        "temp": "54.8",
                        "dry_time": 135,
                        "tray": [
                            {
                                "id": "0",
                                "tray_type": "TPU",
                                "tray_sub_brands": "TPU 95A HF",
                                "tray_color": "111111FF",
                                "remain": 92,
                            }
                        ],
                    },
                ],
            },
            "vir_slot": [
                {"id": "254", "tray_type": "ASA", "tray_sub_brands": "ASA", "tray_color": "C0C0C0FF"},
                {"id": "255"},  # Empty right external
            ],
            "hms": [
                {"attr": 0x03000100, "code": 0x00010002},
            ],
        }
    }


def test_parse_dual_nozzle_x2d_report_and_catalog_matching(tmp_path):
    store = filaments.FilamentStore(tmp_path / "data", None)
    charcoal = store.create(
        {
            "brand": "Bambu Lab",
            "material": "PLA",
            "subtype": "Matte",
            "color_name": "Charcoal",
            "color_hex": "#2B2B2B",
            "rfid_uids": ["RFID-CHARCOAL-001"],
            "spools": 2,
        }
    )
    store.create(
        {
            "brand": "Bambu Lab",
            "material": "TPU",
            "subtype": "95A HF",
            "color_name": "Jet Black",
            "color_hex": "#111111",
            "spools": 1,
        }
    )

    now = datetime(2026, 12, 20, 18, 0, 0, tzinfo=timezone.utc)
    parsed = printer.parse_report(
        _dual_nozzle_payload(),
        catalog_items=store.list_payload()["items"],
        now_dt=now,
    )

    job = parsed["job"]
    assert job["state"] == "RUNNING"
    assert job["stage"] == "Printing"
    assert job["name"] == "llm_deck_body_plate1"
    assert job["progress_pct"] == 64
    assert job["remaining_min"] == 72
    assert job["eta"] == "2026-12-20T19:12:00+00:00"
    assert job["layer"] == 128 and job["total_layers"] == 200
    assert job["speed_profile"] == "Standard" and job["speed_pct"] == 100

    temps = parsed["temperatures"]
    assert [e["label"] for e in temps["extruders"]] == ["Left", "Right"]
    left, right = temps["extruders"]
    assert left["temp_c"] == 220.0 and left["target_c"] == 220.0 and left["active"] is True
    assert left["diameter_mm"] == 0.4
    assert right["temp_c"] == 42.0 and right["target_c"] == 0.0 and right["active"] is False
    assert temps["bed_c"] == 60.2 and temps["bed_target_c"] == 60.0
    assert temps["chamber_c"] == 44.0 and temps["chamber_target_c"] == 45.0
    assert parsed["fans"]["part_pct"] == 80
    assert parsed["fans"]["aux_pct"] == 40
    assert parsed["fans"]["chamber_pct"] == 20

    # AMS 1 + AMS HT 1
    units = parsed["ams"]["units"]
    assert [u["name"] for u in units] == ["AMS 1", "AMS HT 1"]
    ams1, ams_ht = units
    assert ams1["humidity_index"] == 5 and ams1["humidity_pct"] == 21 and ams1["humidity_label"] == "Dry"
    assert ams_ht["dry_time_min"] == 135 and ams_ht["unit_type"] == "AMS HT"

    assert (ams1["nozzle"], ams_ht["nozzle"]) == ("main", "second")

    a1, a2, a3, a4 = ams1["trays"]
    assert a1["label"] == "A1" and a1["active"] is True and a1["active_nozzle"] == "left"
    assert a1["catalog_match"]["id"] == charcoal["id"] and a1["catalog_match"]["match"] == "rfid"
    assert a1["remain"] == 78 and a1["is_bambu"] is True

    assert a2["label"] == "A2" and a2["active"] is True and a2["active_nozzle"] == "right"
    assert a2["translucent"] is True and a2["alpha"] == 0x88
    assert a2["remain"] is None  # -1 normalized to None
    assert a2["rfid_uid"] == ""  # all-zeros ignored
    assert a2["is_bambu"] is False  # generic GFG01/GFL99 without RFID UID is not flagged RFID

    assert a3["label"] == "A3" and a3["extra_colors"] == ["#D4AF37"]
    assert a4["label"] == "A4" and a4["empty"] is True

    # AMS HT slot matched by material + hex fallback
    ht_slot = ams_ht["trays"][0]
    assert ht_slot["label"] == "H1-1"
    assert ht_slot["catalog_match"]["color_name"] == "Jet Black"
    assert ht_slot["catalog_match"]["match"] == "color"

    # External vir_slots
    ext = parsed["ams"]["external"]
    assert len(ext) == 2
    assert [t["nozzle"] for t in ext] == ["main", "second"]
    assert ext[0]["label"] == "External (L)" and ext[0]["material"] == "ASA" and ext[0]["empty"] is False
    assert ext[1]["label"] == "External (R)" and ext[1]["empty"] is True

    # HMS alert formatting
    assert parsed["alerts"] == [{"code": "HMS_0300_0100_0001_0002", "attr": 0x03000100, "raw_code": 0x00010002}]


def test_parse_single_nozzle_and_deep_merge_preserves_and_unloads():
    raw: dict = {}
    printer.deep_merge(
        raw,
        {
            "print": {
                "gcode_state": "RUNNING",
                "stg_cur": 1,
                "gcode_file": "/data/Metadata/plate_1.gcode.3mf",
                "nozzle_temper": 215.6,
                "nozzle_target_temper": 220,
                "bed_temper": 59.8,
                "bed_target_temper": 60,
                "chamber_temper": 34.0,
                "mc_percent": 10,
                "ams": {
                    "tray_now": "0",
                    "ams": [
                        {
                            "id": "0",
                            "humidity": "2",
                            "tray": [
                                {"id": "0", "tray_type": "PLA", "tray_color": "FF0000FF", "remain": 90},
                                {"id": "1", "tray_type": "PETG", "tray_color": "00FF00FF", "remain": 40},
                            ],
                        }
                    ],
                },
                "vt_tray": {"id": "254", "tray_type": "TPU", "tray_color": "0000FFFF"},
            }
        },
    )

    # Incremental delta updates mc_percent and tray_now without wiping ams.ams list
    printer.deep_merge(raw, {"print": {"mc_percent": 25, "ams": {"tray_now": "1"}}})
    p1 = printer.parse_report(raw)
    assert p1["job"]["progress_pct"] == 25
    assert p1["job"]["stage"] == "Auto bed leveling"
    assert p1["job"]["name"] == "plate_1"
    assert len(p1["temperatures"]["extruders"]) == 1
    assert p1["temperatures"]["extruders"][0]["temp_c"] == 215.6
    assert p1["ams"]["units"][0]["humidity_label"] == "Wet"
    assert p1["ams"]["units"][0]["trays"][1]["active"] is True
    assert p1["ams"]["external"][0]["material"] == "TPU"

    # Unloading vt_tray and slot 1 clears them completely (no ghost spool)
    printer.deep_merge(
        raw,
        {
            "print": {
                "vt_tray": {"id": "254"},
                "ams": {
                    "tray_now": "255",
                    "ams": [{"id": "0", "humidity": "2", "tray": [{"id": "0", "tray_type": "PLA"}, {"id": "1"}]}],
                },
            }
        },
    )
    p2 = printer.parse_report(raw)
    assert p2["ams"]["tray_now"] is None
    assert p2["ams"]["units"][0]["trays"][1]["empty"] is True
    assert p2["ams"]["external"][0]["empty"] is True


def test_printer_api_never_leaks_secret_and_pushes_updates(tmp_path):
    settings = _settings(
        tmp_path,
        host="192.0.2.50",
        serial="01P00A000000000",
        access_code="TOPSECRET",
        name="Workshop X2D",
    )
    app = create_app(settings, background=False)

    with TestClient(app) as client:
        info = client.get("/api/info").json()
        assert info["printer"] == {"configured": True, "name": "Workshop X2D"}
        assert "TOPSECRET" not in json.dumps(info)

        snap0 = client.get("/api/printer").json()
        assert snap0["configured"] is True
        assert snap0["has_data"] is False
        assert "TOPSECRET" not in json.dumps(snap0)

        # Ingest live telemetry
        app.state.printer.ingest_message(_dual_nozzle_payload(), connected=True)
        snap1 = client.get("/api/printer").json()
        assert snap1["connected"] is True
        assert snap1["has_data"] is True
        assert snap1["telemetry"]["job"]["progress_pct"] == 64
        assert "TOPSECRET" not in json.dumps(snap1)

        # Refresh endpoint works cleanly even without a real broker socket
        ref = client.post("/api/printer/refresh")
        assert ref.status_code == 200
        assert ref.json()["requested"] is False
        assert ref.json()["snapshot"]["has_data"] is True


def test_printer_subscribe_receives_coalesced_updates(tmp_path):
    monitor = printer.PrinterMonitor(_settings(tmp_path), None)

    async def _run():
        with monitor.subscribe() as q:
            monitor.ingest_message({"print": {"gcode_state": "RUNNING", "mc_percent": 10}}, connected=True)
            monitor.ingest_message({"print": {"mc_percent": 42}}, connected=True)
            # Queue coalesces to latest snapshot instead of backing up
            snap = await asyncio.wait_for(q.get(), timeout=1.0)
            assert snap["telemetry"]["job"]["progress_pct"] == 42
            assert q.empty()

    asyncio.run(_run())


def test_printer_sse_endpoint_sends_initial_status_event(tmp_path):
    app = create_app(_settings(tmp_path), background=False)
    app.state.printer.ingest_message({"print": {"gcode_state": "IDLE", "bed_temper": 28.5}}, connected=True)

    with TestClient(app) as client, client.stream("GET", "/api/printer/events") as resp:
        assert resp.status_code == 200
        assert resp.headers["content-type"].startswith("text/event-stream")
        lines: list[str] = []
        for line in resp.iter_lines():
            lines.append(line)
            if line.startswith("data: "):
                break
        assert "event: status" in lines
        data_line = next(ln for ln in lines if ln.startswith("data: "))
        payload = json.loads(data_line[len("data: ") :])
        assert payload["connected"] is True
        assert payload["telemetry"]["temperatures"]["bed_c"] == 28.5


def test_filament_plan_prefers_what_is_loaded_in_the_ams(tmp_path):
    client = TestClient(create_app(_settings(tmp_path), background=False))

    def add(**kw) -> str:
        return client.post("/api/filaments", json=kw).json()["id"]

    red = add(material="PLA", subtype="Basic", color_name="Red", color_hex="#C12E1F", spools=5)
    charcoal = add(material="PLA", subtype="Matte", color_name="Charcoal", rfid_uids=["RFID-CHARCOAL-001"])
    clear = add(material="PETG", color_name="Clear", color_hex="#000000")
    ice = add(material="PETG", subtype="Translucent", color_name="Ice Blue", color_hex="#E6F2FF")

    offline = client.get("/api/filaments/plan").json()
    assert offline["test_run"]["part"]["id"] == red and offline["test_run"]["ready_now"] is False
    assert offline["test_run"]["support_interface"]["id"] == clear

    # Ice Blue PETG sits in A2, but that AMS feeds the main nozzle, so nothing is ready for the second one.
    payload = _dual_nozzle_payload()
    client.app.state.printer.ingest_message(payload, connected=True)
    live = client.get("/api/filaments/plan").json()["test_run"]
    assert (live["part"]["id"], live["part"]["loaded_in"], live["part"]["ready"]) == (charcoal, "A1", True)
    assert live["ready_now"] is False
    ice_slots = [{"slot": "A2", "nozzle": "main"}]
    assert client.get("/api/filaments").json()["loaded"] == {
        charcoal: [{"slot": "A1", "nozzle": "main"}],
        ice: ice_slots,
    }

    def load_ht(material: str, color: str) -> dict:
        tray = {"id": "0", "tray_type": material, "tray_sub_brands": material, "tray_color": color}
        payload["print"]["ams"]["ams"][1]["tray"] = [tray]
        client.app.state.printer.ingest_message(payload, connected=True)
        return client.get("/api/filaments/plan").json()

    # The same PETG in the AMS HT as well: ready as support interface.
    live = load_ht("PETG", "E6F2FFFF")
    assert live["test_run"]["ready_for"] == ["support interface"]
    assert live["test_run"]["support_interface"]["id"] == ice
    assert live["test_run"]["support_interface"]["loaded_in"] == "H1-1"
    assert "Loaded now: A1 (main nozzle) and H1-1 (support interface)" in live["summary"]
    assert client.get("/api/filaments").json()["loaded"][ice] == [*ice_slots, {"slot": "H1-1", "nozzle": "second"}]

    # Another PLA in the AMS HT: ready as second color.
    live = load_ht("PLA", "C12E1FFF")["test_run"]
    assert (live["part"]["id"], live["second_color"]["id"], live["ready_for"]) == (charcoal, red, ["second color"])

    # Stale telemetry from a disconnected printer must not claim anything is loaded.
    client.app.state.printer.ingest_message({"print": {}}, connected=False)
    assert client.get("/api/filaments").json()["loaded"] == {}


def test_ams_nozzle_falls_back_to_unit_type_and_is_blank_on_single_nozzle_printers():
    payload = _dual_nozzle_payload()
    units = payload["print"]["ams"]["ams"]
    units[0].pop("info")
    units[1]["info"] = "E04"  # 0xE = not bound to an extruder
    assert [u["nozzle"] for u in printer.parse_report(payload)["ams"]["units"]] == ["main", "second"]

    payload["print"]["device"].pop("extruder")
    parsed = printer.parse_report(payload)["ams"]
    assert {u["nozzle"] for u in parsed["units"]} | {t["nozzle"] for t in parsed["external"]} == {""}
