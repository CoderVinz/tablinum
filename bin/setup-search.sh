#!/usr/bin/env bash
# setup-search.sh — optional hybrid (keyword + semantic) search over wiki/, with obsidian-hybrid-search.
#
# What it does (nothing runs without you asking for it):
#   1. installs the pinned package OUTSIDE the repository (default ~/.local/share/tablinum-search)
#      with `npm ci` from bin/search/package-lock.json (every dependency pinned and
#      integrity-checked), install scripts disabled. Three dependencies declare install scripts
#      (onnxruntime-node twice, protobufjs); they are not needed on macOS arm64. If a native
#      module is reported missing, read those scripts, then rerun with
#      TABLINUM_SEARCH_ALLOW_SCRIPTS=1,
#   2. keeps the index out of git (.git/info/exclude): the index holds copies of the page text,
#   3. indexes wiki/ (a few minutes; a ~120 MB local embedding model is downloaded on first use),
#   4. prints the MCP entry to add to your agent's configuration.
# It never edits an agent configuration and never pushes anything.
#
# Usage:
#   bash bin/setup-search.sh                 install, exclude the index, index the vault
#   bash bin/setup-search.sh --dry-run       print the plan, change nothing
#   bash bin/setup-search.sh --check         status of the index and one probe query
#   bash bin/setup-search.sh --print-mcp     print the MCP entries (JSON)
#   bash bin/setup-search.sh --exclude-only  only add the index to .git/info/exclude
#   bash bin/setup-search.sh --uninstall     remove the install directory and the index (only if this script made it)
#
# Environment: OHS_VERSION (only to try another version without the lockfile), TABLINUM_SEARCH_DIR,
# OHS_IGNORE_PATTERNS, OHS_BIN.
# Needs Node.js 22+ and npm. Read the package's code before installing it: it runs with your
# permissions (https://github.com/flowing-abyss/obsidian-hybrid-search, MIT).
set -euo pipefail

LOCKED_VERSION="0.17.10"
VERSION="${OHS_VERSION:-$LOCKED_VERSION}"
DIR="${TABLINUM_SEARCH_DIR:-$HOME/.local/share/tablinum-search}"
VAULT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
WIKI="$VAULT/wiki"
IGNORE="${OHS_IGNORE_PATTERNS:-.obsidian/**,templates/**,_templates/**,*.canvas,*.base,meta/lint-reports/**,**/AGENTS.md}"
OHS="${OHS_BIN:-$DIR/node_modules/.bin/ohs}"
SERVER="$DIR/node_modules/obsidian-hybrid-search/dist/src/server.js"
INDEX="$WIKI/.obsidian-hybrid-search.db"
MARKER=".tablinum-search"
mode="${1:-install}"

die() { echo "setup-search: $*" >&2; exit 1; }
say() { echo "setup-search: $*"; }
env_vault() { OBSIDIAN_VAULT_PATH="$WIKI" OBSIDIAN_IGNORE_PATTERNS="$IGNORE" "$@"; }

