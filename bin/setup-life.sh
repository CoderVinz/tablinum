#!/usr/bin/env bash
# setup-life.sh — switch on the optional personal-network layer (wiki/life/).
#
# Creates wiki/life/{people,groups,events,travel,places}/ and installs the
# pre-push guard (bin/hooks/pre-push) that refuses to push wiki/life/ to the
# public tablinum repository. Idempotent.
# Conventions: wiki/meta/personal-network-conventions.md
#
# Refuses where personal notes must not live (a heuristic, not a guarantee —
# it can't recognise a work laptop whose origin is a company git server):
#   - origin push DISABLED, or no origin but a remote with push DISABLED
#     (how SETUP.md sets up the work laptop): the device and its content
#     belong to the employer;
#   - any remote that can push to the public tablinum repository:
#     personal notes would be published on the next push.
# Use it on your own machine, with a PRIVATE origin of your own and tablinum
# as a fetch-only upstream (git remote set-url --push upstream DISABLED).
#
# Usage:
#   bash bin/setup-life.sh              # refuses if another pre-push hook exists
#   bash bin/setup-life.sh --no-guard   # skip the guard (you chain it yourself)
set -euo pipefail
NO_GUARD=0; [ "${1:-}" = "--no-guard" ] && NO_GUARD=1

VAULT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$VAULT"
GUARD="bin/hooks/pre-push"
[ -f "$GUARD" ] || { echo "setup-life: refused — $GUARD is missing (run from a full tablinum clone)." >&2; exit 1; }

git rev-parse --git-dir >/dev/null 2>&1 || {
  echo "setup-life: refused — not a git repository (no backup, no push guard)." >&2; exit 1; }

lc() { printf '%s' "$1" | tr '[:upper:]' '[:lower:]'; }
have_origin=0
disabled=""
for r in $(git remote); do
  [ "$r" = origin ] && have_origin=1
  urls=$(git remote get-url --push --all "$r" 2>/dev/null || true)
  while IFS= read -r u; do
    [ -z "$u" ] && continue
    if [ "$(lc "$u")" = disabled ]; then
      if [ "$r" = origin ]; then disabled=origin; else disabled=${disabled:-$r}; fi
      continue
    fi
    if bash "$GUARD" --is-public "$u"; then
      echo "setup-life: refused — remote '$r' pushes to the public tablinum repository ($u)." >&2
      echo "  Use a private origin of your own; keep tablinum fetch-only:" >&2
      echo "    git remote set-url --push $r DISABLED" >&2
      exit 1
    fi
  done <<< "$urls"
done

# work laptop (SETUP.md step 3): origin push DISABLED, or no origin of its own
if [ "$disabled" = origin ] || { [ -n "$disabled" ] && [ "$have_origin" = 0 ]; }; then
  echo "setup-life: refused — remote '$disabled' has push DISABLED and there is no private origin:" >&2
  echo "  that is how a tablinum work laptop is set up. Personal notes don't belong on an employer's device." >&2
  exit 1
fi

hook="$(git rev-parse --git-path hooks)/pre-push"
if [ ! -e "$hook" ]; then
  mkdir -p "$(dirname "$hook")" && cp "$GUARD" "$hook" && chmod +x "$hook"
  echo "setup-life: installed the pre-push guard ($hook)."
elif ! cmp -s "$GUARD" "$hook"; then
  if [ "$NO_GUARD" = 0 ]; then
    echo "setup-life: refused — $hook already exists and is not tablinum's guard." >&2
    echo "  Call bin/hooks/pre-push from it (pass its arguments and stdin), then re-run with --no-guard." >&2
    exit 1
  fi
  echo "setup-life: --no-guard — make sure $hook calls bin/hooks/pre-push."
fi

for d in people groups events travel places; do
  mkdir -p "wiki/life/$d"
  [ -e "wiki/life/$d/.gitkeep" ] || : > "wiki/life/$d/.gitkeep"
done

echo "setup-life: wiki/life/ ready (people, groups, events, travel, places)."
echo "  Read wiki/meta/personal-network-conventions.md before filing there."
if [ "$have_origin" = 1 ]; then
  echo "  Make sure origin ($(git remote get-url --push origin)) is a PRIVATE repository."
else
  echo "  No origin remote: wiki/life/ has no backup until you add a private one."
fi
exit 0
