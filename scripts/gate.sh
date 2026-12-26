#!/usr/bin/env bash
# The one entry point for the automated checks; CI runs exactly this. Stops at the first failure.
# Gate numbers are in specs/tech-stack.md.
set -euo pipefail

usage() {
  echo "usage: scripts/gate.sh"
  echo "  Takes no arguments. Runs every check (G1-G8, needs uv; run scripts/bootstrap.sh once"
  echo "  first), stops at the first failure and prints the total seconds."
  echo "  AGUI_LAB_EXERCISES sets what G7 expects: unset or 'stub' (every exercise test fails),"
  echo "  'solved' (every one passes) or 'turn' (results are only printed)."
}
case "${1:-}" in
  "") ;;
  -h|--help) usage; exit 0 ;;
  *) echo "gate: unexpected argument: $1" >&2; usage >&2; exit 2 ;;
esac

cd "$(dirname "${BASH_SOURCE[0]}")/.."

gate() { local id="$1"; shift; echo "== $id: $*"; "$@"; }

gate G1 uv run --frozen ruff check .
gate G1 uv run --frozen mypy
gate G2 uv run --frozen pytest -q tests/unit
if compgen -G 'tests/e2e/test_*.py' >/dev/null; then
  gate G3 uv run --frozen pytest -q tests/e2e
else
  echo "== G3: no e2e tests yet"
fi
gate G4 uv run --frozen python tools/check_lessons.py
gate G5 uv run --frozen python tools/check_citations.py
gate G6 uv run --frozen python tools/check_no_run_output.py
gate G7 uv run --frozen python tools/check_exercises.py
# Phases are listed as they are built; a phase that is only specified names tests not yet written.
gate G8 uv run --frozen python tools/check_claims.py --phases 00,01

echo "gate: total $SECONDS s"
echo "gate: all green"