exclude_index() {
  [ -d "$VAULT/.git" ] || [ -f "$VAULT/.git" ] || { say "not a git checkout: nothing to exclude"; return 0; }
  local f; f="$(git -C "$VAULT" rev-parse --git-path info/exclude)"; [[ "$f" = /* ]] || f="$VAULT/$f"
  mkdir -p "$(dirname "$f")"; touch "$f"
  grep -qxF 'wiki/.obsidian-hybrid-search.db*' "$f" || printf '# local search index (copies of page text, never commit)\nwiki/.obsidian-hybrid-search.db*\n' >> "$f"
  say "index excluded from git ($f)"
}

check_node() {
  [ "${TABLINUM_SEARCH_SKIP_NODE_CHECK:-0}" = 1 ] && return 0
  command -v node >/dev/null 2>&1 || die "node not found (Node.js 22+ needed)"
  command -v npm >/dev/null 2>&1 || die "npm not found"
  local major; major="$(node -p 'process.versions.node.split(".")[0]')"
  [ "$major" -ge 22 ] || die "Node.js 22+ needed (found $(node -v))"
}

print_mcp() {
  python3 -I - "$(command -v node || echo node)" "$SERVER" "$WIKI" "$IGNORE" <<'PY'
import json, sys
node, server, wiki, ignore = sys.argv[1:5]
env = {"OBSIDIAN_VAULT_PATH": wiki, "OBSIDIAN_IGNORE_PATTERNS": ignore}
print("# Claude Code / Claude Desktop / Cursor (mcpServers):")
print(json.dumps({"wiki-search": {"command": node, "args": [server], "env": env}}, indent=2))
print("# OpenCode (mcp section of opencode.json):")
print(json.dumps({"wiki-search": {"type": "local", "command": ["/usr/bin/env"] + [f"{k}={v}" for k, v in env.items()] + [node, server]}}, indent=2))
PY
}

case "$mode" in
  --dry-run)
    echo "would: check Node.js 22+; npm ci obsidian-hybrid-search@$VERSION (lockfile bin/search/package-lock.json, scripts disabled) into $DIR"
    echo "would: exclude wiki/.obsidian-hybrid-search.db* in .git/info/exclude"
    echo "would: index $WIKI (ignore: $IGNORE)"
    echo "would: print the MCP entry"; exit 0 ;;
  --exclude-only) exclude_index; exit 0 ;;
  --print-mcp) print_mcp; exit 0 ;;
  --check)
    [ -x "$OHS" ] || die "not installed ($OHS missing): run bash bin/setup-search.sh"
    env_vault "$OHS" status
    env_vault "$OHS" search "setup" --limit 1 --only-paths >/dev/null && say "probe query ok"; exit 0 ;;
  --uninstall)
    case "$DIR" in ""|/|"$HOME"|"$HOME"/) die "refusing to remove $DIR" ;; esac
    real="$(cd "$DIR" 2>/dev/null && pwd -P)" || { say "nothing at $DIR"; real=""; }
    if [ -n "$real" ]; then
      case "$real/" in "$(cd "$VAULT" && pwd -P)"/*) die "refusing to remove a folder inside the vault: $real" ;; esac
      [ -f "$real/$MARKER" ] || die "$real was not created by this script (no $MARKER marker): remove it by hand"
      rm -rf "$real"
    fi
    rm -f "$INDEX" "$INDEX"-wal "$INDEX"-shm
    say "removed the install directory and the index. Also remove the wiki-search entry from your agent configuration"
    say "(and the 'wiki/.obsidian-hybrid-search.db*' line from .git/info/exclude if you like)"; exit 0 ;;
  install) ;;
  *) sed -n '2,24p' "$0" | sed 's/^# \{0,1\}//'; exit 2 ;;
esac

[ -d "$WIKI" ] || die "no wiki/ folder in $VAULT"
check_node
exclude_index
mkdir -p "$DIR"; cd "$DIR"
touch "$MARKER"
flags=(--no-audit --no-fund)
[ "${TABLINUM_SEARCH_ALLOW_SCRIPTS:-0}" = 1 ] || flags+=(--ignore-scripts)
if [ "$VERSION" = "$LOCKED_VERSION" ]; then
  cp "$VAULT/bin/search/package.json" "$VAULT/bin/search/package-lock.json" .
  "${NPM_BIN:-npm}" ci "${flags[@]}"
else
  say "OHS_VERSION=$VERSION differs from the locked $LOCKED_VERSION: dependencies are NOT pinned"
  [ -f package.json ] || "${NPM_BIN:-npm}" init -y >/dev/null
  "${NPM_BIN:-npm}" install "obsidian-hybrid-search@$VERSION" --save-exact "${flags[@]}"
fi
[ -x "$OHS" ] || die "install finished but $OHS is missing"
say "indexing $WIKI (first run downloads the embedding model)"
env_vault "$OHS" reindex
env_vault "$OHS" status | head -12
echo; say "add this to your agent configuration:"; print_mcp
