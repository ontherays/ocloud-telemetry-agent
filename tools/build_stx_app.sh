#!/bin/bash
# Build the StarlingX application tarball: helm package, tar and an md5 checksum
# file (sysinv checks *.md5). The token Secret is not in it.
# Usage: tools/build_stx_app.sh [output folder, default $HOME]
set -euo pipefail
ROOT=$(cd "$(dirname "$0")/.." && pwd)
OUT=${1:-$HOME}
field() { awk -v k="$1:" '$1 == k {print $2}' "$ROOT/stx-app/metadata.yaml"; }
TAR="$OUT/$(field app_name)-$(field app_version).tgz"
WORK=$(mktemp -d)
trap 'rm -rf "$WORK"' EXIT
cp -r "$ROOT/stx-app/metadata.yaml" "$ROOT/stx-app/fluxcd-manifests" "$WORK/"
helm package "$ROOT/charts/ocloud-telemetry-agent" -d "$WORK/charts" > /dev/null
(cd "$WORK" && find metadata.yaml fluxcd-manifests charts -type f | sort | xargs md5sum > checksum.md5)
tar -czf "$TAR" -C "$WORK" --sort=name --owner=0 --group=0 --numeric-owner \
    metadata.yaml fluxcd-manifests charts checksum.md5
echo "$TAR"
tar -tzf "$TAR"
