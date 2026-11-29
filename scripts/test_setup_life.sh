#!/usr/bin/env bash
# Hermetic check for bin/setup-life.sh and bin/hooks/pre-push (no network).
# Run from the repo root:  bash scripts/test_setup_life.sh
set -u
REPO=$(pwd)
T=$(mktemp -d)
trap 'rm -rf "$T"' EXIT
n=0; bad=0

# case <expect: ok|refuse> <description> <git setup commands>
case_() {
  n=$((n + 1)); V="$T/v$n"
  mkdir -p "$V/bin/hooks" "$V/wiki"
  cp "$REPO/bin/setup-life.sh" "$V/bin/" && cp "$REPO/bin/hooks/pre-push" "$V/bin/hooks/"
  git -C "$V" init -q
  (cd "$V" && eval "$3") || { echo "SETUP FAILED: $2"; bad=1; return; }
  (cd "$V" && bash bin/setup-life.sh >/dev/null 2>&1); rc=$?
  got=ok; [ $rc -ne 0 ] && got=refuse
  [ "$got" = refuse ] && [ -d "$V/wiki/life" ] && { echo "FAIL: $2 refused but created wiki/life"; bad=1; }
  [ "$got" = "$1" ] || { echo "FAIL: $2 (expected $1, got $got)"; bad=1; }
}
P=https://github.com/CoderVinz/tablinum.git
case_ refuse "work laptop"            "git remote add origin $P && git remote set-url --push origin DISABLED"
case_ refuse "work laptop lower case" "git remote add origin $P && git remote set-url --push origin disabled"
case_ refuse "only upstream, disabled" "git remote add upstream $P && git remote set-url --push upstream DISABLED"
case_ refuse "origin public https"    "git remote add origin $P"
case_ refuse "origin public mixed case, slash" "git remote add origin https://www.GitHub.com/codervinz/Tablinum.git/"
case_ refuse "ssh port 443"           "git remote add origin ssh://git@ssh.github.com:443/CoderVinz/tablinum.git"
case_ refuse "ssh host alias"         "git remote add origin git@github-personal:CoderVinz/tablinum.git"
case_ refuse "second push url public" "git remote add origin git@github.com:me/vault.git && git remote set-url --add --push origin git@github.com:me/vault.git && git remote set-url --add --push origin $P"
case_ refuse "upstream can push"      "git remote add origin git@github.com:me/vault.git && git remote add upstream $P"
case_ refuse "pushInsteadOf rewrite"  "git config url.https://github.com/CoderVinz/.pushInsteadOf mine: && git remote add origin mine:tablinum.git"
case_ ok     "private origin, upstream fetch-only" "git remote add origin git@github.com:me/vault.git && git remote add upstream $P && git remote set-url --push upstream DISABLED"
case_ ok     "no remotes"             "true"
case_ ok     "similar name"           "git remote add origin git@github.com:me/codervinz-tablinum-notes.git"

# not a git repo
V="$T/nogit"; mkdir -p "$V/bin/hooks" "$V/wiki"; cp "$REPO/bin/setup-life.sh" "$V/bin/"; cp "$REPO/bin/hooks/pre-push" "$V/bin/hooks/"
(cd "$V" && GIT_CEILING_DIRECTORIES="$T" bash bin/setup-life.sh >/dev/null 2>&1) && { echo "FAIL: non-git accepted"; bad=1; }

# pre-push guard: blocks wiki/life to tablinum, allows elsewhere and life-free pushes
V="$T/push"; git init -q "$V"; cd "$V"; git config user.email t@t; git config user.name t
mkdir -p bin/hooks && cp "$REPO/bin/hooks/pre-push" bin/hooks/
echo a > a.md && git add -A && git commit -qm a; base=$(git rev-parse HEAD)
z=0000000000000000000000000000000000000000
echo "refs/heads/main $base refs/heads/main $z" | bash bin/hooks/pre-push origin "$P" 2>/dev/null || { echo "FAIL: life-free push blocked"; bad=1; }
mkdir -p wiki/life/people && echo p > wiki/life/people/x.md && git add -A && git commit -qm life
echo "refs/heads/main $(git rev-parse HEAD) refs/heads/main $base" | bash bin/hooks/pre-push origin "$P" 2>/dev/null && { echo "FAIL: life push to tablinum allowed"; bad=1; }
echo "refs/heads/main $(git rev-parse HEAD) refs/heads/main $base" | bash bin/hooks/pre-push origin git@github.com:me/vault.git || { echo "FAIL: push to private remote blocked"; bad=1; }
git rm -rq wiki/life && git commit -qm "drop life"
echo "refs/heads/main $(git rev-parse HEAD) refs/heads/main $base" | bash bin/hooks/pre-push origin "$P" 2>/dev/null && { echo "FAIL: life in history allowed"; bad=1; }

# force push over unfetched remote commits: history with deleted life still refused
echo "refs/heads/main $(git rev-parse HEAD) refs/heads/main 1111111111111111111111111111111111111111" | bash bin/hooks/pre-push origin "$P" 2>/dev/null && { echo "FAIL: force push over unknown remote sha allowed"; bad=1; }

# an existing foreign pre-push hook: refused unless --no-guard
case_ refuse "foreign pre-push hook"  "printf '#!/bin/sh\nexit 0\n' > .git/hooks/pre-push"
V="$T/v$n"; (cd "$V" && bash bin/setup-life.sh --no-guard >/dev/null 2>&1) || { echo "FAIL: --no-guard refused"; bad=1; }

[ $bad = 0 ] && echo ok
exit $bad
