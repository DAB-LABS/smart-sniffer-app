# Home Assistant base image, pinned by digest: tag 3.24-2026.08.0, whose
# multi-platform index covers linux/amd64 and linux/arm64, so a single FROM
# covers both supported architectures and a moved tag cannot change the
# image. To update: take the new tag's index digest (the
# Docker-Content-Digest of its manifest list), check both platforms are
# listed, and replace tag and digest together.
#
# This replaces the former `ARG BUILD_FROM` / `FROM ${BUILD_FROM}` pair fed
# by build.yaml. Supervisor stopped supplying BUILD_FROM by default in
# 2026.04.0, so relying on it would break the build once build.yaml is gone.
# See https://developers.home-assistant.io/blog/2026/04/02/builder-migration
FROM ghcr.io/home-assistant/base:3.24-2026.08.0@sha256:93ef607824e3f27e868f11b10938283a98bf880ed57bcf8eaa81c6c2d521f6f5

# Install runtime dependencies
# - smartmontools: smartctl for reading SMART data from host drives
# - python3: the web UI proxy server
# - curl: downloading the Go agent binary and the smart-sniffer tarball
RUN apk add --no-cache \
    smartmontools \
    python3 \
    curl \
    libc6-compat

# The smart-sniffer release this app version is built against. It picks both
# the Go agent binary and the integration's rule modules below, so the app
# always ships the agent of the version it names (never "latest"). SS_TAG is
# bumped with each app release.
ARG SS_TAG=v1.4.0

# The sha256 of the SS_TAG release's agent binaries, one per architecture.
# Recorded when SS_TAG moves: take them from the release's checksums.txt and
# check them against the downloaded binaries. A build whose download does not
# match, or that has no hash recorded here, fails (verify-download.sh). These
# pins hold against a moved tag or a replaced asset; the release's own
# checksums.txt, checked as well, catches corruption, not tampering.
ARG AGENT_SHA256_AMD64=8b2f9370397dc780d66abdf7d18272cc65b3b721cc9f182fab7f89bdfa200c75
ARG AGENT_SHA256_ARM64=3fa418cfe2f33acc76a5fc7ef228ea7b92706783d1e49242947e4e1396fe3dcc
# Dev builds only: setup-dev.sh with SS_SKIP_AGENT_PIN=1 sets "skip", which
# leaves out the pins (the checksums.txt check stays) and says so in the
# rules label. A store build always uses "required".
ARG AGENT_PIN=required

# Download the Go agent binary from the SS_TAG release and verify it.
# Architecture is detected from the running container via uname -m, which works
# for local builds, Supervisor builds, and CI alike without needing a build arg.
# CACHE_BUST changes with each app version to force a fresh binary download.
# The build stops when SS_TAG does not name a release (empty, "latest", a
# branch); test_dockerfile.py fails if the URL is not the SS_TAG release.
ARG CACHE_BUST=1
COPY verify-download.sh /usr/local/bin/verify-download
RUN ARCH=$(uname -m) && \
    case "$ARCH" in \
        x86_64)  GO_ARCH="amd64"; PIN="${AGENT_SHA256_AMD64}" ;; \
        aarch64) GO_ARCH="arm64"; PIN="${AGENT_SHA256_ARM64}" ;; \
        *)       echo "Unsupported architecture: $ARCH" && exit 1 ;; \
    esac && \
    case "${SS_TAG}" in \
        v[0-9]*) ;; \
        *)       echo "SS_TAG must name a release, got: ${SS_TAG}" && exit 1 ;; \
    esac && \
    RELEASE="https://github.com/DAB-LABS/smart-sniffer/releases/download/${SS_TAG}" && \
    RELEASE_URL="${RELEASE}/smartha-agent-linux-${GO_ARCH}" && \
    echo "Downloading agent binary from: ${RELEASE_URL}" && \
    curl -fSL -o /usr/bin/smartha-agent "${RELEASE_URL}" && \
    curl -fSL -o /tmp/agent-checksums.txt "${RELEASE}/checksums.txt" && \
    verify-download /usr/bin/smartha-agent "smartha-agent-linux-${GO_ARCH}" \
        /tmp/agent-checksums.txt "${PIN}" "${AGENT_PIN}" && \
    rm -f /tmp/agent-checksums.txt && \
    chmod +x /usr/bin/smartha-agent

# The integration's rule modules, from the smart-sniffer tag this app version
# is built against (SS_TAG, above; or, while testing, a branch). The proxy runs
# the rules for the page's verdicts. SS_TARBALL can
# point a local build at another copy; VERSION then says so ("<tag> + tarball
# <first 8 of its md5>"), so the page and the log never claim the tag. Replicas moved into the integration,
# so no replica agent or replica file is taken any more.
#
# attention.py, devstat.py, extract.py, pool_health.py and const.py import
# nothing from Home Assistant. They go in custom_components/smart_sniffer/
# with no package __init__.py of their own; the proxy registers that package
# itself so their relative imports resolve without the integration's
# __init__ (which needs Home Assistant).
ARG SS_TARBALL=https://github.com/DAB-LABS/smart-sniffer/archive/${SS_TAG}.tar.gz
RUN set -e; \
    SRC=/tmp/smart-sniffer; \
    RULES_DIR=/opt/ssrules/custom_components; \
    echo "Downloading smart-sniffer ${SS_TAG} from ${SS_TARBALL}"; \
    mkdir -p "${SRC}" "${RULES_DIR}/smart_sniffer"; \
    curl -fSL -o /tmp/smart-sniffer.tar.gz "${SS_TARBALL}"; \
    tar -xzf /tmp/smart-sniffer.tar.gz -C "${SRC}" --strip-components=1; \
    : > "${RULES_DIR}/__init__.py"; \
    for f in attention devstat extract pool_health const; do \
      cp "${SRC}/custom_components/smart_sniffer/${f}.py" "${RULES_DIR}/smart_sniffer/"; \
    done; \
    VERSION="${SS_TAG}"; \
    if [ "${SS_TARBALL}" != "https://github.com/DAB-LABS/smart-sniffer/archive/${SS_TAG}.tar.gz" ]; then \
      VERSION="${SS_TAG} + tarball $(md5sum /tmp/smart-sniffer.tar.gz | cut -c1-8)"; \
    fi; \
    if [ "${AGENT_PIN}" = "skip" ]; then \
      VERSION="${VERSION}, agent pin skipped"; \
    fi; \
    rm -rf "${SRC}" /tmp/smart-sniffer.tar.gz; \
    echo "${VERSION}" > /opt/ssrules/VERSION; \
    python3 -m py_compile "${RULES_DIR}"/smart_sniffer/*.py

# Copy the web UI. Alpine.js 3.17.6 and Tailwind CSS 3.4.17 are committed in
# web/ (sha256 in test_dockerfile.py), so the build fetches nothing for the
# page.
COPY web/ /opt/web/

# Copy the startup script, and the mount finder it runs for disk space
COPY run.sh /
COPY mounts.py /opt/mounts.py
RUN chmod +x /run.sh

# The HA base image provides ENTRYPOINT ["/init"] (s6-overlay).
# CMD tells s6-overlay what to run as the main service.
CMD [ "/run.sh" ]
