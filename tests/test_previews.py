"""Unit, security, API, and CLI tests for Studio draft previews."""

from __future__ import annotations

import io
import json
import stat
import zipfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from studio import previews
from studio.app import create_app
from studio.config import Settings
from tools import studio_preview

REPO = Path(__file__).resolve().parent.parent


def _make_bundle_zip(
    extra: dict[str, bytes] | None = None,
    *,
    meta: dict[str, Any] | None = None,
    include_glb: bool = True,
    include_meta: bool = True,
    include_thumb: bool = True,
    include_assembly: bool = False,
) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        files_map: dict[str, str] = {}
        if include_glb:
            zf.writestr("model.glb", b"glTF\x02\x00\x00\x00fake-glb")
            files_map["glb"] = "model.glb"
        if include_thumb:
            zf.writestr("thumb.png", b"\x89PNG\r\n\x1a\nfake-png")
            files_map["thumb"] = "thumb.png"
        if include_assembly:
            zf.writestr("assembly.json", json.dumps({"version": 1, "parts": {}, "phases": []}))
            files_map["assembly"] = "assembly.json"
        if include_meta:
            m = meta if meta is not None else {
                "name": "sample_part",
                "path": "models/sample_part.py",
                "summary": "Sample draft model.",
                "is_assembly": include_assembly,
                "status": "PASS",
                "errors": [],
                "warnings": [],
                "parts": [{"name": "body", "nodes": ["p0_m0"], "colors": [[0.24, 0.72, 0.56]], "kind": "printed"}],
                "files": files_map,
            }
            zf.writestr("meta.json", json.dumps(m))
        for name, data in (extra or {}).items():
            zf.writestr(name, data)
    return buf.getvalue()


def _client(tmp_path: Path) -> TestClient:
    settings = Settings(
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
    )
    return TestClient(create_app(settings, background=False))


# ---- Slug validation ---------------------------------------------------------------


@pytest.mark.parametrize("good", ["a", "desk-clip", "llm_deck_v2", "0-test_1", "a" * 64])
def test_validate_slug_accepts_valid(good: str):
    assert previews.validate_slug(good) == good


@pytest.mark.parametrize(
    "bad",
    [
        "",
        " ",
        "-leading-dash",
        "_leading-underscore",
        ".hidden",
        "../escape",
        "a/b",
        "a\\b",
        "UpperCase",
        "has space",
        "bad.dot",
        "a" * 65,
    ],
)
def test_validate_slug_rejects_invalid(bad: str):
    with pytest.raises(previews.PreviewError):
        previews.validate_slug(bad)


def test_normalize_slug():
    assert previews.normalize_slug("Desk_Cable Clip v2!") == "desk_cable-clip-v2"
    assert previews.normalize_slug("___MyModel___") == "mymodel"
    with pytest.raises(previews.PreviewError):
        previews.normalize_slug("!!!")


# ---- Zip-slip, symlinks, file type & size limits -----------------------------------


@pytest.mark.parametrize(
    "evil_name",
    [
        "../escape.glb",
        "sub/../../escape.glb",
        "/etc/passwd",
        "C:\\evil.glb",
        "nested/model.glb",
        "preview.json",
        "index.html",
        "script.js",
        "extra.json",
        ".hidden.glb",
    ],
)
def test_store_rejects_unsafe_zip_members(tmp_path: Path, evil_name: str):
    store = previews.PreviewStore(tmp_path / "previews")
    zip_path = tmp_path / "evil.zip"
    zip_path.write_bytes(_make_bundle_zip(extra={evil_name: b"boom"}))
    with pytest.raises(previews.PreviewError):
        store.save_zip_bundle("safe-slug", zip_path)
    assert not (tmp_path / "previews" / "safe-slug").exists()
    assert not (tmp_path / "escape.glb").exists()


def test_store_rejects_symlinks_in_zip(tmp_path: Path):
    store = previews.PreviewStore(tmp_path / "previews")
    zip_path = tmp_path / "symlink.zip"
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("model.glb", b"glb")
        zf.writestr("meta.json", json.dumps({"name": "x", "files": {"glb": "model.glb"}}))
        info = zipfile.ZipInfo("thumb.png")
        info.external_attr = (stat.S_IFLNK | 0o777) << 16
        zf.writestr(info, "/etc/passwd")
    zip_path.write_bytes(buf.getvalue())
    with pytest.raises(previews.PreviewError, match="symlink"):
        store.save_zip_bundle("sym-test", zip_path)


def test_store_rejects_missing_required_files_and_bad_json(tmp_path: Path):
    store = previews.PreviewStore(tmp_path / "previews")

    no_glb = tmp_path / "no_glb.zip"
    no_glb.write_bytes(_make_bundle_zip(include_glb=False))
    with pytest.raises(previews.PreviewError, match="model.glb"):
        store.save_zip_bundle("missing-glb", no_glb)

    no_meta = tmp_path / "no_meta.zip"
    no_meta.write_bytes(_make_bundle_zip(include_meta=False))
    with pytest.raises(previews.PreviewError, match="meta.json"):
        store.save_zip_bundle("missing-meta", no_meta)

    bad_json = tmp_path / "bad_json.zip"
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("model.glb", b"glb")
        zf.writestr("meta.json", "{not valid json")
    bad_json.write_bytes(buf.getvalue())
    with pytest.raises(previews.PreviewError, match="not valid JSON"):
        store.save_zip_bundle("bad-json", bad_json)

    not_zip = tmp_path / "not_zip.zip"
    not_zip.write_bytes(b"plain text")
    with pytest.raises(previews.PreviewError, match="valid ZIP"):
        store.save_zip_bundle("not-zip", not_zip)


