#!/usr/bin/env bash
# wiki-private.sh — encrypted pages in the vault, with age.
#
# A private page keeps its path. The ciphertext sits next to it as `<page>.md.age`
# (ASCII armor) and `<page>.md` becomes a short placeholder: the original frontmatter
# (so title, tags and links stay visible), `encrypted: true`, the title and one neutral
# summary line. Links, the graph and search keep working on the placeholder; the content
# is not indexed. Do not put anything you want hidden in the frontmatter.
#
# Key: identity file ~/.config/age/tablinum.key (mode 600; TABLINUM_AGE_KEY overrides).
# Recipients (public keys, safe to commit): .vault-meta/age-recipients.txt.
# Paths that must stay encrypted (globs from the repo root): .vault-meta/private-paths.txt.
# Back the key up outside this machine: without it the pages are lost.
#
# Usage:
#   bash scripts/wiki-private.sh init [--new-key]        create the key if missing, add its recipient
#   bash scripts/wiki-private.sh encrypt PAGE [SUMMARY]  encrypt a plaintext page, leave the placeholder
#   bash scripts/wiki-private.sh show PAGE               print the decrypted page (to stdout!)
#   bash scripts/wiki-private.sh edit-start PAGE         decrypt into a private temp file, print its path
#   bash scripts/wiki-private.sh edit-end PAGE TMPFILE   re-encrypt from the temp file, delete it
#   bash scripts/wiki-private.sh edit-abort TMPFILE      delete a temp file without saving
#   bash scripts/wiki-private.sh clean [MINUTES]         delete temp files older than MINUTES (default 60)
#   bash scripts/wiki-private.sh decrypt PAGE            turn an encrypted page back into plaintext
#   bash scripts/wiki-private.sh rekey                   re-encrypt every page to the current recipients
#   bash scripts/wiki-private.sh list                    list encrypted pages
#   bash scripts/wiki-private.sh check [--staged]        refuse plaintext where a page must be encrypted
#
# PAGE is the path of the .md page (relative to the repo root or absolute).
# Note: whatever `show` prints enters the transcript of the agent or terminal that ran it.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
KEY="${TABLINUM_AGE_KEY:-$HOME/.config/age/tablinum.key}"
RCPT="$ROOT/.vault-meta/age-recipients.txt"
PATTERNS="$ROOT/.vault-meta/private-paths.txt"
TMPROOT="${XDG_RUNTIME_DIR:-${TMPDIR:-/tmp}}"; TMPROOT="${TMPROOT%/}/tablinum-private-$(id -u)"

