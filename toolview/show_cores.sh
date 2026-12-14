#!/bin/bash
# raw cores data for a run (default newest). Passes through any filters.
HERE="$(cd "$(dirname "$0")" && pwd)"
exec python3 "$HERE/show.py" cores "$@"