def test_store_enforces_size_and_file_count_limits(tmp_path: Path):
    store = previews.PreviewStore(
        tmp_path / "previews",
        max_zip_bytes=4096,
        max_uncompressed_bytes=4096,
        max_files=3,
    )

    # Zip bomb (compresses well under 4 KB, expands past 4 KB; 3 files so max_files is not tripped)
    bomb_path = tmp_path / "bomb.zip"
    bomb_path.write_bytes(_make_bundle_zip(extra={"part.stl": b"A" * 16_384}, include_thumb=False))
    assert bomb_path.stat().st_size < 4096
    with pytest.raises(previews.PreviewError) as exc_info:
        store.save_zip_bundle("bomb", bomb_path)
    assert exc_info.value.status_code == 413

    # Too many files (> 3)
    many_path = tmp_path / "many.zip"
    many_path.write_bytes(
        _make_bundle_zip(extra={"a.step": b"1", "b.stl": b"2"}, include_thumb=True)
    )
    with pytest.raises(previews.PreviewError, match="too many files"):
        store.save_zip_bundle("many", many_path)


def test_store_ttl_pruning_and_atomic_replace(tmp_path: Path):
    store = previews.PreviewStore(tmp_path / "previews")
    t0 = datetime(2026, 12, 22, 12, 0, 0, tzinfo=timezone.utc)

    z1 = tmp_path / "v1.zip"
    z1.write_bytes(_make_bundle_zip(extra={"part.step": b"step-v1"}))
    rec1, created1 = store.save_zip_bundle(
        "clip", z1, {"title": "Clip v1", "branch": "feat/clip", "ttl_hours": 2}, now=t0
    )
    assert created1 is True
    assert rec1["title"] == "Clip v1"
    assert rec1["viewer_url"] == "#/preview/clip"
    assert rec1["bundle_base"] == "/preview-bundle/clip/"
    assert (tmp_path / "previews" / "clip" / "part.step").read_bytes() == b"step-v1"

    # Atomic replace preserves created_at, replaces files, leaves no staging dirs
    t1 = t0 + timedelta(minutes=30)
    z2 = tmp_path / "v2.zip"
    z2.write_bytes(_make_bundle_zip(extra={"part.step": b"step-v2"}))
    rec2, created2 = store.save_zip_bundle(
        "clip", z2, {"title": "Clip v2", "branch": "feat/clip", "ttl_hours": 2}, now=t1
    )
    assert created2 is False
    assert rec2["created_at"] == rec1["created_at"]
    assert rec2["updated_at"] != rec1["updated_at"]
    assert (tmp_path / "previews" / "clip" / "part.step").read_bytes() == b"step-v2"
    leftovers = [p.name for p in (tmp_path / "previews").iterdir() if p.name.startswith(".")]
    assert leftovers == []

    # After TTL elapses, listing prunes it and asset lookup returns None
    t_expired = t1 + timedelta(hours=3)
    assert store.list_previews(now=t_expired) == []
    assert not (tmp_path / "previews" / "clip").exists()
    assert store.get_preview("clip", now=t_expired) is None
    assert store.resolve_asset("clip", "model.glb", now=t_expired) is None


# ---- HTTP API ----------------------------------------------------------------------