die() { echo "wiki-private: $*" >&2; exit 1; }
need() { command -v "$1" >/dev/null 2>&1 || die "$1 not found (install age: https://github.com/FiloSottile/age#installation)"; }
page() { local p="$1"; [[ "$p" = /* ]] || p="$ROOT/$p"; [[ "$p" == *.md ]] || die "not a .md page: $1"; echo "$p"; }
real_dir() { ( cd "$1" 2>/dev/null && pwd -P ); }
has_key() { [ -f "$KEY" ] || die "no key at $KEY (restore it from your backup; do not create a new one if pages are already encrypted)"; }
# a placeholder: frontmatter that contains `encrypted: true`
is_placeholder() { python3 -I - "$1" <<'PY'
import re, sys
t = open(sys.argv[1], encoding="utf-8").read()
m = re.match(r"---\n(.*?)\n---\n", t, re.S)
sys.exit(0 if m and re.search(r"(?m)^encrypted: true$", m.group(1)) else 1)
PY
}
tmpdir_ready() {
  if [ ! -d "$TMPROOT" ]; then ( umask 077; mkdir -p "$TMPROOT" ); fi
  [ -O "$TMPROOT" ] || die "$TMPROOT is not owned by you"
  chmod 700 "$TMPROOT"
}
# the temp file must be a regular file directly inside TMPROOT (no symlink, no ..)
tmp_ok() {
  local f="$1" d
  [ -f "$f" ] && [ ! -L "$f" ] || die "not a regular temp file: $f"
  d="$(real_dir "$(dirname "$f")")" || die "bad temp path: $f"
  [ "$d" = "$(real_dir "$TMPROOT")" ] || die "temp file must be inside $TMPROOT"
}
placeholder_text() { # PAGE SUMMARY -> rewrite PAGE as a placeholder (atomic)
  python3 -I - "$1" "$2" <<'PY'
import os, re, sys
p, summary = sys.argv[1], sys.argv[2]
t = open(p, encoding="utf-8").read()
m = re.match(r"---\n(.*?)\n---\n", t, re.S)
fm = m.group(1) if m else ""
title = re.search(r'(?m)^title:\s*"?(.*?)"?\s*$', fm)
title = title.group(1) if title else os.path.basename(p)[:-3]
fm = re.sub(r"(?m)^(encrypted|cipher):.*\n?", "", fm).rstrip("\n")
fm += "\nencrypted: true\ncipher: \"%s.age\"" % os.path.basename(p)
body = "# %s\n\n> [!info] Content encrypted with age in `%s.age`.\n" % (title, os.path.basename(p))
if summary:
    body += "> %s\n" % summary
body += "> Read: `bash scripts/wiki-private.sh show \"<this page>\"`; edit: `edit-start` / `edit-end`.\n"
tmp = p + ".tmp"
open(tmp, "w", encoding="utf-8").write("---\n%s\n---\n\n%s" % (fm, body))
os.replace(tmp, p)
PY
}
touch_updated() { # PAGE -> set `updated:` to today in the frontmatter (atomic)
  python3 -I - "$1" "$(date +%Y-%m-%d)" <<'PY'
import os, re, sys
p, d = sys.argv[1:3]
t = open(p, encoding="utf-8").read()
m = re.match(r"---\n(.*?)\n---\n", t, re.S)
if m and re.search(r"(?m)^updated:", m.group(1)):
    fm = re.sub(r"(?m)^updated:.*$", 'updated: "%s"' % d, m.group(1))
    tmp = p + ".tmp"
    open(tmp, "w", encoding="utf-8").write("---\n" + fm + "\n---\n" + t[m.end():])
    os.replace(tmp, p)
PY
}
encrypt_file() { # SRC AGEFILE -> encrypt to the recipients and verify before replacing
  age -a -R "$RCPT" -o "$2.new" "$1"
  if ! age -d -i "$KEY" "$2.new" | cmp -s - "$1"; then rm -f "$2.new"; die "verification failed, nothing changed"; fi
  mv "$2.new" "$2"
}
all_ciphertexts() { find "$ROOT/wiki" -name '*.md.age' -type f 2>/dev/null | sort; }

cmd="${1:-}"; shift || true
case "$cmd" in
  init)
    need age-keygen
    if [ ! -f "$KEY" ]; then
      if [ "${1:-}" != "--new-key" ] && [ -n "$(all_ciphertexts | head -1)" ]; then
        die "encrypted pages exist but there is no key at $KEY. Restore your backup there. Use init --new-key only to start over (old pages stay unreadable)."
      fi
      kd="$(dirname "$KEY")"; if [ ! -d "$kd" ]; then ( umask 077; mkdir -p "$kd" ); fi
      ( umask 077; age-keygen -o "$KEY" 2>/dev/null )
      echo "created $KEY"
    fi
    chmod 600 "$KEY"
    pub="$(age-keygen -y "$KEY")"
    mkdir -p "$(dirname "$RCPT")"; touch "$RCPT"
    grep -qxF "$pub" "$RCPT" || echo "$pub" >> "$RCPT"
    echo "recipient: $pub"
    ;;

  encrypt)
    need age; has_key; p="$(page "${1:?PAGE}")"; summary="${2:-}"
    [ -f "$p" ] || die "missing: $p"
    is_placeholder "$p" && die "already encrypted: $p"
    [ -s "$RCPT" ] || die "no recipients: run init"
    encrypt_file "$p" "$p.age"
    placeholder_text "$p" "$summary"
    echo "encrypted: ${p#"$ROOT"/}"
    ;;

  show)
    need age; has_key; p="$(page "${1:?PAGE}")"; [ -f "$p.age" ] || die "no ciphertext: $p.age"
    age -d -i "$KEY" "$p.age"
    ;;

  edit-start)
    need age; has_key; p="$(page "${1:?PAGE}")"; [ -f "$p.age" ] || die "no ciphertext: $p.age"
    tmpdir_ready
    tmp="$(mktemp "$TMPROOT/edit.XXXXXX")"; chmod 600 "$tmp"
    if ! age -d -i "$KEY" "$p.age" > "$tmp"; then rm -f "$tmp"; die "decryption failed"; fi
    echo "$tmp"
    ;;

  edit-end)
    need age; has_key; p="$(page "${1:?PAGE}")"; tmp="${2:?TMPFILE}"
    tmpdir_ready; tmp_ok "$tmp"
    [ -f "$p.age" ] && is_placeholder "$p" || die "$p is not an encrypted page"
    [ -s "$tmp" ] || die "temp file is empty (use edit-abort to drop it)"
    encrypt_file "$tmp" "$p.age"
    rm -f "$tmp"; touch_updated "$p"
    echo "re-encrypted: ${p#"$ROOT"/}"
    ;;

  edit-abort)
    tmpdir_ready; tmp="${1:?TMPFILE}"; tmp_ok "$tmp"; rm -f "$tmp"; echo "removed $tmp"
    ;;

  clean)
    [ -d "$TMPROOT" ] || exit 0
    [ -O "$TMPROOT" ] || die "$TMPROOT is not owned by you"
    find "$TMPROOT" -maxdepth 1 -type f -mmin "+${1:-60}" -delete
    ;;

  decrypt)
    need age; has_key; p="$(page "${1:?PAGE}")"
    [ -f "$p.age" ] && is_placeholder "$p" || die "$p is not an encrypted page"
    age -d -i "$KEY" "$p.age" > "$p.plain.tmp" || { rm -f "$p.plain.tmp"; die "decryption failed, nothing changed"; }
    [ -s "$p.plain.tmp" ] || { rm -f "$p.plain.tmp"; die "decrypted text is empty, nothing changed"; }
    mv "$p.plain.tmp" "$p"; rm -f "$p.age"
    echo "decrypted: ${p#"$ROOT"/} (remove it from .vault-meta/private-paths.txt if it matches a pattern)"
    ;;

  rekey)
    need age; has_key; [ -s "$RCPT" ] || die "no recipients: run init"
    tmpdir_ready; n=0
    while IFS= read -r c; do
      tmp="$(mktemp "$TMPROOT/rekey.XXXXXX")"; chmod 600 "$tmp"
      if ! age -d -i "$KEY" "$c" > "$tmp"; then rm -f "$tmp"; die "cannot decrypt $c with this key; stopped before changing anything else"; fi
      encrypt_file "$tmp" "$c"; rm -f "$tmp"; n=$((n + 1))
    done < <(all_ciphertexts)
    echo "re-encrypted $n file(s) to the current recipients"
    ;;

  list|check)
    python3 -I - "$ROOT" "$PATTERNS" "$cmd" "${1:-}" <<'PY'
import fnmatch, os, re, subprocess, sys
root, patfile, cmd, mode = sys.argv[1:5]
def split(t):
    m = re.match(r"---\n(.*?)\n---\n(.*)", t, re.S)
    return (m.group(1), m.group(2)) if m else ("", t)
def encrypted(t):
    return bool(re.search(r"(?m)^encrypted: true$", split(t)[0]))
staged = cmd == "check" and mode == "--staged"
if staged:
    out = subprocess.run(["git", "-C", root, "diff", "--cached", "--name-only", "--diff-filter=ACMR"], capture_output=True, text=True).stdout
    files = [f for f in out.splitlines() if f.endswith(".md")]
    read = lambda f: subprocess.run(["git", "-C", root, "show", ":" + f], capture_output=True, text=True).stdout
    has_cipher = lambda f: subprocess.run(["git", "-C", root, "cat-file", "-e", ":" + f + ".age"], capture_output=True).returncode == 0
else:
    files = [os.path.relpath(os.path.join(d, n), root) for d, _, ns in os.walk(os.path.join(root, "wiki")) for n in ns if n.endswith(".md")]
    read = lambda f: open(os.path.join(root, f), encoding="utf-8").read()
    has_cipher = lambda f: os.path.exists(os.path.join(root, f + ".age"))
if cmd == "list":
    for f in sorted(files):
        if encrypted(read(f)):
            print(f)
    sys.exit(0)
pats = [l.strip() for l in open(patfile)] if os.path.exists(patfile) else []
pats = [p for p in pats if p and not p.startswith("#")]
bad = []
for f in files:
    t = read(f)
    must = any(fnmatch.fnmatch(f, p) for p in pats)
    enc = encrypted(t)
    if must and not enc:
        bad.append("%s: must be encrypted (bash scripts/wiki-private.sh encrypt '%s')" % (f, f))
    if enc:
        body = split(t)[1]
        if len([l for l in body.splitlines() if l.strip()]) > 6 or len(body) > 1200:
            bad.append("%s: placeholder holds plaintext (keep title + one summary line; use edit-start/edit-end)" % f)
        if not has_cipher(f):
            bad.append("%s: ciphertext %s.age is missing%s" % (f, f, " from the commit (git add it)" if staged else ""))
if bad:
    print("wiki-private: refused\n  " + "\n  ".join(bad), file=sys.stderr)
    sys.exit(1)
PY
    ;;

  *) sed -n '2,32p' "$0" | sed 's/^# \{0,1\}//'; exit 2 ;;
esac
