#!/bin/sh
# Image entry point: run one DVC target in the state directory.
# Usage: entrypoint.sh <dvc repro target>, e.g. select@2026 or evaluate.
set -eu
src=${PHOTOBOOK_SRC:-/opt/photobook}
state=${PHOTOBOOK_STATE:-/state}
[ "$#" -ge 1 ] || { echo "usage: <dvc target>, e.g. select@2026" >&2; exit 2; }
cd "$state"
if [ ! -f params.yaml ]; then
	echo "photobook: $state/params.yaml is missing; template: $src/params.yaml" >&2
	exit 2
fi
if [ ! -s export/manifest.tsv ]; then
	echo "photobook: $state/export/manifest.tsv is missing or empty" >&2
	exit 2
fi
[ -d .dvc ] || dvc init --no-scm --quiet
cp "$src/dvc.yaml" dvc.yaml
rm -rf params scripts
cp -R "$src/params" "$src/scripts" .
dvc repro "$@"
echo "photobook: done $*"
