#!/usr/bin/env bash
# Migration 014 — name each project MOC after the project.
#   wiki/projects/<slug>/_project.md        -> wiki/projects/<slug>/<title>.md
#   wiki/archives/<year>/<slug>/_project.md -> same, in place
# The new name is the note's frontmatter `title:`. Links are rewritten
# (case-insensitive, as Obsidian resolves them):
#   [[_project]], [[_project|x]], ![[_project#h]], [[projects/<slug>/_project]],
#   table-escaped [[_project\|slug]], markdown links [x](../_project.md#h)
#   (relative or vault paths), and full paths in .base/.canvas files.
# A bare [[_project]] resolves to the project folder the linking note is in;
# outside any project it resolves by its alias when the alias is a project slug
# (the technology template used [[_project\|<slug>]]), otherwise it is left
# alone and reported (CHECK).
# A note is KEPT (not renamed, reported) when its title is missing, can't be a
# file name (characters, length, Windows reserved names), or another note in
# the vault (anywhere, _templates/ included) already has that name.
# Idempotent: renamed notes are no longer called _project.md.
#
# Preview without changing anything:
#   bash bin/migrations/014-name-project-notes.sh --dry-run
# Changes are applied only through the runner (snapshot + rollback):
#   bash bin/migrate-structure.sh --apply
set -u
command -v node >/dev/null 2>&1 || { echo "  014: node not found" >&2; exit 1; }
[ -d wiki ] || { echo "  014: run from the vault root" >&2; exit 1; }

