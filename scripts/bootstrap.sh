#!/usr/bin/env bash
# Set the lab up from a fresh clone (P0-D5): check the tools, the pinned submodule and the locked
# Python environment, then install the pre-push hook. It never moves a checkout the user changed.
set -euo pipefail

usage() {
  echo "usage: scripts/bootstrap.sh"
  echo "  Takes no arguments. Needs git, uv and Python 3.12 or newer. Fetches the pinned"
  echo "  vendor/ag-ui submodule (shallow) if it is not checked out, runs 'uv sync --frozen' for the"
  echo "  lab and for the subject server (.venv-subject/) and installs the pre-push hook. Safe to"
  echo "  run again."
}
case "${1:-}" in
  "") ;;
  -h|--help) usage; exit 0 ;;
  *) echo "bootstrap: unexpected argument: $1" >&2; usage >&2; exit 2 ;;
esac

fail() { echo "bootstrap: $*" >&2; exit 1; }
again="then run scripts/bootstrap.sh again"

cd "$(dirname "${BASH_SOURCE[0]}")/.."

command -v git >/dev/null || fail "git is not on PATH; install it, $again"
command -v python3 >/dev/null || fail "Python 3.12 or newer is needed, found no python3; install it, $again"
python3 -c 'import sys; sys.exit(sys.version_info < (3, 12))' ||
  fail "Python 3.12 or newer is needed, found $(python3 --version 2>&1); install it, $again"
command -v uv >/dev/null ||
  fail "uv is not on PATH; install it (https://docs.astral.sh/uv/getting-started/installation/), $again"

sub="vendor/ag-ui"
# The gitlink as staged: "160000 <commit> <stage> <path>".
read -r mode pin _ < <(git ls-files --stage -- "$sub") || true
[ "${mode:-}" = 160000 ] || fail "no pinned $sub submodule here; run it from a git clone of the lab"

# Without its own .git the directory is not checked out (git -C there would answer for the lab).
if [ ! -e "$sub/.git" ]; then
  git submodule update --init --depth 1 -- "$sub"
fi
got="$(git -C "$sub" rev-parse --verify -q HEAD)" ||
  fail "$sub has no commit checked out; run: git submodule update --init --depth 1 --force $sub"
[ "$got" = "$pin" ] ||
  fail "$sub is at $got, not the pinned $pin; to go back to the pin run: git submodule update --init --depth 1 $sub"

uv sync --frozen
# The subject server (P1-D1): its own lock, into a lab-owned environment. No bytecode, so the
# submodule stays clean.
UV_PROJECT_ENVIRONMENT="$PWD/.venv-subject" PYTHONDONTWRITEBYTECODE=1 uv sync --frozen --no-dev \
  --project "$sub/integrations/server-starter-all-features/python/examples"
scripts/install-pre-push.sh

echo "bootstrap: ok. Next: scripts/gate.sh checks the lab, and scripts/your-turn.sh 00 runs the warm-up."
