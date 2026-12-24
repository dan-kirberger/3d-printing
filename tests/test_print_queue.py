"""API tests for the Studio print queue."""

from __future__ import annotations

import json
import zipfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from studio.app import create_app
from studio.config import Settings


@pytest.fixture
def client(tmp_path: Path):
    (tmp_path / "library").mkdir()
    settings = Settings(
        repo=tmp_path,
        data=tmp_path / "data",
        library=tmp_path / "library",
        git_url=None,
        git_branch="main",
        poll_minutes=0,
        build_on_start=False,
        python="python",
        version="test",
        commit="",
    )
    with TestClient(create_app(settings, background=False)) as c:
        yield c


def _add(client: TestClient, title: str, **extra) -> dict:
    res = client.post("/api/queue", json={"title": title, **extra})
    assert res.status_code == 201, res.text
    return res.json()


def _titles(client: TestClient) -> list[str]:
    return [i["title"] for i in client.get("/api/queue").json()["items"]]


def test_add_edit_remove_and_storage_on_the_share(client, tmp_path):
    job = _add(
        client,
        "Deck body",
        ref={"kind": "model", "id": "llm_deck_body"},
        note="wait for parts\nthen print",
        filaments=[{"id": "aaa"}, {"id": "bbb", "nozzle": "second"}],
    )
    assert [f["nozzle"] for f in job["filaments"]] == ["main", "second"]
    stored = json.loads((tmp_path / "library" / "print-queue.json").read_text("utf-8"))
    assert stored["items"] == [job]
    assert [p.name for p in (tmp_path / "library").iterdir()] == ["print-queue.json"]  # no temp files left

    edited = client.put(f"/api/queue/{job['id']}", json={"title": "Deck body v4"}).json()
    assert (edited["title"], edited["ref"], edited["note"], edited["filaments"]) == ("Deck body v4", None, "", [])
    assert (edited["id"], edited["added_at"]) == (job["id"], job["added_at"])

    assert client.delete(f"/api/queue/{job['id']}").status_code == 200
    assert client.delete(f"/api/queue/{job['id']}").status_code == 404
    assert client.put(f"/api/queue/{job['id']}", json={"title": "x"}).status_code == 404
    assert _titles(client) == []


def test_reorder_keeps_jobs_the_other_device_did_not_know_about(client):
    a, b, c = (_add(client, t) for t in "abc")
    _add(client, "new")
    res = client.put("/api/queue/order", json={"ids": [c["id"], "gone", a["id"], b["id"]]})
    assert res.status_code == 200
    assert _titles(client) == ["c", "a", "b", "new"]


def test_undo_puts_a_job_back_where_it_was(client):
    for t in "abc":
        _add(client, t)
    _add(client, "back", index=1)
    assert _titles(client) == ["a", "back", "b", "c"]


@pytest.mark.parametrize(
    "bad",
    [{"title": ""}, {"title": "x", "ref": {"kind": "issue", "id": "1"}}, {"title": "x", "filaments": [{"id": "a", "nozzle": "third"}]}],
)
def test_rejects_bad_jobs(client, bad):
    assert client.post("/api/queue", json=bad).status_code == 422


def test_unreadable_file_is_reported_and_never_overwritten(client, tmp_path):
    path = tmp_path / "library" / "print-queue.json"
    path.write_text("{ half a file", encoding="utf-8")
    assert client.get("/api/queue").status_code == 500
    assert client.post("/api/queue", json={"title": "x"}).status_code == 500
    assert path.read_text("utf-8") == "{ half a file"


def test_print_files_says_which_3mf_carry_their_settings(client, tmp_path):
    assert client.get("/api/queue").json()["files"] == []
    folder = tmp_path / "library" / "prints" / "deck"
    folder.mkdir(parents=True)
    for name, member in (("project.3mf", "Metadata/project_settings.config"), ("bare.3mf", "3D/3dmodel.model")):
        with zipfile.ZipFile(folder / name, "w") as zf:
            zf.writestr(member, "x")
    (folder / "broken.3mf").write_text("not a zip")
    (folder / "body.step").write_text("x")
    (folder / "PRINT_NOTES.txt").write_text("x")

    files = client.get("/api/queue").json()["files"]
    assert [(f["name"], f["settings"]) for f in files] == [
        ("bare.3mf", False),
        ("broken.3mf", False),
        ("project.3mf", True),
        ("body.step", False),
    ]
    assert files[0]["folder"] == "deck"
    assert client.get(f"/library/{files[0]['path']}").status_code == 200
