"""Unit and HTTP API tests for Studio filament inventory and CSV import/export."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from studio import filament_pairing, filaments
from studio.app import create_app
from studio.config import Settings

REPO = Path(__file__).resolve().parent.parent


def _client(tmp_path: Path, with_library: bool = True) -> TestClient:
    lib = tmp_path / "library"
    lib.mkdir()
    settings = Settings(
        repo=REPO,
        data=tmp_path / "data",
        library=lib if with_library else None,
        git_url=None,
        git_branch="main",
        poll_minutes=0,
        build_on_start=False,
        python="python",
        version="test",
        commit="",
    )
    return TestClient(create_app(settings, background=False))


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("#2b2b2b", "#2B2B2B"),
        ("2b2b2b", "#2B2B2B"),
        ("1A2B3CFF", "#1A2B3C"),
        ("#abc", "#AABBCC"),
        ("", ""),
        ("not-a-color", ""),
    ],
)
def test_normalize_hex(raw: str, expected: str):
    assert filaments.normalize_hex(raw) == expected


@pytest.mark.parametrize(
    ("mat", "sub", "expected"),
    [
        ("PLA Matte", "", ("PLA", "Matte")),
        ("PETG HF", "", ("PETG", "HF")),
        ("PETG Translucent", "", ("PETG", "Translucent")),
        ("PLA", "Basic", ("PLA", "Basic")),
        ("PLA-CF", "", ("PLA-CF", "")),
        ("Support for PLA", "", ("Support for PLA", "")),
    ],
)
def test_split_material_subtype(mat: str, sub: str, expected: tuple[str, str]):
    assert filaments.split_material_subtype(mat, sub) == expected


def test_crud_and_storage_in_library(tmp_path):
    with _client(tmp_path, with_library=True) as client:
        res = client.get("/api/filaments")
        assert res.status_code == 200
        body = res.json()
        assert body["items"] == []
        assert body["storage"] == "library"

        created = client.post(
            "/api/filaments",
            json={
                "brand": "Bambu Lab",
                "material": "PLA Matte",
                "color_name": "Charcoal",
                "color_hex": "2b2b2bff",
                "spools": 2,
                "location": "Dry box A",
                "notes": "Go-to matte black",
            },
        )
        assert created.status_code == 201, created.text
        item = created.json()
        assert item["material"] == "PLA"
        assert item["subtype"] == "Matte"
        assert item["color_hex"] == "#2B2B2B"
        assert item["spools"] == 2

        # Persisted directly in library share as plain JSON
        stored_path = tmp_path / "library" / "filaments.json"
        assert stored_path.is_file()
        stored = json.loads(stored_path.read_text("utf-8"))
        assert len(stored["items"]) == 1 and stored["items"][0]["id"] == item["id"]

        # Patch spool count to 0 (out of stock) without clobbering other fields
        patched = client.patch(f"/api/filaments/{item['id']}", json={"spools": 0})
        assert patched.status_code == 200
        assert patched.json()["spools"] == 0
        assert patched.json()["color_name"] == "Charcoal"

        # Invalid hex rejected cleanly
        bad = client.patch(f"/api/filaments/{item['id']}", json={"color_hex": "zzzzzz"})
        assert bad.status_code == 400

        # Delete
        deleted = client.delete(f"/api/filaments/{item['id']}")
        assert deleted.status_code == 200
        assert client.delete(f"/api/filaments/{item['id']}").status_code == 404
        assert client.get("/api/filaments").json()["items"] == []


def test_storage_falls_back_to_data_dir_without_library(tmp_path):
    with _client(tmp_path, with_library=False) as client:
        r = client.post(
            "/api/filaments",
            json={"brand": "Polymaker", "material": "PETG", "color_name": "Black", "color_hex": "#111111"},
        )
        assert r.status_code == 201
        assert (tmp_path / "data" / "filaments.json").is_file()
        assert client.get("/api/filaments").json()["storage"] == "data"


@pytest.mark.skipif(not hasattr(__import__("os"), "geteuid"), reason="POSIX permission bits")
def test_library_filaments_file_is_smb_editable(tmp_path):
    with _client(tmp_path, with_library=True) as client:
        assert client.post(
            "/api/filaments",
            json={"brand": "Bambu Lab", "material": "PLA", "color_name": "Jade White", "color_hex": "#FFFFFF"},
        ).status_code == 201
        stored_path = tmp_path / "library" / "filaments.json"
        assert stored_path.stat().st_mode & 0o777 == 0o666


def test_csv_import_bambuman_rfid_dedupe_and_roundtrip(tmp_path):
    bambuman_csv = """brand,material,subtype,color_name,rgba,extra_colors,tray_uid,location,note
