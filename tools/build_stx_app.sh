#!/bin/bash
# Build a StarlingX application tarball: helm package, tar and an md5 checksum
# file (sysinv checks *.md5). No Secret and no token is in it.
# Usage: tools/build_stx_app.sh [output folder, default $HOME] [app folder, default stx-app]
set -euo pipefail
ROOT=$(cd "$(dirname "$0")/.." && pwd)
OUT=${1:-$HOME}
APP=$ROOT/${2:-stx-app}
field() { awk -v k="$1:" '$1 == k {print $2}' "$APP/metadata.yaml"; }
TAR="$OUT/$(field app_name)-$(field app_version).tgz"
CHARTS=$(awk '$1 == "chart:" {print $2}' "$APP"/fluxcd-manifests/*/helmrelease.yaml)
WORK=$(mktemp -d)
trap 'rm -rf "$WORK"' EXIT
# StarlingX finds the images in the values merged with the static overrides
SCAN=""
for c in $CHARTS; do
    SCAN+=$(python3 "$ROOT/tools/stx_image_scan.py" "$ROOT/charts/$c/values.yaml" \
        "$APP/fluxcd-manifests/$c/$c-static-overrides.yaml")$'\n'
done
# StarlingX lints the chart with its default values on upload
for c in $CHARTS; do
    if ! LINT=$(helm lint "$ROOT/charts/$c" 2>&1); then
        echo "$LINT" >&2
        exit 1
    fi
done
# StarlingX publishes the chart to the repository named by helm_repo; Flux reads the URL
URL=$(awk '$1 == "url:" {print $2}' "$APP/fluxcd-manifests/base/helmrepository.yaml")
if [ "$(field helm_repo)" != "${URL##*/}" ]; then
    echo "metadata.yaml helm_repo '$(field helm_repo)' does not match the HelmRepository URL $URL" >&2
    exit 1
fi
cp -r "$APP/metadata.yaml" "$APP/fluxcd-manifests" "$WORK/"
for c in $CHARTS; do
    helm package "$ROOT/charts/$c" -d "$WORK/charts" > /dev/null
done
# The same patterns as the tarball tests, also inside the packed charts
mkdir "$WORK/scan"
for t in "$WORK"/charts/*.tgz; do tar -xmzf "$t" -C "$WORK/scan"; done
if grep -rlE 'BEGIN |stringData|password|^\s*token:|^kind: Secret' \
        "$WORK/metadata.yaml" "$WORK/fluxcd-manifests" "$WORK/scan" >&2; then
    echo "the files above can hold a secret" >&2
    exit 1
fi
rm -rf "$WORK/scan"
(cd "$WORK" && find metadata.yaml fluxcd-manifests charts -type f | sort | xargs md5sum > checksum.md5)
tar -czf "$TAR" -C "$WORK" --sort=name --owner=0 --group=0 --numeric-owner \
    metadata.yaml fluxcd-manifests charts checksum.md5
echo "$TAR"
tar -tzf "$TAR"
printf "%s" "$SCAN"
echo "helm lint with the chart default values: passed"
echo "helm_repo $(field helm_repo) matches the HelmRepository URL: passed"
echo "no Secret and no token in the tarball: passed"
