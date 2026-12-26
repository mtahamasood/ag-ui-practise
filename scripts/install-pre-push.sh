#!/usr/bin/env bash
# Install the pre-push hook (P0-D5) into a repo's own hooks directory. Refuses to overwrite a
# different existing hook. Usage: scripts/install-pre-push.sh [repo-dir]
set -euo pipefail

repo="${1:-$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)}"
# The repo's own hooks directory: shared by linked worktrees, and what git uses when
# core.hooksPath is unset (`git rev-parse --git-path hooks` then prints the same place).
# Its own assignment, so that `set -e` stops the script outside a repo.
common="$(git -C "$repo" rev-parse --git-common-dir)"
own="$(cd "$repo" && mkdir -p "$common/hooks" && cd "$common/hooks" && pwd -P)"
hook="$own/pre-push"
configured="$(git -C "$repo" config --get core.hooksPath || true)"
if [ -n "$configured" ]; then
  active="$(cd "$repo" && cd "$(git rev-parse --git-path hooks)" 2>/dev/null && pwd -P || true)"
  if [ "$active" != "$own" ]; then
    echo "install-pre-push: warning: core.hooksPath is set to $configured, so git does not run" >&2
    echo "install-pre-push: $hook unless the hooks in that directory chain to it" >&2
  fi
fi

# The hook finds the checkout when it runs, so moving the repo does not break it.
body="$(cat <<'HOOK'
#!/usr/bin/env bash
# Installed by scripts/install-pre-push.sh: G6, then gitleaks over the pushed range.
set -euo pipefail
top="$(git rev-parse --show-toplevel)"
refs="$(cat)"
printf '%s\n' "$refs" | python3 "$top/tools/check_no_run_output.py" --pre-push "$@"
if ! command -v gitleaks >/dev/null 2>&1; then
  echo "pre-push: gitleaks not on PATH, skipping it (install: https://github.com/gitleaks/gitleaks#installing)" >&2
  exit 0
fi
zero=0000000000000000000000000000000000000000
while read -r _ local_sha _ remote_sha; do
  if [ -z "$local_sha" ] || [ "$local_sha" = "$zero" ]; then continue; fi
  if [ "$remote_sha" = "$zero" ]; then
    range="$local_sha --not --remotes=$1"
  else
    range="$remote_sha..$local_sha"
  fi
  gitleaks git --no-banner --redact --log-opts="$range" "$top" </dev/null
done <<<"$refs"
HOOK
)"

# Every version of our hook carries this line: keep it stable, so that old ones are upgraded.
marker='# Installed by scripts/install-pre-push.sh'
# -L too: a link is someone's hook, and writing would go through it.
if { [ -e "$hook" ] || [ -L "$hook" ]; } && [ "$(cat "$hook" 2>/dev/null || true)" != "$body" ]; then
  if [ -L "$hook" ] || ! grep -q "^$marker" "$hook"; then
    echo "install-pre-push: $hook exists and is different; not overwriting it" >&2
    exit 1
  fi
  echo "install-pre-push: upgraded the older $hook" >&2
fi
printf '%s\n' "$body" > "$hook"
chmod +x "$hook"