Bambu Lab,PLA,Matte,Charcoal,2B2B2BFF,,UID0001,Shelf A,First spool
Bambu Lab,PLA,Matte,Charcoal,2B2B2BFF,,UID0002,Shelf A,Second spool
Bambu Lab,PETG,Translucent,Clear,FFFFFF44,,UID0003,Dry Box,For domes
Polymaker,PLA,Silk,Dual Red Blue,D1242FFF,"1E64D8FF,F5B041FF",,Shelf B,
"""
    with _client(tmp_path) as client:
        # Dry run previews without saving
        dry = client.post(
            "/api/filaments/import",
            json={"csv": bambuman_csv, "dry_run": True},
        )
        assert dry.status_code == 200, dry.text
        d = dry.json()
        assert d["dry_run"] is True
        assert d["added"] == 3
        assert d["merged"] == 1
        assert d["skipped"] == 0
        assert client.get("/api/filaments").json()["items"] == []

        # Real import via multipart upload (like a browser file upload)
        real = client.post(
            "/api/filaments/import",
            files={"file": ("bambuman.csv", bambuman_csv.encode("utf-8"), "text/csv")},
        )
        assert real.status_code == 200, real.text
        r = real.json()
        assert r["added"] == 3
        assert r["merged"] == 1

        items = client.get("/api/filaments").json()["items"]
        assert len(items) == 3
        by_color = {i["color_name"]: i for i in items}
        assert by_color["Charcoal"]["spools"] == 2
        assert by_color["Charcoal"]["rfid_uids"] == ["UID0001", "UID0002"]
        assert by_color["Clear"]["color_hex"] == "#FFFFFF"
        assert by_color["Dual Red Blue"]["extra_colors"] == ["#1E64D8", "#F5B041"]

        # Re-importing the exact same CSV is idempotent (all RFID + catalog entries skipped)
        again = client.post("/api/filaments/import", json={"csv": bambuman_csv})
        assert again.status_code == 200
        a = again.json()
        assert a["added"] == 0 and a["merged"] == 0 and a["updated"] == 0
        assert a["skipped"] == 4

        # Export CSV and re-import into same store -> also 100% idempotent
        exported = client.get("/api/filaments/export.csv")
        assert exported.status_code == 200
        assert "text/csv" in exported.headers["content-type"]
        roundtrip = client.post("/api/filaments/import", json={"csv": exported.text})
        assert roundtrip.status_code == 200
        rt = roundtrip.json()
        assert rt["added"] == 0 and rt["merged"] == 0 and rt["updated"] == 0
        assert rt["skipped"] == 3


def test_csv_import_bambuman_v2_columns_and_backfill(tmp_path):
    """The wider BambuMan export: Bambu codes are kept, and known tags gain details but no spools."""
    header = "material,brand,subtype,color_name,rgba,extra_colors,effect_type,tag_uid,tray_uuid,filament_code,material_id"
    rows = [
        "PLA,Bambu Lab,Wood,Rosewood,3F231CFF,,wood,TAG1,UUID1,13204,FA16",
        "PLA,Bambu Lab,Metal,Cobalt Blue Metallic,39699EFF,,metal,TAG2,UUID2,13600,FA02",
        "PLA,Bambu Lab,Metal,Cobalt Blue Metallic,39699EFF,,metal,TAG3,UUID3,13600,FA02",
    ]
    text = "\n".join([header, *rows]) + "\n"
    old = text.replace("filament_code", "unused")  # what the importer saw before it knew the column

    def run(csv_text: str) -> dict:
        res = client.post("/api/filaments/import", json={"csv": csv_text}).json()
        return {k: res[k] for k in ("added", "merged", "updated", "skipped")}

    with _client(tmp_path) as client:
        assert run(old) == {"added": 2, "merged": 1, "updated": 0, "skipped": 0}
        rosewood = next(i for i in client.get("/api/filaments").json()["items"] if i["subtype"] == "Wood")
        assert rosewood["material_number"] == ""
        # The tag, not the name, identifies the entry, so a renamed one is still filled in place.
        client.patch(f"/api/filaments/{rosewood['id']}", json={"color_name": "My rosewood", "notes": "keep"})

        assert run(text) == {"added": 0, "merged": 0, "updated": 2, "skipped": 1}
        assert run(text) == {"added": 0, "merged": 0, "updated": 0, "skipped": 3}

        body = client.get("/api/filaments").json()
        assert body["facets"]["subtypes"] == ["Metal", "Wood"]
        got = {i["color_name"]: (i["material_number"], i["spools"], i["rfid_uids"]) for i in body["items"]}
        assert got == {
            "My rosewood": ("13204", 1, ["UUID1"]),
            "Cobalt Blue Metallic": ("13600", 2, ["UUID2", "UUID3"]),
        }


def test_csv_import_generic_aliases_and_warnings(tmp_path):
    generic_csv = """Vendor;Type;Color;Hex;Qty
