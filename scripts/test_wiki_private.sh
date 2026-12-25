#!/usr/bin/env bash
# Tests for scripts/wiki-private.sh. Needs age (brew install age / apt install age); skipped without it.
# Run: bash scripts/test_wiki_private.sh
set -uo pipefail
if ! command -v age >/dev/null 2>&1 || ! command -v age-keygen >/dev/null 2>&1; then echo "SKIP: age not installed"; exit 0; fi

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
T="$(mktemp -d)"; trap 'rm -rf "$T"' EXIT
mkdir -p "$T/scripts" "$T/wiki/life" "$T/.vault-meta"
cp "$HERE/wiki-private.sh" "$T/scripts/"
unset XDG_RUNTIME_DIR; export TABLINUM_AGE_KEY="$T/key/test.key" TMPDIR="$T/tmp"; mkdir -p "$TMPDIR"
cd "$T"; git init -q; git config user.email t@example.com; git config user.name t
S="bash scripts/wiki-private.sh"
fail=0; ok() { echo "ok   $1"; }; bad() { echo "FAIL $1"; fail=1; }
check() { if eval "$2"; then ok "$1"; else bad "$1"; fi; }

SECRET="the secret diagnosis is rainbow-7421"
printf -- '---\ntype: note\ntitle: "Private A"\nupdated: "2026-01-01"\ntags:\n  - health\n---\n\n# Private A\n\n%s\n' "$SECRET" > wiki/life/a.md
printf 'wiki/life/*.md\n' > .vault-meta/private-paths.txt

$S init >/dev/null
check "init creates a 0600 key"        '[ "$(stat -f %Lp "$TABLINUM_AGE_KEY" 2>/dev/null || stat -c %a "$TABLINUM_AGE_KEY")" = 600 ]'
check "init records a recipient"       'grep -q "^age1" .vault-meta/age-recipients.txt'
check "check refuses plaintext page"   '! $S check 2>/dev/null'
$S encrypt wiki/life/a.md "A neutral summary." >/dev/null
check "ciphertext exists"              '[ -f wiki/life/a.md.age ]'
check "placeholder has no secret"      '! grep -q rainbow wiki/life/a.md'
check "ciphertext has no secret"       '! grep -q rainbow wiki/life/a.md.age'
check "placeholder keeps frontmatter"  'grep -q "^tags:" wiki/life/a.md && grep -q "^encrypted: true" wiki/life/a.md'
check "show returns the original"      '$S show wiki/life/a.md | grep -q "$SECRET"'
check "encrypt twice is refused"       '! $S encrypt wiki/life/a.md 2>/dev/null'
check "list names the page"            '$S list | grep -q "wiki/life/a.md"'
check "check passes now"               '$S check'
TMPF="$($S edit-start wiki/life/a.md)"
check "edit-start writes under TMPDIR" 'case "$TMPF" in "$TMPDIR"/*) true;; *) false;; esac'
printf 'second line rainbow-9999\n' >> "$TMPF"
$S edit-end wiki/life/a.md "$TMPF" >/dev/null
check "edit-end deletes the temp file" '[ ! -e "$TMPF" ]'
check "edit-end keeps the update"      '$S show wiki/life/a.md | grep -q rainbow-9999'
check "edit-end refuses a foreign file" '! $S edit-end wiki/life/a.md /etc/hosts 2>/dev/null'
# a placeholder must stay a placeholder
printf '\nline one\nline two\nline three\nline four\nline five\nline six\nline seven\n' >> wiki/life/a.md
check "check refuses a fat placeholder" '! $S check 2>/dev/null'
git checkout -q -- . 2>/dev/null; $S encrypt wiki/life/a.md >/dev/null 2>&1 || true
# staged check and the hook
git add -A >/dev/null 2>&1; git commit -qm init --no-verify
printf -- '---\ntype: note\ntitle: "B"\n---\n\nplain text\n' > wiki/life/b.md
git add wiki/life/b.md
check "check --staged refuses plaintext" '! $S check --staged 2>/dev/null'
mkdir -p bin/hooks; cp "$HERE/../bin/hooks/pre-commit" bin/hooks/pre-commit 2>/dev/null && chmod +x bin/hooks/pre-commit && ln -sf ../../bin/hooks/pre-commit .git/hooks/pre-commit
check "pre-commit hook blocks it"       '! git commit -qm b 2>/dev/null'
$S encrypt wiki/life/b.md >/dev/null; git add wiki/life/b.md wiki/life/b.md.age
check "commit passes once encrypted"    'git commit -qm b 2>/dev/null'
# ---- more safety checks
check "list exits 0 and names pages"   '$S list | grep -q "wiki/life/a.md"'
T2="$($S edit-start wiki/life/a.md)"
TR="$TMPDIR/tablinum-private-$(id -u)"; printf 'victim\n' > "$TMPDIR/victim"
check "edit-end refuses ../ traversal" '! $S edit-end wiki/life/a.md "$TR/../victim" 2>/dev/null && [ -f "$TMPDIR/victim" ]'
ln -s "$T2" "$TMPDIR/link"; check "edit-end refuses a symlink"    '! $S edit-end wiki/life/a.md "$TMPDIR/link" 2>/dev/null'
mkdir -p "$TMPDIR/elsewhere"; cp "$T2" "$TMPDIR/elsewhere/x"
check "edit-end refuses another folder" '! $S edit-end wiki/life/a.md "$TMPDIR/elsewhere/x" 2>/dev/null'
check "edit-abort deletes the temp file" '$S edit-abort "$T2" >/dev/null && [ ! -e "$T2" ]'
T3="$($S edit-start wiki/life/a.md)"; touch -t 200001010000 "$T3"
check "clean removes old temp files"   '$S clean 60 && [ ! -e "$T3" ]'
# staged placeholder without its ciphertext in the commit is refused
printf -- '---\ntype: note\ntitle: "C"\n---\n\nplain c\n' > wiki/life/c.md; $S encrypt wiki/life/c.md >/dev/null
git add wiki/life/c.md
check "staged placeholder needs the .age staged" '! $S check --staged 2>/dev/null'
git add wiki/life/c.md.age
check "staged placeholder + .age passes" '$S check --staged'
git commit -qm c --no-verify
# decrypt / rekey
$S decrypt wiki/life/c.md >/dev/null
check "decrypt restores plaintext"     'grep -q "plain c" wiki/life/c.md && [ ! -e wiki/life/c.md.age ]'
check "decrypt refuses a plain page"   '! $S decrypt wiki/life/c.md 2>/dev/null'
$S rekey >/dev/null
check "rekey keeps pages readable"     '$S show wiki/life/a.md | grep -q rainbow-9999'
# a machine without the key must not silently create a second one
mv "$TABLINUM_AGE_KEY" "$TABLINUM_AGE_KEY.bak"
check "init refuses a new key when pages exist" '! $S init 2>/dev/null'
check "init --new-key is explicit"     '$S init --new-key >/dev/null && [ -f "$TABLINUM_AGE_KEY" ]'
rm -f "$TABLINUM_AGE_KEY"; mv "$TABLINUM_AGE_KEY.bak" "$TABLINUM_AGE_KEY"
exit $fail
