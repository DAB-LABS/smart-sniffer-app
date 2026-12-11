#!/usr/bin/env bash
# setup-dev.sh <dest> -- make a local copy of the App to run from /addons.
#
# Copies smart_sniffer_agent/ to <dest> (Alpine.js and Tailwind CSS are
# committed in web/) and deletes the copy's `image:` line, so Home Assistant
# builds the copy from source instead of pulling the published image. The
# tracked tree is never written to, and a destination inside this repository
# is refused.
#
# Then copy <dest> to your Home Assistant's /addons/ folder (for example
# /addons/smart_sniffer_dev) and install it from the Local apps section.
#
# Optional environment:
#   SS_TAG      the smart-sniffer release the copy's Dockerfile takes the agent
#               and the rule modules from (default: the Dockerfile's own)
#   SS_TARBALL  where the copy's Dockerfile downloads the rule modules from
#               (default: the SS_TAG archive), for testing unreleased rules
#   AGENT_SHA256_AMD64, AGENT_SHA256_ARM64
#               the agent binaries' sha256 for that SS_TAG (from its
#               checksums.txt); the build checks the download against them
#   SS_SKIP_AGENT_PIN=1
#               leave the pins out: the build still checks the release's
#               checksums.txt, and the rules label says "agent pin skipped".
#               Only when set explicitly; SS_TAG or SS_TARBALL alone never
#               skips the pin.
set -euo pipefail

usage() { echo "usage: $0 <dest>" >&2; exit 2; }
[ $# -eq 1 ] && [ -n "$1" ] || usage

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)"
SRC="${REPO}/smart_sniffer_agent"
DEST="$1"

mkdir -p "$DEST"
DEST="$(cd "$DEST" && pwd -P)"
case "${DEST}/" in
  "${REPO}/"*) echo "setup-dev.sh: ${DEST} is inside this repository; pick a folder outside it" >&2; exit 1 ;;
esac
if [ -n "$(ls -A "$DEST")" ]; then
  echo "setup-dev.sh: ${DEST} is not empty" >&2
  exit 1
fi

cp -R "${SRC}/." "${DEST}/"

# A local copy is built, never pulled: no image line.
sed -i.bak '/^image:/d' "${DEST}/config.yaml" && rm -f "${DEST}/config.yaml.bak"
if grep -q '^image:' "${DEST}/config.yaml"; then
  echo "setup-dev.sh: ${DEST}/config.yaml still has an image: line" >&2
  exit 1
fi

if [ -n "${SS_TAG:-}" ]; then
  sed -i.bak "s|^ARG SS_TAG=.*|ARG SS_TAG=${SS_TAG}|" "${DEST}/Dockerfile" && rm -f "${DEST}/Dockerfile.bak"
fi
if [ -n "${SS_TARBALL:-}" ]; then
  sed -i.bak "s|^ARG SS_TARBALL=.*|ARG SS_TARBALL=${SS_TARBALL}|" "${DEST}/Dockerfile" && rm -f "${DEST}/Dockerfile.bak"
fi
for arch in AMD64 ARM64; do
  var="AGENT_SHA256_${arch}"
  pin="${!var:-}"
  if [ -n "${pin}" ]; then
    case "${pin}" in
      *[!0-9a-f]*) echo "setup-dev.sh: AGENT_SHA256_${arch} is not a lowercase sha256" >&2; exit 1 ;;
    esac
    sed -i.bak "s|^ARG AGENT_SHA256_${arch}=.*|ARG AGENT_SHA256_${arch}=${pin}|" "${DEST}/Dockerfile" && rm -f "${DEST}/Dockerfile.bak"
  fi
done
if [ "${SS_SKIP_AGENT_PIN:-}" = "1" ]; then
  sed -i.bak "s|^ARG AGENT_PIN=.*|ARG AGENT_PIN=skip|" "${DEST}/Dockerfile" && rm -f "${DEST}/Dockerfile.bak"
  echo "  agent pin: skipped (the build checks the release's checksums.txt only)"
fi

echo ""
echo "Done: ${DEST} is a local copy with no image line."
echo "Copy it to your Home Assistant's /addons/ folder, then install it from Local apps."
