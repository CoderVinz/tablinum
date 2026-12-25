#!/usr/bin/env bash
# Offline tests for bin/setup-search.sh (fake npm and ohs; nothing is installed or downloaded).
# Run: bash scripts/test_setup_search.sh
set -uo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
T="$(mktemp -d)"; trap 'rm -rf "$T"' EXIT
fail=0; ok() { echo "ok   $1"; }; bad() { echo "FAIL $1"; fail=1; }
check() { if eval "$2"; then ok "$1"; else bad "$1"; fi; }

mkdir -p "$T/repo/bin/search" "$T/repo/wiki" "$T/search" "$T/fakebin"
cp "$HERE/../bin/setup-search.sh" "$T/repo/bin/"
printf '{"name":"x"}\n' > "$T/repo/bin/search/package.json"; printf '{}\n' > "$T/repo/bin/search/package-lock.json"
git -C "$T/repo" init -q
printf -- '---\ntype: note\ntitle: A\n---\n\ntext\n' > "$T/repo/wiki/a.md"
# fake npm: "init" writes package.json, "install" creates a fake ohs and records the flags
cat > "$T/fakebin/npm" <<'NPM'
#!/usr/bin/env bash
case "$1" in
  init) echo '{}' > package.json ;;
  ci|install) echo "$*" > "$FAKE_LOG"; mkdir -p node_modules/.bin node_modules/obsidian-hybrid-search/dist/src
           printf '#!/usr/bin/env bash\necho "fake ohs $* vault=$OBSIDIAN_VAULT_PATH" >> "$FAKE_LOG"\n' > node_modules/.bin/ohs; chmod +x node_modules/.bin/ohs ;;
esac
NPM
chmod +x "$T/fakebin/npm"
export TABLINUM_SEARCH_DIR="$T/search" TABLINUM_SEARCH_SKIP_NODE_CHECK=1 NPM_BIN="$T/fakebin/npm" FAKE_LOG="$T/log"
S="bash $T/repo/bin/setup-search.sh"

check "--dry-run changes nothing"        '$S --dry-run >/dev/null && [ ! -e "$T/search/package.json" ] && ! grep -q obsidian "$T/repo/.git/info/exclude" 2>/dev/null'
check "--exclude-only writes the pattern" '$S --exclude-only >/dev/null && grep -qxF "wiki/.obsidian-hybrid-search.db*" "$T/repo/.git/info/exclude"'
$S --exclude-only >/dev/null
check "exclude is idempotent"            '[ "$(grep -c "obsidian-hybrid-search.db" "$T/repo/.git/info/exclude")" = 1 ]'
check "--print-mcp prints valid JSON"    '$S --print-mcp | grep -v "^#" | python3 -I -c "import sys,json; s=sys.stdin.read().replace(\"}\n{\", \"}|{\").split(\"|\"); [json.loads(x) for x in s]"'
check "--print-mcp names the vault"      '$S --print-mcp | grep -q "$T/repo/wiki"'
$S >/dev/null 2>&1
check "install uses the lockfile (npm ci)" 'grep -q "^ci " "$T/log" && [ -f "$T/search/package-lock.json" ]'
check "install disables scripts by default" 'grep -q -- "--ignore-scripts" "$T/log"'
check "install indexes the vault"        'grep -q "fake ohs reindex vault=$T/repo/wiki" "$T/log"'
rm -rf "$T/search"/*; : > "$T/log"
TABLINUM_SEARCH_ALLOW_SCRIPTS=1 $S >/dev/null 2>&1
check "scripts can be allowed on request" '! grep -q -- "--ignore-scripts" "$T/log"'
check "install leaves a marker"         '[ -f "$T/search/.tablinum-search" ]'
OHS_VERSION=0.0.1 $S >/dev/null 2>&1
check "another version warns and skips the lockfile" 'grep -q "^install obsidian-hybrid-search@0.0.1" "$T/log"'
check "--uninstall removes the directory" '$S --uninstall >/dev/null && [ ! -e "$T/search" ]'
mkdir -p "$T/stranger"; echo x > "$T/stranger/keep.txt"
check "--uninstall refuses a folder without the marker" '! TABLINUM_SEARCH_DIR="$T/stranger" $S --uninstall >/dev/null 2>&1 && [ -f "$T/stranger/keep.txt" ]'
check "--uninstall refuses HOME"         '! TABLINUM_SEARCH_DIR="$HOME" $S --uninstall >/dev/null 2>&1'
mkdir -p "$T/repo/wiki/inside"; touch "$T/repo/wiki/inside/.tablinum-search"
check "--uninstall refuses a folder inside the vault" '! TABLINUM_SEARCH_DIR="$T/repo/wiki/inside" $S --uninstall >/dev/null 2>&1 && [ -d "$T/repo/wiki/inside" ]'
check "unknown option exits non-zero"    '! $S --bogus >/dev/null 2>&1'
exit $fail