eSUN;PLA Matte;Olive Green;#556B2F;3
Overture;PETG;;#112233;1
MissingMat;;Red;#FF0000;1
"""
    with _client(tmp_path) as client:
        res = client.post("/api/filaments/import", json={"csv": generic_csv})
        assert res.status_code == 200, res.text
        data = res.json()
        assert data["added"] == 2
        assert len(data["warnings"]) == 2
        items = client.get("/api/filaments").json()["items"]
        olive = next(i for i in items if i["color_name"] == "Olive Green")
        assert olive["brand"] == "eSUN"
        assert olive["material"] == "PLA"
        assert olive["subtype"] == "Matte"
        assert olive["spools"] == 3
        fallback = next(i for i in items if i["brand"] == "Overture")
        assert fallback["color_name"] == "#112233"


def test_csv_import_rejects_bad_headers(tmp_path):
    with _client(tmp_path) as client:
        res = client.post("/api/filaments/import", json={"csv": "foo,bar\n1,2\n"})
        assert res.status_code == 400


def _fil(material: str, color: str, hx: str = "", **kw) -> dict:
    base = {"id": f"{material}-{color}", "brand": "", "subtype": "", "spools": 1}
    return {**base, "material": material, "color_name": color, "color_hex": hx, **kw}


def _option_ids(part: dict, items: list[dict]) -> list[str]:
    return [o["id"] for o in filament_pairing.interface_options(part, items)]


def test_pairing_prefers_dedicated_support_then_closest_petg():
    white = _fil("PLA", "White", "#FFFFFF")
    items = [
        white,
        _fil("PLA", "Red", "#C12E1F"),
        _fil("PETG", "Black", "#000000"),
        _fil("PETG", "Light Gray", "#DDDDDD"),
        _fil("PETG", "Empty", "#FFFFFF", spools=0),
        _fil("PETG-CF", "Carbon", "#222222"),
        _fil("TPU", "Gray", "#888888"),
        _fil("Support for PLA/PETG", "Black", "#000000"),
        _fil("Support for ABS", "White", "#FFFFFF"),
    ]
    assert _option_ids(white, items) == ["Support for PLA/PETG-Black", "PETG-Light Gray", "PETG-Black"]
    kinds = [o["kind"] for o in filament_pairing.interface_options(white, items)]
    assert kinds == ["dedicated", "fallback", "fallback"]


def test_pairing_other_materials():
    items = [
        _fil("PLA", "White", "#FFFFFF"),
        _fil("PLA", "Black", "#000000"),
        _fil("Support", "Natural", notes="for ABS"),
        _fil("Support", "Unlabelled"),
    ]
    # PLA under PETG works both ways round, and clear parts avoid dark specks.
    assert _option_ids(_fil("PETG", "Clear", "#000000", subtype="Translucent"), items) == ["PLA-White", "PLA-Black"]
    assert _option_ids(_fil("ASA", "Gray", "#888888"), items) == ["Support-Natural"]
    assert _option_ids(_fil("TPU", "Gray", "#888888"), items) == []
    assert _option_ids(items[2], items) == []


def test_clear_filament_is_not_black_and_sorts_first():
    clear = _fil("PETG", "Clear", "#000000", subtype="Translucent")
    black = _fil("PETG", "Black", "#000000")
    red = _fil("PLA", "Red", "#C12E1F")
    white = _fil("PLA", "White", "#FFFFFF")
    assert filament_pairing.is_clear(clear) and not filament_pairing.is_clear(black)
    assert _option_ids(red, [black, clear]) == ["PETG-Clear", "PETG-Black"]
    assert filament_pairing.color_order([red, black, white, clear]) == [
        "PETG-Clear",
        "PLA-White",
        "PETG-Black",
        "PLA-Red",
    ]


def test_second_color_is_same_material_with_contrast_and_what_feeds_the_second_nozzle():
    white = _fil("PLA", "White", "#FFFFFF")
    items = [
        white,
        _fil("PLA", "Ivory", "#FAFAF5"),
        _fil("PLA", "Red", "#C12E1F"),
        _fil("PLA", "Black", "#000000"),
        _fil("PLA", "Gold", "#E0A030", subtype="Silk"),
        _fil("PLA-CF", "Carbon", "#111111"),
        _fil("PLA", "Empty", "#0000FF", spools=0),
        _fil("PETG", "Black", "#000000"),
        _fil("Support for PLA", "Black", "#000000"),
    ]

    def ids(loaded=None):
        return [o["id"] for o in filament_pairing.color_options(white, items, loaded)]

    assert ids() == ["PLA-Black", "PLA-Red", "PLA-Gold"]
    # Only a slot feeding the second nozzle makes a filament ready; the main AMS can't reach it.
    in_main, in_second = {"slot": "A3", "nozzle": "main"}, {"slot": "H1-1", "nozzle": "second"}
    assert ids({"PLA-Red": [in_main]})[0] == "PLA-Black"
    assert ids({"PLA-Red": [in_main, in_second]})[0] == "PLA-Red"
    tpu = _fil("TPU", "Black", "#000000")
    assert filament_pairing.color_options(tpu, [tpu, _fil("TPU", "White", "#FFFFFF")]) == []


def test_plan_api_and_list_pairings(tmp_path):
    client = _client(tmp_path)
    empty = client.get("/api/filaments/plan").json()
    assert empty["test_run"] is None and empty["summary"] == "No filament in stock."

    def add(**kw) -> str:
        return client.post("/api/filaments", json=kw).json()["id"]

    yellow = add(brand="Insignia", material="PLA", subtype="Basic", color_name="Yellow", color_hex="#D3DD40")
    charcoal = add(brand="Bambu Lab", material="PLA", subtype="Matte", color_name="Charcoal", spools=3)
    clear = add(brand="Bambu Lab", material="PETG", color_name="Clear", color_hex="#000000")
    gone = add(material="PLA", color_name="Gone", spools=0)

    plan = client.get("/api/filaments/plan").json()
    assert plan["test_run"]["part"]["id"] == charcoal
    assert plan["test_run"]["support_interface"]["id"] == clear
    assert "Charcoal" in plan["summary"] and "support interface" in plan["summary"]
    assert [m["material"] for m in plan["materials"]] == ["PLA", "PETG"]
    assert plan["materials"][0]["support_interface"] == "fallback"
    assert plan["printer"]["dual_nozzle_volume_mm"] == [235.5, 256, 256]

    petg = client.get("/api/filaments/plan", params={"material": "petg"}).json()
    assert [m["material"] for m in petg["materials"]] == ["PETG"]
    assert petg["test_run"]["part"]["id"] == clear
    assert client.get("/api/filaments/plan", params={"material": "ASA"}).json()["summary"] == "No ASA in stock."

    listing = client.get("/api/filaments").json()
    assert "Insignia" in listing["suggestions"]["brands"]
    assert listing["pairings"][yellow]["support"][0]["id"] == clear
    assert [o["id"] for o in listing["pairings"][yellow]["color"]] == [charcoal]
    assert gone not in listing["pairings"]
    assert set(listing["color_order"]) == {yellow, charcoal, clear, gone}
