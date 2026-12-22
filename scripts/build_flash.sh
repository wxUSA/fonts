#!/usr/bin/env bash
# Build Flash from Sofia Sans (Sofia/) into dist/ as TTF, WOFF and WOFF2.
# Usage: scripts/build_flash.sh [release]   e.g. scripts/build_flash.sh v5.0.3
# Needs dist/WinterVariable.ttf, since Flash takes Winter's metrics.
# out: (optional) FLASH_OUT output directory, default dist
set -euo pipefail

cd "$(dirname "$0")/.."
release=${1:-}
args=(--out "${FLASH_OUT:-dist}")
[ -n "$release" ] && args+=(--release "$release")

python3 -I -B scripts/build_flash.py "${args[@]}"
