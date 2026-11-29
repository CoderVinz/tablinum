#!/usr/bin/env bash
# Migration 014 — name each project MOC after the project.
#   wiki/projects/<slug>/_project.md        -> wiki/projects/<slug>/<title>.md
#   wiki/archives/<year>/<slug>/_project.md -> same, in place
# The new name is the note's frontmatter `title:`. Links are rewritten:
#   [[_project]], [[_project|x]], ![[_project#h]], [[projects/<slug>/_project]],
#   table-escaped [[_project\|slug]], and full paths in .md/.base/.canvas files.
# A bare [[_project]] resolves to the project folder the linking note is in;
# outside any project it resolves by its alias when the alias is a project slug
# (the technology template writes [[_project\|<slug>]]), otherwise it is left
# alone and reported.
# A note is KEPT (not renamed, reported) when its title is missing, contains
# characters Obsidian can't use in a note name, or another note already has
# that name. Idempotent: renamed notes are no longer called _project.md.
#
# Preview without changing anything:
#   bash bin/migrations/014-name-project-notes.sh --dry-run
set -u
command -v node >/dev/null 2>&1 || { echo "  014: node not found" >&2; exit 1; }
[ -d wiki ] || { echo "  014: run from the vault root" >&2; exit 1; }

node - "$@" <<'EOF'
const fs = require("fs"), path = require("path").posix, cp = require("child_process");
const DRY = process.argv.includes("--dry-run");
const BAD = /[\\/:*?"<>|#^\[\]]/;

function walk(d, out = []) {
  for (const e of fs.readdirSync(d, { withFileTypes: true })) {
    if (e.name.startsWith(".")) continue;
    const p = path.join(d, e.name);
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

let files = walk("wiki");
const md = files.filter(f => f.endsWith(".md"));
const used = new Set(md.map(f => path.basename(f, ".md").toLowerCase()));
const mocs = md.filter(f => path.basename(f) === "_project.md");
if (!mocs.length) { console.log("  014: no _project.md notes, nothing to do"); process.exit(0); }

const plan = [], kept = [];
for (const f of mocs) {
  const dir = path.dirname(f), t = title(f);
  let why = "";
  if (!t || t.includes("{{")) why = "no title in frontmatter";
  else if (BAD.test(t) || /^\.|[. ]$/.test(t)) why = `title "${t}" has characters not allowed in a note name`;
  else if (used.has(t.toLowerCase())) why = `a note named "${t}" already exists`;
  if (why) { kept.push(dir); console.log(`  KEEP ${f} — ${why}; rename it by hand`); continue; }
  used.add(t.toLowerCase());
  plan.push({ from: f, dir, slug: path.basename(dir), name: t, to: `${dir}/${t}.md` });
}
for (const p of plan) console.log(`  rename ${p.from} -> ${p.to}`);

// which project folder a file sits in (deepest match); kept folders count too
function enclosing(file) {
  let best = null;
  for (const d of [...plan.map(p => p.dir), ...kept])
    if (file.startsWith(d + "/") && (!best || d.length > best.length)) best = d;
  return best;
}
function resolve(target, alias, file) {
  const t = target.replace(/\.md$/, "");
  if (path.basename(t) !== "_project") return null;
  if (t.includes("/")) {
    const hits = plan.filter(p => ("/" + p.from.slice(0, -3)).endsWith("/" + t));
    return hits.length === 1 ? t.slice(0, -"_project".length) + hits[0].name : undefined;
  }
  const d = enclosing(file);
  if (d) { const p = plan.find(p => p.dir === d); return p ? p.name : null; } // kept -> leave
  const a = alias.replace(/^\\?\|/, "").trim();
  const bySlug = plan.filter(p => p.slug === a);
  if (bySlug.length === 1) return bySlug[0].name;
  if (plan.length === 1 && !kept.length) return plan[0].name;
  return undefined;
}

if (!DRY) for (const p of plan) {
  try { cp.execFileSync("git", ["mv", "-k", p.from, p.to], { stdio: "ignore" }); } catch {}
  if (fs.existsSync(p.from)) fs.renameSync(p.from, p.to);
  files = files.map(f => (f === p.from ? p.to : f));
}

const LINK = /(!?)\[\[([^\]|#^\n]*?)(\\?)((?:#[^\]|\\\n]*)?)((?:\\?\|[^\]\n]*)?)\]\]/g;
const unresolved = [];
let changed = 0;
for (const f of files.filter(f => /\.(md|base|canvas)$/.test(f))) {
  const src = fs.readFileSync(f, "utf8");
  let out = src.replace(LINK, (m, bang, target, esc, head, alias) => {
    const r = resolve(target, esc + alias, f);
    if (r === undefined) { unresolved.push(`${f}: ${m}`); return m; }
    return r === null ? m : `${bang}[[${r}${esc}${head}${alias}]]`;
  });
  for (const p of plan)
    for (const old of [p.from, p.from.slice("wiki/".length)]) {
      const neu = p.to.slice(p.from.length - old.length);
      out = out.split(`](${old})`).join(`](${encodeURI(neu)})`).split(old).join(neu);
    }
  if (out !== src) { changed++; if (!DRY) fs.writeFileSync(f, out); }
}
console.log(`  014: ${plan.length} renamed, ${kept.length} kept, links updated in ${changed} file(s)${DRY ? " (dry run, nothing changed)" : ""}`);
for (const u of unresolved) console.log(`  CHECK ambiguous link left as is — ${u}`);
EOF
