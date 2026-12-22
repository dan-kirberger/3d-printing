"""Studio web app: MODELS.md parsing, cache keys, library path safety and the HTTP API."""

from __future__ import annotations

import json
import re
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
        # Every UI file must be revalidated, or a device keeps running the old UI after an update.
        for path in ("/", *re.findall(r'(?:src|href)="(/ui/[^"]+)"', client.get("/").text), "/ui/filaments.js"):
            r = client.get(path)
            assert (r.status_code, r.headers["cache-control"]) == (200, "no-cache"), path
        assert client.get("/ui/app.js", headers={"If-None-Match": client.get("/ui/app.js").headers["etag"]}).status_code == 304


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


def test_export_assembly_keyframes_bt_gantry():
    from models.bt_gantry_assembly import ASSEMBLY_SPEC
    from tools.sim.kinematics import export_assembly_keyframes

    kf = export_assembly_keyframes(ASSEMBLY_SPEC)
    assert kf["version"] == 1
    assert set(kf["parts"]) == {"gantry_tray", "gantry_tower"}
    assert kf["parts"]["gantry_tray"]["steps"] == []
    assert len(kf["parts"]["gantry_tower"]["steps"]) == 1
    assert len(kf["phases"]) == 1
    ph = kf["phases"][0]
    assert ph["carrier_ids"] == ["gantry_tower"]
    assert ph["t_start"] == 0.0 and ph["t_end"] == 1.0


def test_export_assembly_keyframes_llm_deck():
    from models.llm_deck_assembly import ASSEMBLY_SPEC
    from tools.sim.kinematics import export_assembly_keyframes

    kf = export_assembly_keyframes(ASSEMBLY_SPEC)
    assert kf["version"] == 1
    assert {"body", "faceplate", "base", "dome_left", "dome_right", "knob"} <= set(kf["parts"])
    assert {"led_strip", "feather", "oled", "encoder"} <= set(kf["parts"])
    # Riders attach to their carrier's phase
    assert kf["parts"]["feather"]["rides_with"] == "base"
    assert "feather" in kf["parts"]["base"]["riders"]
    assert set(kf["parts"]["faceplate"]["riders"]) == {"oled", "encoder"}
    # Four ordered phases: faceplate, base (detent), domes (drop + twist detent), knob
    assert len(kf["phases"]) == 4
    assert kf["phases"][0]["part_ids"] == ["faceplate", "oled", "encoder"]
    assert kf["phases"][1]["part_ids"] == ["base", "feather"]
    assert kf["phases"][1]["expect_detent"] is True
    assert kf["phases"][2]["carrier_ids"] == ["dome_left", "dome_right"]
    assert kf["phases"][2]["expect_detent"] is True
    assert len(kf["phases"][2]["substeps"]) == 2
    assert kf["phases"][3]["carrier_ids"] == ["knob"]
    assert kf["phases"][0]["t_start"] == 0.0
    assert kf["phases"][-1]["t_end"] == 1.0
    assert len(kf["cables"]) == 3


def test_leaf_shapes_preserves_parent_compound_location():
    from build123d import Box, Color, Compound, Location

    child = Box(10, 10, 10)
    child.color = Color(0.2, 0.4, 0.6)
    moved = Compound(children=[child]).moved(Location((0, -42, 10), (0, 0, 90)))
    leaves = studio_export.leaf_shapes(moved, None)
    assert len(leaves) == 1
    leaf, rgb = leaves[0]
    bb = leaf.bounding_box()
    assert (bb.min.Y, bb.max.Y) == pytest.approx((-47.0, -37.0), abs=1e-4)
    assert (bb.min.Z, bb.max.Z) == pytest.approx((5.0, 15.0), abs=1e-4)
    assert rgb == pytest.approx((0.2, 0.4, 0.6), abs=1e-3)


def test_export_model_glb_matches_cad_bounds_and_assembly_keyframes(tmp_path):
    """End-to-end exporter parity: GLB mesh bounds match CAD world poses and assembly.json IDs."""
    import trimesh

    from tools.sim.kinematics import place_shape
    from tools.validate_models import _load_module

    script = tmp_path / "mini_assembly.py"
    script.write_text(
        """
from build123d import Box, Color, Compound, Location
from models.lib.assembly_spec import AssemblySpec, InsertionStep, PartSpec

def _build_base():
    a = Box(20, 20, 6).moved(Location((0, 0, 3)))
    a.color = Color(0.2, 0.2, 0.2)
    b = Box(10, 10, 4).moved(Location((0, 0, 8)))
    b.color = Color(0.5, 0.5, 0.5)
    return Compound(children=[a, b])

def _build_lid():
    return Box(20, 20, 4).moved(Location((0, 0, 12)))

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
    return Compound(children=[
        _build_base().moved(Location((0, -30, 0))),
        _build_lid().moved(Location((0, -30, 0))),
    ])
""",
        encoding="utf-8",
    )

    out_dir = tmp_path / "bundle"
    meta = studio_export.export_model(script, out_dir, "models/mini_assembly.py")
    assert meta["status"] == "PASS"
    assert meta["files"]["assembly"] == "assembly.json"

    asm = json.loads((out_dir / "assembly.json").read_text("utf-8"))
    meta_part_names = {p["name"] for p in meta["parts"]}
    assert set(asm["parts"]) <= meta_part_names
    assert [ph["carrier_ids"] for ph in asm["phases"]] == [["top_lid"]]

    scene = trimesh.load(out_dir / "model.glb")
    module = _load_module(script)
    spec = module.ASSEMBLY_SPEC
    part_nodes = {p["name"]: p["nodes"] for p in meta["parts"]}

    for ps in spec.parts:
        cad_shape = place_shape(ps.builder(), ps.final_location, ps.final_rotation_deg)
        cad_bb = cad_shape.bounding_box()
        meshes = [scene.geometry[n] for n in part_nodes[ps.id]]
        combined = trimesh.util.concatenate(meshes) if len(meshes) > 1 else meshes[0]
        lo, hi = combined.bounds
        assert tuple(lo) == pytest.approx((cad_bb.min.X, cad_bb.min.Y, cad_bb.min.Z), abs=0.1)
        assert tuple(hi) == pytest.approx((cad_bb.max.X, cad_bb.max.Y, cad_bb.max.Z), abs=0.1)
