"""Unit and HTTP API tests for Studio filament inventory and CSV import/export."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from studio import filaments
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
