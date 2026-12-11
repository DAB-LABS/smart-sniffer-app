#!/bin/sh
# verify-download.sh <file> <name> <checksums.txt> <pin> [required|skip]
#
# Checks a file the image build downloaded, and fails the build when it does
# not match:
#   1. the sha256 that <checksums.txt> lists for <name>. That file comes from
#      the same GitHub release as the download, so it catches corruption in
#      transit, not tampering;
#   2. <pin>, a sha256 recorded in the Dockerfile next to SS_TAG. This is the
#      check that holds against a moved tag or a replaced release asset.
# "skip" (dev builds only, setup-dev.sh with SS_SKIP_AGENT_PIN=1) leaves out
# the pin and keeps the checksums.txt check.
set -eu

file=$1
name=$2
sums=$3
pin=$4
mode=${5:-required}

fail() {
    echo "verify: $*" >&2
    exit 1
}

case "$mode" in
    required|skip) ;;
    *) fail "unknown pin mode '$mode' (required or skip)" ;;
esac
[ -f "$file" ] || fail "$file is missing"
[ -f "$sums" ] || fail "$sums is missing"

got=$(sha256sum "$file" | cut -d' ' -f1)
listed=$(awk -v n="$name" '$2 == n || $2 == "*" n { print $1; exit }' "$sums")
[ -n "$listed" ] || fail "$name is not listed in checksums.txt"
[ "$got" = "$listed" ] || fail "$name sha256 $got does not match checksums.txt ($listed)"

if [ "$mode" = skip ]; then
    echo "verify: $name matches checksums.txt; pin skipped (dev build)"
    exit 0
fi

case "$pin" in
    "" | *[!0-9a-f]*) fail "no sha256 recorded for $name; record it next to SS_TAG in the Dockerfile" ;;
esac
[ "${#pin}" -eq 64 ] || fail "the sha256 recorded for $name is not 64 hex digits"
[ "$got" = "$pin" ] || fail "$name sha256 $got does not match the recorded $pin"
echo "verify: $name sha256 $got matches checksums.txt and the recorded pin"
