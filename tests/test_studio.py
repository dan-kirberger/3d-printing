"""Studio web app: MODELS.md parsing, cache keys, library path safety and the HTTP API."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from studio import library
from studio.app import create_app
from studio.config import Settings
from tools import studio_export

REPO = Path(__file__).resolve().parent.parent

SAMPLE_INDEX = """# Backlog

## In Progress

- [/] **Desk `Thing` v2** — [docs/thing.md](docs/thing.md)
  - Body — [models/thing_body.py](models/thing_body.py) and [models/lib/shared.py](models/lib/shared.py)
    - [x] **Nested sub-item** — [models/thing_lid.py](models/thing_lid.py), again [models/thing_body.py](models/thing_body.py)
  - *Status / Next step*: Print the `lid` next.

---

## Planned

- [ ] **Empty Idea**
  - No models yet.

Loose paragraph [models/not_a_project.py](models/not_a_project.py)

## Completed

- [x] **Done Thing** — [models/done.py](models/done.py)
"""


def test_parse_models_index_groups_projects():
    projects = studio_export.parse_models_index(SAMPLE_INDEX)
    assert [p["title"] for p in projects] == ["Desk Thing v2", "Empty Idea", "Done Thing"]
    thing, idea, done = projects
    assert thing["status"] == "in_progress"
    assert thing["models"] == ["thing_body", "thing_lid"]  # models/lib is not a model; no duplicates
    assert thing["docs"] == ["docs/thing.md"]
    assert thing["next_step"] == "Print the lid next."
    assert idea["status"] == "planned" and idea["models"] == []
    assert done["status"] == "done" and done["section"] == "Completed"
    assert all("not_a_project" not in p["models"] for p in projects)


def test_parse_real_models_index():
    projects = studio_export.parse_models_index((REPO / "MODELS.md").read_text("utf-8"))
    assert projects, "MODELS.md should have at least one project"
    stems = {p.stem for p in (REPO / "models").glob("*.py")}
    for p in projects:
        assert p["status"] in {"done", "in_progress", "planned"}
        assert set(p["models"]) <= stems, f"{p['title']} links a model file that doesn't exist"


@pytest.mark.parametrize(
    ("doc", "expected"),
    [
        (None, ""),
        ("One line.", "One line."),
        ("Title\n=====\n\nBody `code` here.\nMore.\n\nSecond para.", "Title: Body code here. More."),
        ("First para\nwraps.\n\nSecond.", "First para wraps."),
    ],
)
def test_summarize_doc(doc, expected):
    assert studio_export.summarize_doc(doc) == expected


def test_model_dependencies_follow_model_imports(tmp_path):
    models = tmp_path / "models"
    models.mkdir()
    (models / "a_assembly.py").write_text("import b_part\nfrom models import (\n    c_part,\n)\nimport math\n")
    (models / "b_part.py").write_text("from models.lib import x\nimport d_part\n")
    (models / "c_part.py").write_text("")
    (models / "d_part.py").write_text("")
    paths = {p.stem: p for p in models.glob("*.py")}
    deps = studio_export.model_dependencies(paths["a_assembly"], paths)
    assert [p.stem for p in deps] == ["b_part", "c_part", "d_part"]


def test_real_assembly_depends_on_its_plates():
    paths = {p.stem: p for p in (REPO / "models").glob("*.py")}
    deps = {p.stem for p in studio_export.model_dependencies(paths["kitchen_drawer_assembly"], paths)}
    assert {"kitchen_drawer_p1_flatware", "kitchen_drawer_p6_vault_right"} <= deps


def test_cache_key_changes_with_any_input(tmp_path):
    model, dep, shared = (tmp_path / n for n in ("m.py", "dep.py", "lib.py"))
    for p in (model, dep, shared):
        p.write_text("x = 1\n")
    key = studio_export.cache_key(model, [dep], [shared])
    assert key == studio_export.cache_key(model, [dep], [shared])
    dep.write_text("x = 2\n")
    assert key != studio_export.cache_key(model, [dep], [shared])


# ---- library ----------------------------------------------------------------------


def test_library_resolve_stays_inside(tmp_path):
    (tmp_path / "a" / "b").mkdir(parents=True)
    assert library.resolve(tmp_path, "") == tmp_path.resolve()
    assert library.resolve(tmp_path, "a/b/") == (tmp_path / "a" / "b").resolve()
    assert library.resolve(tmp_path, "a\\b") == (tmp_path / "a" / "b").resolve()
    for bad in ("..", "a/../../etc", "../x"):
        with pytest.raises(library.LibraryError):
            library.resolve(tmp_path, bad)


def test_safe_name_and_unique_path(tmp_path):
    assert library.safe_name("../../evil.stl") == "evil.stl"
    assert library.safe_name("C:\\Users\\x\\photo.jpg") == "photo.jpg"
    assert library.safe_name('we:ird<name>?.3mf') == "we_ird_name__.3mf"
    assert library.safe_name(".hidden") == "hidden"
    with pytest.raises(library.LibraryError):
        library.safe_name("..")
    (tmp_path / "part.stl").write_text("")
    (tmp_path / "part (2).stl").write_text("")
    assert library.unique_path(tmp_path, "part.stl").name == "part (3).stl"


@pytest.mark.skipif(not hasattr(__import__("os"), "geteuid"), reason="POSIX permission bits")
def test_new_files_are_editable_by_any_smb_user(tmp_path):
    f = tmp_path / "upload.stl"
    f.write_text("solid")
    d = tmp_path / "folder"
    d.mkdir()
    library.give_to_share_owner(f)
    library.give_to_share_owner(d)
    assert f.stat().st_mode & 0o777 == 0o666
    assert d.stat().st_mode & 0o777 == 0o777


def test_listing_sorts_folders_first_and_hides_dotfiles(tmp_path):
    (tmp_path / "zfolder").mkdir()
    (tmp_path / "a.stl").write_text("solid")
    (tmp_path / ".DS_Store").write_text("")
    data = library.listing(tmp_path, "")
    assert [e["name"] for e in data["entries"]] == ["zfolder", "a.stl"]
    assert data["entries"][1]["kind"] == "model" and data["entries"][1]["viewable"]


# ---- HTTP API ------------------------------------------------------------------------


def _client(tmp_path: Path, with_library: bool = True) -> TestClient:
    lib = tmp_path / "library"
    lib.mkdir()
    settings = Settings(
        repo=REPO, data=tmp_path / "data", library=lib if with_library else None, git_url=None,
        git_branch="main", poll_minutes=0, build_on_start=False, python="python", version="test", commit="",
    )
    return TestClient(create_app(settings, background=False))


def test_api_info_and_empty_catalog(tmp_path):
    with _client(tmp_path) as client:
        info = client.get("/api/info", headers={"Tailscale-User-Login": "me@example.com"}).json()
        assert info["library"] is True and info["you"]["login"] == "me@example.com"
        assert client.get("/api/catalog").json()["models"] == []
        assert client.get("/").status_code == 200
        assert client.get("/static/app.js").status_code == 200


def test_api_serves_catalog_and_bundles(tmp_path):
    with _client(tmp_path) as client:
        out = tmp_path / "data" / "out"
        (out / "models" / "x" / "k").mkdir(parents=True)
        (out / "models" / "x" / "k" / "thumb.png").write_bytes(b"png")
        (out / "catalog.json").write_text(json.dumps({"models": [{"name": "x"}], "projects": [], "commit": "abc"}))
        assert client.get("/api/catalog").json()["commit"] == "abc"
        assert client.get("/bundle/models/x/k/thumb.png").content == b"png"


def test_api_library_upload_list_mkdir(tmp_path):
    with _client(tmp_path) as client:
        r = client.post("/api/library/upload", files=[("files", ("../a.stl", b"solid a", "model/stl")),
                                                       ("files", ("a.stl", b"solid b", "model/stl"))])
        assert r.status_code == 200, r.text
        assert r.json()["saved"] == ["a.stl", "a (2).stl"]
        assert client.get("/library/a.stl").content == b"solid a"

        assert client.post("/api/library/mkdir", json={"path": "", "name": "photos"}).status_code == 200
        assert client.post("/api/library/mkdir", json={"path": "", "name": "photos"}).status_code == 409
        names = [e["name"] for e in client.get("/api/library").json()["entries"]]
        assert names == ["photos", "a (2).stl", "a.stl"]

        assert client.get("/api/library", params={"path": "../.."}).status_code == 400
        assert client.get("/library/..%2F..%2Fpyproject.toml").status_code in {400, 404}
        uploads = (tmp_path / "data" / "uploads.jsonl").read_text().splitlines()
        assert len(uploads) == 2 and json.loads(uploads[0])["path"] == "a.stl"


def test_api_library_disabled(tmp_path):
    with _client(tmp_path, with_library=False) as client:
        assert client.get("/api/info").json()["library"] is False
        assert client.get("/api/library").status_code == 404


def test_tube_mesh_follows_the_route():
    tube = studio_export.tube_mesh([(0, 0, 0), (10, 0, 0), (10, 10, 0)], radius=1.0)
    lo, hi = tube.bounds
    assert lo == pytest.approx((-1, -1, -1), abs=0.05)
    assert hi == pytest.approx((11, 11, 1), abs=0.05)


def test_only_specced_models_depend_on_the_simulator(tmp_path):
    spec_model, plain = tmp_path / "a_assembly.py", tmp_path / "b.py"
    spec_model.write_text("ASSEMBLY_SPEC = build_assembly_spec()\n")
    plain.write_text("def build(): ...\n")
    assert studio_export.declares_assembly_spec(spec_model)
    assert not studio_export.declares_assembly_spec(plain)
    assert any(p.name == "simulate_assembly.py" for p in studio_export.simulator_inputs(REPO))
