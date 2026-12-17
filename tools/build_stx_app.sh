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
# StarlingX lints the chart with its default values on upload
if ! LINT=$(helm lint "$ROOT/charts/ocloud-telemetry-agent" 2>&1); then
    echo "$LINT" >&2
    exit 1
fi
# StarlingX publishes the chart to the repository named by helm_repo; Flux reads the URL
URL=$(awk '$1 == "url:" {print $2}' "$ROOT/stx-app/fluxcd-manifests/base/helmrepository.yaml")
if [ "$(field helm_repo)" != "${URL##*/}" ]; then
    echo "metadata.yaml helm_repo '$(field helm_repo)' does not match the HelmRepository URL $URL" >&2
    exit 1
fi
cp -r "$ROOT/stx-app/metadata.yaml" "$ROOT/stx-app/fluxcd-manifests" "$WORK/"
helm package "$ROOT/charts/ocloud-telemetry-agent" -d "$WORK/charts" > /dev/null
(cd "$WORK" && find metadata.yaml fluxcd-manifests charts -type f | sort | xargs md5sum > checksum.md5)
tar -czf "$TAR" -C "$WORK" --sort=name --owner=0 --group=0 --numeric-owner \
    metadata.yaml fluxcd-manifests charts checksum.md5
echo "$TAR"
tar -tzf "$TAR"
echo "helm lint with the chart default values: passed"
echo "helm_repo $(field helm_repo) matches the HelmRepository URL: passed"
