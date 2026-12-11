#!/usr/bin/env bash
# setup-dev.sh <dest> -- make a local copy of the App to run from /addons.
#
# Copies smart_sniffer_agent/ to <dest>, puts Alpine.js and Tailwind CSS into
# the copy, and deletes the copy's `image:` line, so Home Assistant builds the
# copy from source instead of pulling the published image. The tracked tree
# is never written to, and a destination inside this repository is refused.
#
# Then copy <dest> to your Home Assistant's /addons/ folder (for example
# /addons/smart_sniffer_dev) and install it from the Local apps section.
#
# Optional environment:
#   VENDOR_DIR  a folder with alpine.min.js and tailwind.min.js to use instead
#               of downloading them
#   SS_TAG      the smart-sniffer release the copy's Dockerfile takes the agent
#               and the rule modules from (default: the Dockerfile's own)
#   SS_TARBALL  where the copy's Dockerfile downloads the rule modules from
#               (default: the SS_TAG archive), for testing unreleased rules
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

for js in alpine.min.js tailwind.min.js; do
  if [ -n "${VENDOR_DIR:-}" ]; then
    cp "${VENDOR_DIR}/${js}" "${DEST}/web/${js}"
  elif [ "$js" = alpine.min.js ]; then
    curl -fSL -o "${DEST}/web/${js}" "https://cdn.jsdelivr.net/npm/alpinejs@3/dist/cdn.min.js"
  else
    curl -fSL -o "${DEST}/web/${js}" "https://cdn.tailwindcss.com/3.4.17"
  fi
  echo "  ${js}: $(wc -c < "${DEST}/web/${js}") bytes"
done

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

echo ""
echo "Done: ${DEST} is a local copy with no image line."
echo "Copy it to your Home Assistant's /addons/ folder, then install it from Local apps."
