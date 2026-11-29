#!/usr/bin/env bash
# Update AIDEN on the server to the latest code on main, then restart it.
# If AIDEN does not come back up, roll back to the previous version.
#
# Run on the AIDEN server, from anywhere:
#   ~/aiden/deploy.sh
#
# Settings (optional, set in the environment or in .env):
#   AIDEN_SERVICE   systemd service name             (default: aiden)
#   AIDEN_BRANCH    branch to deploy                 (default: main)
#   AIDEN_VENV      Python virtualenv path           (default: <repo>/.venv)
#   AIDEN_WAIT      seconds to wait before checking  (default: 10)

set -euo pipefail

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$REPO"

if [ -f .env ]; then
  # Only read the deploy settings from .env, not every variable.
  eval "$(grep -E '^AIDEN_(SERVICE|BRANCH|VENV|WAIT)=' .env || true)"
fi

SERVICE="${AIDEN_SERVICE:-aiden}"
BRANCH="${AIDEN_BRANCH:-main}"
VENV="${AIDEN_VENV:-$REPO/.venv}"
WAIT="${AIDEN_WAIT:-10}"

log() { echo "[deploy] $*"; }
fail() { echo "[deploy] ERROR: $*" >&2; exit 1; }

# 1. Safety checks: never overwrite work that is not in git.
[ "$(git branch --show-current)" = "$BRANCH" ] \
  || fail "on branch '$(git branch --show-current)', expected '$BRANCH'."
[ -z "$(git status --porcelain --untracked-files=no)" ] \
  || fail "uncommitted changes on the server. Commit and push them, or discard them, first."

# 2. Get the new code.
previous="$(git rev-parse HEAD)"
git fetch --quiet origin "$BRANCH"
target="$(git rev-parse "origin/$BRANCH")"

if [ "$previous" = "$target" ]; then
  log "Already up to date at $(git rev-parse --short HEAD). Nothing to deploy."
  exit 0
fi

log "Updating $(git rev-parse --short "$previous") -> $(git rev-parse --short "$target"):"
git log --oneline "$previous..$target" | sed 's/^/  /'
git merge --ff-only --quiet "origin/$BRANCH"

install_deps() {
  if [ -f requirements.txt ]; then
    [ -x "$VENV/bin/pip" ] || python3 -m venv "$VENV"
    "$VENV/bin/pip" install --quiet -r requirements.txt
  fi
}

restart_and_check() {
  sudo systemctl restart "$SERVICE"
  sleep "$WAIT"
  systemctl is-active --quiet "$SERVICE"
}

# 3. Install dependencies and restart.
install_deps
if restart_and_check; then
  log "AIDEN is running at $(git rev-parse --short HEAD)."
  exit 0
fi

# 4. It did not come back up: roll back to the previous version.
log "AIDEN did not start. Recent logs:"
journalctl -u "$SERVICE" -n 20 --no-pager || true
log "Rolling back to $(git rev-parse --short "$previous")..."
git reset --quiet --hard "$previous"
install_deps
if restart_and_check; then
  fail "deploy failed and was rolled back; AIDEN is running the previous version $(git rev-parse --short HEAD)."
else
  fail "deploy failed and AIDEN did not start after rollback either. Check: journalctl -u $SERVICE"
fi
