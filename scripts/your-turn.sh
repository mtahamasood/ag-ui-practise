#!/usr/bin/env bash
# Run one exercise's tests and say whether it passes. Usage: scripts/your-turn.sh NN
set -euo pipefail

if [[ $# -ne 1 || ! $1 =~ ^[0-9]{2}$ ]]; then
  echo "usage: scripts/your-turn.sh NN (a two-digit exercise number, for example 00)" >&2
  exit 2
fi
number=$1

cd "$(dirname "${BASH_SOURCE[0]}")/.."
shopt -s nullglob
folders=(exercises/"$number"-*/)
if [[ ${#folders[@]} -ne 1 ]]; then
  echo "your-turn: expected one folder exercises/$number-*, found ${#folders[@]}" >&2
  exit 2
fi

export PYTHONDONTWRITEBYTECODE=1
# No caret lines under each traceback frame: a stub's failures should fit a screen.
export PYTHONNODEBUGRANGES=1
if uv run --frozen pytest -q --tb=short -p no:cacheprovider "${folders[0]}"; then
  echo "your-turn $number: PASS"
else
  echo "your-turn $number: FAIL"
  exit 1
fi
