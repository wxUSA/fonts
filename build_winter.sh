#!/usr/bin/env bash
# Build Winter from Inter Variable into ./Winter (TTF, WOFF, WOFF2).
# Usage: ./build_winter.sh [release]   e.g. ./build_winter.sh v5.0.2
# out: (optional) WINTER_OUT output directory, default ./Winter
set -euo pipefail

cd "$(dirname "$0")"
release=${1:-}
args=(
	-i Inter
	-o "${WINTER_OUT:-Winter}"
	-r Inter/Winter
	--designer "Rasmus Andersson, modified by Katabatic Weather"
)
[ -n "$release" ] && args+=(--release "$release")

python3 process_fonts.py "${args[@]}"
