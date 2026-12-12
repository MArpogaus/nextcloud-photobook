#!/bin/sh
set -eu
src=${PHOTOBOOK_SRC:-/opt/photobook}
state=${PHOTOBOOK_STATE:-/state}
[ "$#" -ge 1 ] || { echo "usage: <year> or evaluate" >&2; exit 2; }
cd "$state"
if [ ! -f params.yaml ]; then
	echo "photobook: $state/params.yaml is missing; template: $src/params.yaml" >&2
	exit 2
fi
if [ ! -s export/manifest.tsv ]; then
	echo "photobook: $state/export/manifest.tsv is missing or empty" >&2
	exit 2
fi
exec python -m photobook.run "$@"
