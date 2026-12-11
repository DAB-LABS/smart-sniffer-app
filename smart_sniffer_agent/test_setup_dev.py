"""setup-dev.sh <dest> (App 1.2.0): a local copy to run from /addons, built
from source. The copy has no image: line; the tracked config.yaml keeps its
own; a destination inside the repository is refused. No network: Alpine.js and
Tailwind CSS are committed in web/. The agent pin is left out only when
SS_SKIP_AGENT_PIN=1 is set."""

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
PIN = "3239759a4930b0fad4910a34a13ddc3f607192b6fa3129b2b169f7d687affeaa"

pytestmark = pytest.mark.skipif(shutil.which("bash") is None, reason="needs bash")


def _md5(path: Path) -> str:
    return hashlib.md5(path.read_bytes()).hexdigest()


def _run(dest, **env):
    clean = {k: v for k, v in os.environ.items()
             if k not in ("SS_TAG", "SS_TARBALL", "SS_SKIP_AGENT_PIN", "AGENT_SHA256_AMD64", "AGENT_SHA256_ARM64")}
    return subprocess.run(["bash", str(SCRIPT), str(dest)], capture_output=True, text=True,
                          env={**clean, **env})


def test_the_copy_has_no_image_line_and_the_tracked_tree_is_untouched(tmp_path):
    tracked = APP / "config.yaml"
    before = {p: _md5(p) for p in (tracked, APP / "Dockerfile", APP / "web" / "alpine.min.js")}
    dest = tmp_path / "copy"
    result = _run(dest)
    assert result.returncode == 0, result.stderr
    copy = (dest / "config.yaml").read_text()
    assert not [line for line in copy.splitlines() if line.startswith("image:")]
    # The committed Alpine.js and Tailwind CSS come along as they are.
    for name in ("alpine.min.js", "tailwind.min.js"):
        assert _md5(dest / "web" / name) == _md5(APP / "web" / name)
    assert (dest / "Dockerfile").read_text() == (APP / "Dockerfile").read_text()
    assert {p: _md5(p) for p in before} == before
    assert tracked.read_text().splitlines().count(IMAGE) == 1


def test_a_destination_inside_the_repository_is_refused(tmp_path):
    for inside in (REPO / "dev-copy-test", APP / "x"):
        result = _run(inside)
        assert result.returncode != 0 and "inside this repository" in result.stderr
        if inside.exists():
            inside.rmdir()


def test_a_folder_that_is_not_empty_is_refused(tmp_path):
    dest = tmp_path / "copy"
    dest.mkdir()
    (dest / "keep.txt").write_text("x")
    result = _run(dest)
    assert result.returncode != 0 and "not empty" in result.stderr
    assert sorted(p.name for p in dest.iterdir()) == ["keep.txt"]


def test_unreleased_rules_for_a_bench_keep_the_agent_pin(tmp_path):
    dest = tmp_path / "copy"
    result = _run(dest, SS_TAG="v1.3.1", SS_TARBALL="http://10.0.10.7:8765/rules.tar.gz")
    assert result.returncode == 0, result.stderr
    dockerfile = (dest / "Dockerfile").read_text()
    assert "\nARG SS_TAG=v1.3.1\n" in dockerfile
    assert "\nARG SS_TARBALL=http://10.0.10.7:8765/rules.tar.gz\n" in dockerfile
    # SS_TAG and SS_TARBALL alone never skip the pin.
    assert "\nARG AGENT_PIN=required\n" in dockerfile
    assert "ARG SS_TAG=v1.4.0" in (APP / "Dockerfile").read_text()


def test_agent_hashes_for_another_tag(tmp_path):
    dest = tmp_path / "copy"
    result = _run(dest, SS_TAG="v1.3.1", AGENT_SHA256_AMD64=PIN)
    assert result.returncode == 0, result.stderr
    dockerfile = (dest / "Dockerfile").read_text()
    assert f"\nARG AGENT_SHA256_AMD64={PIN}\n" in dockerfile
    assert "\nARG AGENT_PIN=required\n" in dockerfile


def test_a_hash_that_is_not_a_sha256_is_refused(tmp_path):
    result = _run(tmp_path / "copy", AGENT_SHA256_ARM64="not-a-hash; rm -rf /")
    assert result.returncode != 0 and "not a lowercase sha256" in result.stderr


def test_the_pin_is_skipped_only_when_asked(tmp_path):
    dest = tmp_path / "copy"
    result = _run(dest, SS_TAG="v1.3.1", SS_SKIP_AGENT_PIN="1")
    assert result.returncode == 0, result.stderr
    assert "agent pin: skipped" in result.stdout
    assert "\nARG AGENT_PIN=skip\n" in (dest / "Dockerfile").read_text()
    other = tmp_path / "other"
    assert _run(other, SS_SKIP_AGENT_PIN="yes").returncode == 0
    assert "\nARG AGENT_PIN=required\n" in (other / "Dockerfile").read_text()


def test_no_arguments_is_usage():
    result = subprocess.run(["bash", str(SCRIPT)], capture_output=True, text=True)
    assert result.returncode == 2 and "usage" in result.stderr
