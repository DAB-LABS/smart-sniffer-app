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
    assert re.findall(r'RELEASE="([^"]+)"', run) == [
        "https://github.com/DAB-LABS/smart-sniffer/releases/download/${SS_TAG}"]
    assert re.findall(r'RELEASE_URL="([^"]+)"', run) == ["${RELEASE}/smartha-agent-linux-${GO_ARCH}"]
    assert 'curl -fSL -o /usr/bin/smartha-agent "${RELEASE_URL}"' in run
    assert 'curl -fSL -o /tmp/agent-checksums.txt "${RELEASE}/checksums.txt"' in run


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
    ends = [i for i in range(start, len(lines)) if lines[i].strip() == "fi; \\"]
    end = ends[1]  # the tarball, then the agent pin
    return "\n".join(line.rstrip(" \\") for line in lines[start:end + 1])


def _label(tmp_path, tag: str, tarball: str, pin: str = "required") -> str:
    archive = tmp_path / "rules.tar.gz"
    archive.write_bytes(b"not really a tarball\n")
    script = _version_step().replace("/tmp/smart-sniffer.tar.gz", str(archive)) + '\necho "${VERSION}"'
    out = subprocess.run(["sh", "-c", script],
                         env={"SS_TAG": tag, "SS_TARBALL": tarball, "AGENT_PIN": pin, "PATH": "/usr/bin:/bin"},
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


def test_a_dev_build_without_the_agent_pin_says_so(tmp_path):
    label = _label(tmp_path, "v1.3.1", "http://10.0.10.7:8123/local/rules.tar.gz", pin="skip")
    short = hashlib.md5(b"not really a tarball\n").hexdigest()[:8]
    assert label == f"v1.3.1 + tarball {short}, agent pin skipped"
    assert _label(tmp_path, "v1.4.0", "https://github.com/DAB-LABS/smart-sniffer/archive/v1.4.0.tar.gz",
                  pin="skip") == "v1.4.0, agent pin skipped"


# ── App 1.2.0: the image build verifies what it downloads ───────────────────
#
# The agent binary is checked against the release's checksums.txt and against
# the sha256 recorded next to SS_TAG (verify-download.sh). These tests run the
# Dockerfile's own agent step, with curl and uname stood in by small scripts
# that hand out fixture files.

VERIFY = Path(__file__).parent / "verify-download.sh"
GOOD = b"\x7fELF stand-in agent binary\n"
GOOD_SHA = hashlib.sha256(GOOD).hexdigest()
OTHER_SHA = hashlib.sha256(b"something else").hexdigest()


def _fake_release(tmp_path, binary: bytes, listed: str, name="smartha-agent-linux-amd64"):
    release = tmp_path / "release"
    release.mkdir(exist_ok=True)
    (release / name).write_bytes(binary)
    (release / "checksums.txt").write_text(f"{listed}  {name}\n{OTHER_SHA}  smartha-agent-windows-amd64.exe\n")
    return release


def _run_agent_step(tmp_path, arch="x86_64", pins=None, mode="required", tag="v1.4.0"):
    """The Dockerfile's agent RUN step, run with sh: downloads come from the
    fake release, the binary and checksums land in tmp_path."""
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir(exist_ok=True)
    (bin_dir / "uname").write_text(f"#!/bin/sh\necho {arch}\n")
    (bin_dir / "curl").write_text(
        '#!/bin/sh\n# curl -fSL -o OUT URL: the file named by the URL, from the fake release\n'
        f'cp "{tmp_path}/release/$(basename "$4")" "$3"\n')
    (bin_dir / "verify-download").write_text(f'#!/bin/sh\nexec sh "{VERIFY}" "$@"\n')
    for f in bin_dir.iterdir():
        f.chmod(0o755)
    body = _agent_run()[len("RUN "):]
    body = body.replace("/usr/bin/smartha-agent", str(tmp_path / "agent"))
    body = body.replace("/tmp/agent-checksums.txt", str(tmp_path / "sums.txt"))
    env = {"PATH": f"{bin_dir}:/usr/bin:/bin", "SS_TAG": tag, "AGENT_PIN": mode,
           "AGENT_SHA256_AMD64": "", "AGENT_SHA256_ARM64": "", **(pins or {})}
    return subprocess.run(["sh", "-c", body], env=env, capture_output=True, text=True)


def test_the_agent_step_passes_on_the_right_hash(tmp_path):
    _fake_release(tmp_path, GOOD, GOOD_SHA)
    result = _run_agent_step(tmp_path, pins={"AGENT_SHA256_AMD64": GOOD_SHA})
    assert result.returncode == 0, result.stderr
    assert "matches checksums.txt and the recorded pin" in result.stdout
    assert (tmp_path / "agent").read_bytes() == GOOD


def test_the_agent_step_uses_the_pin_of_its_architecture(tmp_path):
    _fake_release(tmp_path, GOOD, GOOD_SHA, name="smartha-agent-linux-arm64")
    ok = _run_agent_step(tmp_path, arch="aarch64", pins={"AGENT_SHA256_ARM64": GOOD_SHA, "AGENT_SHA256_AMD64": OTHER_SHA})
    assert ok.returncode == 0, ok.stderr
    bad = _run_agent_step(tmp_path, arch="aarch64", pins={"AGENT_SHA256_ARM64": OTHER_SHA, "AGENT_SHA256_AMD64": GOOD_SHA})
    assert bad.returncode != 0 and "does not match the recorded" in bad.stderr


def test_the_agent_step_fails_on_a_wrong_pin(tmp_path):
    _fake_release(tmp_path, GOOD, GOOD_SHA)
    result = _run_agent_step(tmp_path, pins={"AGENT_SHA256_AMD64": OTHER_SHA})
    assert result.returncode != 0
    assert "does not match the recorded" in result.stderr


def test_the_agent_step_fails_when_checksums_txt_disagrees(tmp_path):
    # A binary replaced in transit: checksums.txt lists another hash.
    _fake_release(tmp_path, GOOD, OTHER_SHA)
    result = _run_agent_step(tmp_path, pins={"AGENT_SHA256_AMD64": GOOD_SHA})
    assert result.returncode != 0 and "does not match checksums.txt" in result.stderr


def test_the_agent_step_fails_without_a_recorded_pin(tmp_path):
    _fake_release(tmp_path, GOOD, GOOD_SHA)
    result = _run_agent_step(tmp_path)
    assert result.returncode != 0 and "no sha256 recorded" in result.stderr


def test_a_dev_build_may_skip_the_pin_but_not_checksums_txt(tmp_path):
    _fake_release(tmp_path, GOOD, GOOD_SHA)
    ok = _run_agent_step(tmp_path, mode="skip")
    assert ok.returncode == 0, ok.stderr
    assert "pin skipped (dev build)" in ok.stdout
    _fake_release(tmp_path, GOOD, OTHER_SHA)
    bad = _run_agent_step(tmp_path, mode="skip")
    assert bad.returncode != 0 and "does not match checksums.txt" in bad.stderr


def test_the_verify_script_refuses_odd_input(tmp_path):
    binary = tmp_path / "agent"
    binary.write_bytes(GOOD)
    sums = tmp_path / "sums.txt"
    sums.write_text(f"{GOOD_SHA}  smartha-agent-linux-amd64\n")

    def verify(*args):
        return subprocess.run(["sh", str(VERIFY), *map(str, args)], capture_output=True, text=True)

    assert verify(binary, "smartha-agent-linux-amd64", sums, GOOD_SHA).returncode == 0
    assert "not listed" in verify(binary, "smartha-agent-linux-arm64", sums, GOOD_SHA).stderr
    assert "64 hex" in verify(binary, "smartha-agent-linux-amd64", sums, GOOD_SHA[:40]).stderr
    assert "no sha256 recorded" in verify(binary, "smartha-agent-linux-amd64", sums, GOOD_SHA.upper()).stderr
    assert "unknown pin mode" in verify(binary, "smartha-agent-linux-amd64", sums, "", "off").stderr


def test_a_store_build_requires_the_pin():
    text = _text()
    assert re.findall(r"^ARG AGENT_PIN=(\S+)$", text, re.MULTILINE) == ["required"]
    for arch in ("AMD64", "ARM64"):
        (value,) = re.findall(rf"^ARG AGENT_SHA256_{arch}=(\S*)$", text, re.MULTILINE)
        # Empty until the SS_TAG release exists; then its sha256, which the
        # release check in build.yaml requires on a tag.
        assert value == "" or re.fullmatch(r"[0-9a-f]{64}", value), value
    assert text.index("ARG AGENT_SHA256_AMD64") < text.index("COPY verify-download.sh")
    assert "COPY verify-download.sh /usr/local/bin/verify-download" in text
    # A tag is refused before anything is built when the pins are missing.
    workflow = (Path(__file__).parents[1] / ".github" / "workflows" / "build.yaml").read_text(encoding="utf-8")
    assert "^ARG AGENT_SHA256_${arch}=[0-9a-f]{64}$" in workflow


def test_the_base_image_is_pinned_by_digest():
    froms = re.findall(r"^FROM (\S+)$", _text(), re.MULTILINE)
    assert len(froms) == 1
    image, _, digest = froms[0].partition("@")
    assert image == "ghcr.io/home-assistant/base:3.24-2026.08.0"
    assert re.fullmatch(r"sha256:[0-9a-f]{64}", digest), digest


# Alpine.js 3.17.6 (the 3.x that alpinejs@3 resolved to on 2026-12-11, the
# same file as the npm package's dist/cdn.min.js) and the Tailwind CSS 3.4.17
# Play CDN script, committed instead of fetched at build time.
WEB = Path(__file__).parent / "web"
PAGE_FILES = {
    "alpine.min.js": ("ec12bbfe1107631b4947819a300ba3a10d648ce440902b66e791f97c044c23fe", b'version:"3.17.6"'),
    "tailwind.min.js": ("176e894661aa9cdc9a5cba6c720044cbbf7b8bd80d1c9a142a7c24b1b6c50d15", b'"3.4.17"'),
}


def test_the_page_scripts_are_committed_and_pinned():
    for name, (sha, marker) in PAGE_FILES.items():
        data = (WEB / name).read_bytes()
        assert not data.startswith(b"// PLACEHOLDER"), name
        assert hashlib.sha256(data).hexdigest() == sha, name
        assert marker in data, name


def test_the_build_fetches_nothing_for_the_page():
    text = _text()
    assert "jsdelivr" not in text and "cdn.tailwindcss.com" not in text
    assert "PLACEHOLDER" not in text


BUILD_YAML = Path(__file__).parents[1] / ".github" / "workflows" / "build.yaml"


def test_every_action_is_pinned_by_commit():
    uses = re.findall(r"^\s*(?:- )?uses: (\S+)(.*)$", BUILD_YAML.read_text(encoding="utf-8"), re.MULTILINE)
    assert uses
    for ref, comment in uses:
        name, _, sha = ref.partition("@")
        assert re.fullmatch(r"[0-9a-f]{40}", sha), ref
        assert re.fullmatch(r" # v\d+\.\d+\.\d+", comment), (ref, comment)


# ── App 1.2.0: images are pushed only after the owner approves ──────────────


def test_only_the_publish_job_pushes_and_it_waits_for_the_owner():
    import yaml

    workflow = yaml.safe_load(BUILD_YAML.read_text(encoding="utf-8"))
    assert workflow["permissions"] == {"contents": "read"}
    jobs = workflow["jobs"]
    assert set(jobs) == {"build", "lint", "publish"}
    publish = jobs["publish"]
    assert publish["environment"] == "release"
    assert publish["needs"] == ["build", "lint"]
    assert publish["if"] == "github.event_name == 'push' && startsWith(github.ref, 'refs/tags/v')"
    assert publish["permissions"] == {"contents": "read", "packages": "write"}
    for name in ("build", "lint"):
        job = jobs[name]
        assert "environment" not in job, name
        assert "packages" not in (job.get("permissions") or {}), name
        for step in job["steps"]:
            assert "login-action" not in str(step.get("uses")), name
            assert step.get("with", {}).get("push") in (None, False), name
    pushes = [s for s in publish["steps"] if s.get("with", {}).get("push") is True]
    assert len(pushes) == 1
    names = [s.get("name") for s in publish["steps"]]
    assert names.index("Refuse to overwrite a published version") < names.index("Push image")
    # The tag and agent hash checks run in the build job, before any approval.
    build_names = [s.get("name") for s in jobs["build"]["steps"]]
    assert {"Check the tag names the version", "Check the agent hashes are recorded"} <= set(build_names)
