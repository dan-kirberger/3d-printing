"""Validation tests for CircuitPython firmware manifests and Python syntax."""

from __future__ import annotations

import ast
import json
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
FIRMWARE_DIR = REPO_ROOT / "firmware"


def test_firmware_manifests_are_valid() -> None:
    manifests = sorted(FIRMWARE_DIR.glob("*/manifest.json"))
    assert manifests, "Expected at least one firmware manifest.json"

    for manifest_path in manifests:
        data = json.loads(manifest_path.read_text(encoding="utf-8"))
        assert isinstance(data.get("name"), str) and data["name"].strip(), manifest_path
        assert isinstance(data.get("board"), str) and data["board"].strip(), manifest_path
        assert data["board"] == data["board"].lower(), f"Board slug should be lowercase: {manifest_path}"
        assert isinstance(data.get("libs"), list), manifest_path
        assert all(isinstance(lib, str) and lib.strip() for lib in data["libs"]), manifest_path
        assert isinstance(data.get("files"), list) and data["files"], manifest_path
        assert all(isinstance(f, str) and f.strip() for f in data["files"]), manifest_path


def test_firmware_python_files_parse_cleanly() -> None:
    py_files = sorted(FIRMWARE_DIR.rglob("*.py"))
    assert py_files, "Expected at least one firmware Python source file"

    for py_path in py_files:
        source = py_path.read_text(encoding="utf-8")
        ast.parse(source, filename=str(py_path))
