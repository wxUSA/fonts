#!/usr/bin/env bash
# Build Winter from Inter Variable (Inter/) into dist/ as TTF, WOFF and WOFF2.
# Usage: scripts/build_winter.sh [release]   e.g. scripts/build_winter.sh v5.0.3
# out: (optional) WINTER_OUT output directory, default dist
set -euo pipefail

cd "$(dirname "$0")/.."
release=${1:-}
args=(
	-i Inter
	-o "${WINTER_OUT:-dist}"
	-r Inter/Winter
	--designer "Rasmus Andersson, modified by Katabatic Weather"
)
[ -n "$release" ] && args+=(--release "$release")

python3 scripts/process_fonts.py "${args[@]}"
