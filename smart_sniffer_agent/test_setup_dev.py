"""setup-dev.sh <dest> (App 1.2.0): a local copy to run from /addons, built
from source. The copy has no image: line; the tracked config.yaml keeps its
own; a destination inside the repository is refused. No network: the
JavaScript comes from VENDOR_DIR."""

from __future__ import annotations

import hashlib
import os
import shutil
import subprocess
from pathlib import Path

import pytest

APP = Path(__file__).resolve().parent
REPO = APP.parent
SCRIPT = REPO / "setup-dev.sh"
IMAGE = 'image: "ghcr.io/dab-labs/{arch}-smart-sniffer-agent"'

pytestmark = pytest.mark.skipif(shutil.which("bash") is None, reason="needs bash")


def _md5(path: Path) -> str:
    return hashlib.md5(path.read_bytes()).hexdigest()


@pytest.fixture
def vendor(tmp_path):
    folder = tmp_path / "vendor"
    folder.mkdir()
    (folder / "alpine.min.js").write_text("/* alpine */\n")
    (folder / "tailwind.min.js").write_text("/* tailwind */\n")
    return folder


def _run(dest, vendor, **env):
    return subprocess.run(["bash", str(SCRIPT), str(dest)], capture_output=True, text=True,
                          env={**os.environ, "VENDOR_DIR": str(vendor), **env})


def test_the_copy_has_no_image_line_and_the_tracked_tree_is_untouched(tmp_path, vendor):
    tracked = APP / "config.yaml"
    before = {p: _md5(p) for p in (tracked, APP / "Dockerfile", APP / "web" / "alpine.min.js")}
    dest = tmp_path / "copy"
    result = _run(dest, vendor)
    assert result.returncode == 0, result.stderr
    copy = (dest / "config.yaml").read_text()
    assert not [line for line in copy.splitlines() if line.startswith("image:")]
    assert (dest / "web" / "alpine.min.js").read_text() == "/* alpine */\n"
    assert (dest / "web" / "tailwind.min.js").read_text() == "/* tailwind */\n"
    assert (dest / "Dockerfile").read_text() == (APP / "Dockerfile").read_text()
    assert {p: _md5(p) for p in before} == before
    assert tracked.read_text().splitlines().count(IMAGE) == 1


def test_a_destination_inside_the_repository_is_refused(tmp_path, vendor):
    for inside in (REPO / "dev-copy-test", APP / "x"):
        result = _run(inside, vendor)
        assert result.returncode != 0 and "inside this repository" in result.stderr
        if inside.exists():
            inside.rmdir()


def test_a_folder_that_is_not_empty_is_refused(tmp_path, vendor):
    dest = tmp_path / "copy"
    dest.mkdir()
    (dest / "keep.txt").write_text("x")
    result = _run(dest, vendor)
    assert result.returncode != 0 and "not empty" in result.stderr
    assert sorted(p.name for p in dest.iterdir()) == ["keep.txt"]


def test_unreleased_rules_for_a_bench(tmp_path, vendor):
    dest = tmp_path / "copy"
    result = _run(dest, vendor, SS_TAG="v1.3.1", SS_TARBALL="http://10.0.10.7:8765/rules.tar.gz")
    assert result.returncode == 0, result.stderr
    dockerfile = (dest / "Dockerfile").read_text()
    assert "\nARG SS_TAG=v1.3.1\n" in dockerfile
    assert "\nARG SS_TARBALL=http://10.0.10.7:8765/rules.tar.gz\n" in dockerfile
    assert "ARG SS_TAG=v1.4.0" in (APP / "Dockerfile").read_text()


def test_no_arguments_is_usage():
    result = subprocess.run(["bash", str(SCRIPT)], capture_output=True, text=True)
    assert result.returncode == 2 and "usage" in result.stderr
