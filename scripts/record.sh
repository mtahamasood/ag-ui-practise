#!/usr/bin/env bash
# Record a run fixture through the tap, against the pinned starter server (P1-D1, P1-D5).
# Usage: scripts/record.sh <fixture> [name] [--cut-after N]
# The work is in tools/record.py; exec, so signals reach it directly.
set -euo pipefail
root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
exec python3 -B "$root/tools/record.py" "$@"
