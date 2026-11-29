#!/usr/bin/env bash
# Hermetic check for bin/migrations/014-name-project-notes.sh.
# Builds a throwaway git vault, runs the migration through migrate-structure.sh,
# and asserts names and links. Run from the repo root:
#   bash scripts/test_migration_014.sh
set -eu
REPO=$(pwd)
V=$(mktemp -d)
trap 'rm -rf "$V"' EXIT
cd "$V"
git init -q && git config user.email t@t && git config user.name t
mk() { mkdir -p "$(dirname "$1")"; printf '%s\n' "$2" > "$1"; }

mk wiki/projects/billing/_project.md $'---\ntype: project\ntitle: "Billing API"\n---\n# Billing'
mk wiki/projects/billing/bugs/b1.md $'---\nrelated:\n  - "[[_project]]"\n---\n[[_project]] [[_Project|home]] ![[_project#Goals]] [rel](../_project.md#Goals) [[projects/Billing/_project]]'
mk wiki/projects/auth/_project.md $'---\ntitle: "Auth: SSO"\n---'
mk wiki/projects/auth/notes/n.md '[[_project]]'
mk wiki/projects/connotes/_project.md $'---
title: Con.Notes
---'
mk wiki/projects/billing/notes/ang.md '[a](<../_project.md#Goals>) [b](<../../billing/_project.md>)'
mk wiki/projects/design/_project.md $'---\ntitle: Design\n---'
mk _templates/design.md 'template'
mk wiki/projects/long/_project.md "---"$'\n'"title: $(printf 'a%.0s' $(seq 1 210))"$'\n'"---"
mk wiki/archives/2025/old/_project.md $'---\ntitle: \'Old Thing\'\n---'
mk wiki/meta/stray/_project.md $'---\ntitle: Stray\n---'
mk wiki/technologies/postgres.md $'| [[_project\\|billing]] | [[_project\\|old]] |'
mk wiki/hot.md $'[[projects/billing/_project|B]] [[projects/auth/_project]] [[_project]] [md](projects/billing/_project.md#x)'
mk wiki/canvases/c.canvas '{"nodes":[{"type":"file","file":"wiki/projects/billing/_project.md"}]}'
mk wiki/meta/my.base $'filters: file.name == "_project"
related_project: x'
mk wiki/log.md 'moved `wiki/projects/billing/_project.md` today'
cp -r "$REPO/bin" .
mkdir -p .vault-meta && echo 13 > .vault-meta/structure-version && echo '.vault-meta/' > .gitignore
git add -A && git commit -qm init

# direct apply is refused; dry run changes nothing
! bash bin/migrations/014-name-project-notes.sh >/dev/null 2>&1
out=$(bash bin/migrations/014-name-project-notes.sh --dry-run)
[ -z "$(git status --porcelain)" ]
bash bin/migrate-structure.sh --apply > run.log

fail() { echo "FAIL: $1"; cat run.log; exit 1; }
has() { grep -qF -- "$2" "$1" || fail "$1 lacks: $2"; }

[ -f "wiki/projects/billing/Billing API.md" ] || fail "billing not renamed"
[ -f "wiki/archives/2025/old/Old Thing.md" ] || fail "archive not renamed"
for k in auth design long; do [ -f "wiki/projects/$k/_project.md" ] || fail "$k should be kept"; done
[ -f wiki/meta/stray/_project.md ] || fail "stray outside projects/archives touched"
has wiki/projects/billing/bugs/b1.md '- "[[Billing API]]"'
has wiki/projects/billing/bugs/b1.md '[[Billing API]] [[Billing API|home]] ![[Billing API#Goals]] [rel](../Billing%20API.md#Goals) [[projects/Billing/Billing API]]'
has wiki/projects/auth/notes/n.md '[[_project]]'
has wiki/projects/billing/notes/ang.md '[a](<../Billing API.md#Goals>) [b](<../../billing/Billing API.md>)'
[ -f wiki/projects/connotes/_project.md ] || fail "Con.Notes should be kept"
has wiki/technologies/postgres.md '[[Billing API\|billing]] | [[Old Thing\|old]]'
has wiki/hot.md '[[projects/billing/Billing API|B]] [[projects/auth/_project]] [[_project]] [md](projects/billing/Billing%20API.md#x)'
has wiki/canvases/c.canvas 'wiki/projects/billing/Billing API.md'
has run.log 'CHECK ambiguous link left as is — wiki/hot.md: [[_project]]'
has run.log '"_project" left in wiki/meta/my.base'
! grep -q 'projects/auth/_project\]\]' run.log || fail "kept path link reported as CHECK"
has run.log 'CHECK old path left in wiki/log.md'
! grep -q 'related_project' run.log || fail "related_project reported"
has run.log 'KEEP wiki/projects/design/_project.md — a note named "Design" already exists'
[ "$(cat .vault-meta/structure-version)" = 14 ] || fail "marker not bumped"

# rerun is a no-op
H=$(git rev-parse HEAD)
echo 13 > .vault-meta/structure-version
bash bin/migrate-structure.sh --apply > /dev/null
[ -z "$(git diff "$H" HEAD -- wiki)" ] || fail "rerun changed files"
echo ok