def test_api_preview_upload_list_serve_replace_and_delete(tmp_path: Path):
    with _client(tmp_path) as client:
        assert client.get("/api/previews").json() == {"previews": []}
        assert client.get("/api/previews/missing").status_code == 404

        bundle = _make_bundle_zip(
            include_assembly=True,
            extra={"sample_part.step": b"ISO-10303-21;"},
        )
        r = client.post(
            "/api/previews/draft-deck",
            files={"bundle": ("draft-deck.zip", bundle, "application/zip")},
            data={
                "title": "LLM Deck Draft",
                "project": "LLM Deck",
                "branch": "feat/deck-detent",
                "pr": "56",
                "notes": "Check detent clearance",
                "ttl_hours": "24",
            },
            headers={"Tailscale-User-Name": "Demo User"},
        )
        assert r.status_code == 201, r.text
        body = r.json()
        assert body["slug"] == "draft-deck"
        assert body["title"] == "LLM Deck Draft"
        assert body["project"] == "LLM Deck"
        assert body["branch"] == "feat/deck-detent"
        assert body["pr"] == "56"
        assert body["notes"] == "Check detent clearance"
        assert body["created_by"] == "Demo User"
        assert body["viewer_url"] == "#/preview/draft-deck"
        assert body["bundle_base"] == "/preview-bundle/draft-deck/"
        assert body["meta"]["files"]["assembly"] == "assembly.json"

        # List & get
        listing = client.get("/api/previews")
        assert listing.status_code == 200
        assert listing.headers["cache-control"] == "no-cache"
        assert [p["slug"] for p in listing.json()["previews"]] == ["draft-deck"]
        assert client.get("/api/previews/draft-deck").json()["title"] == "LLM Deck Draft"

        # Serve bundle assets with no-cache; block preview.json & traversal
        glb = client.get("/preview-bundle/draft-deck/model.glb")
        assert glb.status_code == 200
        assert glb.headers["cache-control"] == "no-cache"
        assert glb.content.startswith(b"glTF")
        assert client.get("/preview-bundle/draft-deck/assembly.json").status_code == 200
        assert client.get("/preview-bundle/draft-deck/sample_part.step").content == b"ISO-10303-21;"
        assert client.get("/preview-bundle/draft-deck/preview.json").status_code == 400
        assert client.get("/preview-bundle/draft-deck/..%2F..%2Fpyproject.toml").status_code in {400, 404}

        # Replace returns 200
        r2 = client.post(
            "/api/previews/draft-deck",
            files={"bundle": ("draft-deck.zip", bundle, "application/zip")},
            data={"title": "LLM Deck Draft v2"},
        )
        assert r2.status_code == 200
        assert r2.json()["title"] == "LLM Deck Draft v2"

        # Invalid slug rejected
        bad = client.post(
            "/api/previews/BAD_SLUG",
            files={"bundle": ("b.zip", bundle, "application/zip")},
        )
        assert bad.status_code == 400

        # Zip-slip via API rejected
        evil = _make_bundle_zip(extra={"../pwn.glb": b"nope"})
        r_evil = client.post(
            "/api/previews/evil-slug",
            files={"bundle": ("evil.zip", evil, "application/zip")},
        )
        assert r_evil.status_code == 400
        assert client.get("/api/previews/evil-slug").status_code == 404

        # Delete
        d = client.delete("/api/previews/draft-deck")
        assert d.status_code == 200
        assert d.json() == {"deleted": "draft-deck"}
        assert client.delete("/api/previews/draft-deck").status_code == 404
        assert client.get("/preview-bundle/draft-deck/model.glb").status_code == 404


def test_api_rejects_oversized_upload(tmp_path: Path):
    settings = Settings(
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
    )
    app = create_app(settings, background=False)
    app.state.previews.max_zip_bytes = 256
    with TestClient(app) as client:
        bundle = _make_bundle_zip(extra={"big.glb": bytes(range(256)) * 4})
        assert len(bundle) > 256
        r = client.post(
            "/api/previews/too-big",
            files={"bundle": ("too-big.zip", bundle, "application/zip")},
        )
        assert r.status_code == 413


# ---- Local Uploader CLI (tools/studio_preview.py) ----------------------------------


def test_cli_build_zip_and_upload_end_to_end(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys):
    """Export a tiny synthetic model via tools/studio_preview.py and upload to the real FastAPI app."""
    model_script = tmp_path / "tiny_cube.py"
    model_script.write_text(
        """
from build123d import Box, Location

def build():
    return Box(12, 12, 12).moved(Location((0, 0, 6)))
""",
        encoding="utf-8",
    )

    with _client(tmp_path) as test_client:
        # Patch upload_preview to route through FastAPI's in-process TestClient
        orig_upload = studio_preview.upload_preview

        def _patched_upload(url, slug, zip_path, metadata=None, *, timeout=120.0, client=None):
            return orig_upload(url, slug, zip_path, metadata, timeout=timeout, client=test_client)

        monkeypatch.setattr(studio_preview, "upload_preview", _patched_upload)

        rc = studio_preview.main(
            [
                str(model_script),
                "--url",
                "http://testserver",
                "--slug",
                "tiny-cube-draft",
                "--title",
                "Tiny Cube Draft",
                "--branch",
                "feat/tiny-cube",
                "--notes",
                "Uploaded from CLI test",
            ]
        )
        assert rc == 0
        out = capsys.readouterr().out
        assert "http://testserver/#/preview/tiny-cube-draft" in out

        item = test_client.get("/api/previews/tiny-cube-draft").json()
        assert item["title"] == "Tiny Cube Draft"
        assert item["branch"] == "feat/tiny-cube"
        assert item["notes"] == "Uploaded from CLI test"
        assert item["meta"]["status"] == "PASS"
        assert item["meta"]["files"]["glb"] == "model.glb"
        assert test_client.get("/preview-bundle/tiny-cube-draft/model.glb").status_code == 200
        assert test_client.get("/preview-bundle/tiny-cube-draft/thumb.png").status_code == 200


def test_cli_requires_url_or_env(monkeypatch: pytest.MonkeyPatch, capsys):
    monkeypatch.delenv("STUDIO_URL", raising=False)
    rc = studio_preview.main(["models/desk_cable_clip.py"])
    assert rc == 2
    assert "STUDIO_URL" in capsys.readouterr().err
