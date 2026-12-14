#!/bin/bash
# after_capture.sh — run right after capture.sh to eyeball ALL raw data
# for the newest run (no averaging). Optional arg = run-id substring/path.
#
#   ./after_capture.sh              # newest run, all metrics
#   ./after_capture.sh 092240       # a specific run by substring
#   ./after_capture.sh . --iso      # newest, but cores filtered to isolated
#
# Paging so 32-core / 33-thread dumps are scrollable; q to quit, or pipe elsewhere.
HERE="$(cd "$(dirname "$0")" && pwd)"
python3 "$HERE/show.py" all "$@" | ${PAGER:-less -S}