node - "$@" <<'EOF'
const fs = require("fs"), path = require("path").posix, cp = require("child_process");
const DRY = process.argv.includes("--dry-run");
if (!DRY && process.env.MIGRATE_STRUCTURE !== "1") {
  console.error("  014: preview with --dry-run; apply with: bash bin/migrate-structure.sh --apply");
  process.exit(1);
}
const BAD = /[\\/:*?"<>|#^\[\]]/;
const RESERVED = /^(con|prn|aux|nul|com[0-9]|lpt[0-9])(\..*)?$/i;
const MOC = /^wiki\/(projects\/[^/]+|archives\/[^/]+\/[^/]+)\/_project\.md$/;

function walk(d, out = []) {
  for (const e of fs.readdirSync(d, { withFileTypes: true })) {
    if (e.name.startsWith(".") || e.name === "node_modules") continue;
    const p = d === "." ? e.name : path.join(d, e.name);
    e.isDirectory() ? walk(p, out) : out.push(p);
  }
  return out;
}
function title(f) {
  const fm = fs.readFileSync(f, "utf8").match(/^---\r?\n([\s\S]*?)\r?\n---/);
  const t = fm && fm[1].match(/^title:[ \t]*(.*?)[ \t]*\r?$/m);
  if (!t) return "";
  let v = t[1];
  if (/^".*"$/.test(v)) v = v.slice(1, -1).replace(/\\"/g, '"');
  else if (/^'.*'$/.test(v)) v = v.slice(1, -1).replace(/''/g, "'");
  return v.trim();
}

// ---- plan ------------------------------------------------------------------
const vaultMd = walk(".").filter(f => f.endsWith(".md")); // Obsidian resolves names vault-wide
const used = new Set(vaultMd.map(f => path.basename(f, ".md").toLowerCase()));
const mocs = vaultMd.filter(f => MOC.test(f));
if (!mocs.length) { console.log("  014: no _project.md notes, nothing to do"); process.exit(0); }

const plan = [], kept = [];
for (const f of mocs) {
  const dir = path.dirname(f), t = title(f);
  let why = "";
  if (!t || t.includes("{{")) why = "no title in frontmatter";
  else if (BAD.test(t) || /^\.|[. ]$/.test(t) || RESERVED.test(t) || Buffer.byteLength(t) > 200)
    why = `title "${t}" can't be used as a note name`;
  else if (used.has(t.toLowerCase())) why = `a note named "${t}" already exists`;
  if (why) { kept.push(dir); console.log(`  KEEP ${f} — ${why}; rename it by hand`); continue; }
  used.add(t.toLowerCase());
  plan.push({ from: f, dir, slug: path.basename(dir), name: t, to: `${dir}/${t}.md` });
}
for (const p of plan) console.log(`  rename ${p.from} -> ${p.to}`);

function enclosing(file) { // deepest project folder containing file; kept ones count too
  let best = null;
  for (const d of [...plan.map(p => p.dir), ...kept])
    if (file.startsWith(d + "/") && (!best || d.length > best.length)) best = d;
  return best;
}
const lc = s => s.toLowerCase();
const byDir = d => plan.find(p => p.dir === d);
// null = not ours / leave as is, undefined = ours but can't resolve, string = new target
function resolveWiki(target, alias, file) {
  const t = target.replace(/\.md$/i, "");
  if (lc(path.basename(t)) !== "_project") return null;
  if (t.includes("/")) {
    const tl = "/" + lc(t);
    if (kept.some(d => ("/" + lc(d) + "/_project").endsWith(tl))) return null;
    const hits = plan.filter(p => ("/" + lc(p.from.slice(0, -3))).endsWith(tl));
    return hits.length === 1 ? t.slice(0, -"_project".length) + hits[0].name : undefined;
  }
  const d = enclosing(file);
  if (d) { const p = byDir(d); return p ? p.name : null; }
  const a = alias.replace(/^\\*\|/, "").trim();
  const bySlug = plan.filter(p => p.slug === a);
  if (bySlug.length === 1) return bySlug[0].name;
  if (plan.length === 1 && !kept.length) return plan[0].name;
  return undefined;
}
function resolveMd(prefix, file) { // markdown link [x](<prefix>_project.md)
  let pre; try { pre = decodeURI(prefix); } catch { pre = prefix; }
  for (const c of [path.join(path.dirname(file), pre + "_project.md"), path.normalize(pre + "_project.md"),
                   path.normalize("wiki/" + pre + "_project.md")]) {
    const d = path.dirname(c);
    if (kept.some(k => lc(k) === lc(d))) return null;
    const p = plan.find(p => lc(p.from) === lc(c));
    if (p) return p.name;
  }
  return undefined;
}

// ---- compute every edit in memory (old paths), apply only after ------------
const LINK = /(!?)\[\[([^\]|#^\n]*?)(\\?)((?:#[^\]|\\\n]*)?)((?:\\*\|[^\]\n]*)?)\]\]/g;
const MDLINK = /\]\((<?)([^)>\n]*?)_project\.md(#[^)>\n]*)?(>?)\)/gi; // [x](path) or [x](<path with spaces>)
const reports = [], writes = [];
for (const f of walk("wiki").filter(f => /\.(md|base|canvas)$/.test(f))) {
  const src = fs.readFileSync(f, "utf8");
  let out = src.replace(LINK, (m, bang, target, esc, head, alias) => {
    const r = resolveWiki(target, esc + alias, f);
    if (r === undefined) { reports.push(`ambiguous link left as is — ${f}: ${m}`); return m; }
    return r === null ? m : `${bang}[[${r}${esc}${head}${alias}]]`;
  });
  if (f.endsWith(".md"))
    out = out.replace(MDLINK, (m, lt, prefix, hash, gt) => {
      if (!lt !== !gt) return m; // unbalanced <...>, not a link we understand
      const r = resolveMd(prefix, f);
      if (r === undefined) { reports.push(`markdown link left as is — ${f}: ${m}`); return m; }
      if (r === null) return m;
      return lt ? `](<${prefix}${r}.md${hash || ""}>)` : `](${prefix}${encodeURI(r)}.md${hash || ""})`;
    });
  else {
    for (const p of plan)
      for (const old of [p.from, p.from.slice("wiki/".length)])
        out = out.split(old).join(p.to.slice(p.from.length - old.length));
    const isKept = l => kept.some(k => l.includes(k) || l.includes(k.slice("wiki/".length)));
    const left = out.split("\n").filter(l => /(^|\W)_project(\.md|\]|"|'|\s|$)/i.test(l) && !isKept(l));
    for (const l of left) reports.push(`"_project" left in ${f}: ${l.trim().slice(0, 120)}`);
  }
  // plain-text paths to a renamed note (prose, code spans) are reported, not rewritten
  for (const l of out.split("\n"))
    if (plan.some(p => l.includes(p.from.slice("wiki/".length))))
      if (f.endsWith(".md")) reports.push(`old path left in ${f}: ${l.trim().slice(0, 120)}`);
  if (out !== src) writes.push([f, out]);
}

console.log(`  014: ${plan.length} to rename, ${kept.length} kept, links updated in ${writes.length} file(s)${DRY ? " (dry run, nothing changed)" : ""}`);
for (const r of reports) console.log(`  CHECK ${r}`);
if (DRY) process.exit(0);

for (const [f, out] of writes) fs.writeFileSync(f, out);
for (const p of plan) {
  try { cp.execFileSync("git", ["mv", "-k", p.from, p.to], { stdio: "ignore" }); } catch {}
  if (fs.existsSync(p.from)) fs.renameSync(p.from, p.to); // throws -> runner rolls back
}
EOF
