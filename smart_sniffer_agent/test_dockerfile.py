"""The Dockerfile ships the agent of the release it names.

SS_TAG picks both the Go agent binary and the rule modules. The agent must
never come from "latest", which changes under an app version that is
already out and makes a local rebuild ship whatever was newest that day.
"""

from __future__ import annotations

import hashlib
import re
import subprocess
from pathlib import Path

DOCKERFILE = Path(__file__).parent / "Dockerfile"


def _text() -> str:
    return DOCKERFILE.read_text(encoding="utf-8")


def _agent_run() -> str:
    """The RUN instruction that downloads the agent binary, continuation
    lines joined."""
    text = _text().replace("\\\n", " ")
    runs = [line for line in text.splitlines()
            if line.startswith("RUN ") and "smartha-agent" in line]
    assert len(runs) == 1, runs
    return runs[0]


def test_ss_tag_names_a_release_once():
    tags = re.findall(r"^ARG SS_TAG=(\S+)$", _text(), re.MULTILINE)
    assert len(tags) == 1, tags
    assert re.fullmatch(r"v\d+\.\d+\.\d+(-[0-9A-Za-z.]+)?", tags[0]), tags[0]


def test_agent_is_downloaded_from_the_ss_tag_release():
    run = _agent_run()
    urls = re.findall(r'RELEASE_URL="([^"]+)"', run)
    assert urls == [
        "https://github.com/DAB-LABS/smart-sniffer/releases/download/"
        "${SS_TAG}/smartha-agent-linux-${GO_ARCH}"
    ]
    assert 'curl -fSL -o /usr/bin/smartha-agent "${RELEASE_URL}"' in run


def test_nothing_comes_from_latest():
    assert "releases/latest" not in _text()


def test_ss_tag_is_set_before_the_agent_download():
    text = _text()
    assert text.index("ARG SS_TAG=") < text.index('RELEASE_URL="')


def test_rules_come_from_the_same_tag():
    assert re.search(
        r"^ARG SS_TARBALL=https://github\.com/DAB-LABS/smart-sniffer/archive/"
        r"\$\{SS_TAG\}\.tar\.gz$", _text(), re.MULTILINE)


# ── App 1.2.0: the published image (#15) ─────────────────────────────────────

CONFIG = Path(__file__).parent / "config.yaml"
BUILD = Path(__file__).parents[1] / ".github" / "workflows" / "build.yaml"


def test_ss_tag_is_a_release_not_a_pre_release():
    (tag,) = re.findall(r"^ARG SS_TAG=(\S+)$", _text(), re.MULTILINE)
    assert re.fullmatch(r"v\d+\.\d+\.\d+", tag), tag


def test_the_image_line_is_exactly_the_published_one():
    lines = [line for line in CONFIG.read_text(encoding="utf-8").splitlines()
             if line.startswith("image:")]
    assert lines == ['image: "ghcr.io/dab-labs/{arch}-smart-sniffer-agent"']


def test_the_image_matches_what_build_yaml_pushes():
    """config.yaml's image with {arch} filled is the name build.yaml tags."""
    (image,) = re.findall(r'^image: "([^"]+)"$', CONFIG.read_text(encoding="utf-8"), re.MULTILINE)
    build = BUILD.read_text(encoding="utf-8")
    pushed = set(re.findall(
        r"\$\{\{ env\.REGISTRY \}\}/(.+?):\$\{\{ steps\.version\.outputs\.version \}\}", build))
    assert pushed == {"dab-labs/${{ matrix.arch }}-smart-sniffer-agent"}
    assert image == "ghcr.io/" + next(iter(pushed)).replace("${{ matrix.arch }}", "{arch}")
    assert "REGISTRY: ghcr.io" in build


# ── Dev builds: the rules label says where the rules came from ──────────────


def _version_step() -> str:
    """The Dockerfile's VERSION lines, as one shell snippet."""
    lines = _text().splitlines()
    start = next(i for i, line in enumerate(lines) if 'VERSION="${SS_TAG}"' in line)
    end = next(i for i in range(start, len(lines)) if lines[i].strip() == "fi; \\")
    return "\n".join(line.rstrip(" \\") for line in lines[start:end + 1])


def _label(tmp_path, tag: str, tarball: str) -> str:
    archive = tmp_path / "rules.tar.gz"
    archive.write_bytes(b"not really a tarball\n")
    script = _version_step().replace("/tmp/smart-sniffer.tar.gz", str(archive)) + '\necho "${VERSION}"'
    out = subprocess.run(["sh", "-c", script], env={"SS_TAG": tag, "SS_TARBALL": tarball, "PATH": "/usr/bin:/bin"},
                         capture_output=True, text=True, check=True)
    return out.stdout.strip()


def test_a_store_build_says_its_tag(tmp_path):
    tag = "v1.4.0"
    assert _label(tmp_path, tag, f"https://github.com/DAB-LABS/smart-sniffer/archive/{tag}.tar.gz") == tag


def test_a_dev_build_with_another_tarball_says_so(tmp_path):
    label = _label(tmp_path, "v1.3.1", "http://10.0.10.7:8123/local/rules.tar.gz")
    short = hashlib.md5(b"not really a tarball\n").hexdigest()[:8]
    assert label == f"v1.3.1 + tarball {short}"


def test_the_label_is_written_after_the_tarball_is_read():
    text = _text()
    assert text.index('VERSION="${SS_TAG} + tarball') < text.index('rm -rf "${SRC}" /tmp/smart-sniffer.tar.gz')
    assert 'echo "${VERSION}" > /opt/ssrules/VERSION' in text
