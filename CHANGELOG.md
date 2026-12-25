# Changelog

All notable changes to **tablinum** (CoderVinz fork). This fork versions
independently from upstream.

---

## [Unreleased]

Fixes taken from PR #1 (thanks bartolomeo902), plus follow-ups it surfaced.

### ⚠️ Upgrade — structure v14

After `bash bin/sync.sh`, run `/migrate` (or `bash bin/migrate-structure.sh`,
then `--apply`). To see exactly which notes and links will change first:
`bash bin/migrations/014-name-project-notes.sh --dry-run`. Lines starting with
`KEEP` (note not renamed) or `CHECK` (link left as is) need a look by hand.

### Added — context efficiency (all opt-in)

- **Skills (behaviour change, last commit of the series, easy to drop):** optional sections (concurrency, transport, mode awareness, DragonScale details, the 10-principle mapping, roadmap) moved to `skills/<name>/references/` with a short list saying when to read each; the write skills keep a two-line `Writes` rule in the body; descriptions shortened but trigger phrases kept. `think` is left whole.
- `tablinum-wiki` MCP server (`mcp/tablinum-wiki/`): `wiki_write`, `wiki_edit`, `wiki_log`, `wiki_hash` write pages under the page lock, check the frontmatter contract, refuse text that looks like a secret and write atomically. Write skills prefer it when present. `session-close` and `privacy-rules` skills.
- `scripts/split-long-page.py` and `scripts/split-skill-references.py`: split long pages into parts (checked line by line after writing) and move optional skill sections to `references/`.
- Topic hot cards: with a `wiki/hot/` folder, `wiki/hot.md` is a short router and each topic has a card; `save`, `wiki-ingest`, `wiki-query`, `autoresearch`, `distill` and the Stop hook follow it. Without the folder nothing changes. `docs/hot-cache-topics.md`.
- Hybrid search: `bin/setup-search.sh` installs `obsidian-hybrid-search` (pinned, outside the repo, install scripts off), keeps the index out of git and prints the MCP entry; `wiki-query` uses the tool when configured. `docs/hybrid-search.md`.
- Encrypted pages: `scripts/wiki-private.sh` (age) with a placeholder next to each encrypted page, `check` and an optional `bin/hooks/pre-commit`. `docs/encrypted-pages.md`.
- `SETUP.md` step 8b: how an agent installs and verifies each optional feature, one at a time.
- Follow-ups: `wiki_write` link warnings compare the whole path (a link to a missing part of a split page was missed), ignore code and handle accents stored decomposed by macOS; `tiling-check.py` skips the parts of split pages and `AGENTS.md`; the auto-commit hook records a refused commit in `.vault-meta/hook.log` and no longer needs a `.raw/` folder.
- Tests: `python3 -I mcp/tablinum-wiki/test_wikitools.py`, `python3 -I scripts/test_split_tools.py`, `bash scripts/test_setup_search.sh`, `bash scripts/test_wiki_private.sh` (skipped without age).

### Changed
- **Project main note is named after the project** (proposed in PR #1):
  `projects/<slug>/<Project Name>.md` instead of `_project.md`, so wikilinks are
  unambiguous and the graph shows readable labels. Templates, `SETUP.md`,
  `AGENTS.md` and `engineering-conventions.md` follow.
- **Migration 014** renames every existing `_project.md` (in `projects/` and
  `archives/`) after its `title:` with `git mv` and rewrites the links to it:
  bare `[[_project]]` (resolved to the project folder the linking note is in),
  aliases, headings, embeds, path links, the technology table's
  `[[_project\|<slug>]]`, and full paths in `.base`/`.canvas` files (plain-text
  paths in notes are reported, not rewritten). A
  note whose title is missing, has characters not allowed in a note name, or
  is already taken by another note anywhere in the vault is kept and reported;
  so is a link it can't resolve. Links match case-insensitively, as Obsidian
  resolves them; markdown links are resolved relative to the note. The script
  only applies through `migrate-structure.sh` (snapshot + rollback); run
  directly it only previews. Fixture test: `bash scripts/test_migration_014.sh`.

### Added
- **Optional personal-network layer** (proposed in PR #1), off by default:
  templates `life-person`, `life-group`, `life-event`, `life-place`, the
  `life-network.base` dashboard and `wiki/meta/personal-network-conventions.md`
  (layout, certainty levels `confirmed | probable | candidate`, privacy rules).
  Switch it on with `bash bin/setup-life.sh`, which creates `wiki/life/`,
  installs a **pre-push guard** (`bin/hooks/pre-push`) refusing any push that
  carries `wiki/life/` to the public tablinum repository, and **refuses to run
  on a work laptop** (origin push `DISABLED`) or when any remote, push URL, host
  or SSH alias can push to tablinum (a heuristic, not a guarantee). Test:
  `bash scripts/test_setup_life.sh`. The tiling check and contextual prefixing,
  the optional tools that can send pages off the machine, skip `wiki/life/`.
  `AGENTS.md` and the routing table
  send private-life people to `wiki/life/people/`, never `entities/`, and tell
  agents never to create `wiki/life/` themselves. Vaults without `wiki/life/`
  are unaffected.
- **`portfolio` field** on project notes (`main-work | side-work | personal`,
  optional, template default `main-work`) and a **Project Portfolio** view in
  `engineering.base` grouped by it.
- **Access and infrastructure note** guidance in `engineering-conventions.md`:
  one `operations/Access and infrastructure.md` page with host aliases, which
  key/account to use and mistakes not to repeat — never secrets, only the name
  of the password-manager entry. `AGENTS.md` tells agents to read it before
  connecting to any machine.
- `engineering.base` **Active Projects** view shows the project `title`
  (every MOC file is `_project.md`, so `file.name` alone read "_project").

### Fixed
- **Migrations skipped on macOS** (reported by bartolomeo902).
  `bin/migrate-structure.sh` extracted the migration number with GNU-only sed
  (`\+`); BSD sed returned the whole file name, the numbered migrations dropped
  out of the plan, and `--apply` still bumped the structure marker, so they
  never ran later. The number is now parsed in plain bash. The folder-rename
  step and migration 001 also used GNU-only `sed -i` / `\?`; both are now
  portable. **If you applied v14 on macOS before this fix** and still have
  `_project.md` notes: `echo 13 > .vault-meta/structure-version`, then
  `/migrate` again.
- **Scripts shipped non-executable.** Every script under `bin/` and `scripts/`
  was mode 644, so the `[ -x ... ]` feature checks in skills were always false
  on native Linux/macOS clones: tiling lint and address allocation
  (`wiki-lint`, `wiki-ingest`), boundary scoring (`autoresearch`) and hybrid
  retrieval detection (`wiki-query`, `wiki-retrieve`) were silently skipped.
  All are now mode 755.
- **Auto-commit lock check never ran.** `hooks/hooks.json` guarded the
  `wiki-lock` calls with `[ -x scripts/wiki-lock.sh ]`, but the script ships as
  mode 644, so the "defer auto-commit while locks are held" check and
  `clear-stale` were silently skipped. Guards now use `[ -f ... ]` (the script
  is always invoked with `bash`).
- **`scripts/tiling-check.py`: long pages no longer fail with `embed_error`.**
  Every page is still embedded in one call first, so pages that worked before
  keep the same vector and cache entry. Only when Ollama rejects a page over
  2000 characters (HTTP error, e.g. over the model's context) is it split on
  paragraph boundaries, embedded per chunk and averaged by length; a chunk that
  is still rejected is retried in halves. Connection errors (Ollama down) are
  not retried. Hermetic check: `python3 scripts/test_tiling_chunking.py`. Also
  replaces deprecated `datetime.utcnow()` (kept Python 3.10 compatible) and
  gives the generated report standard frontmatter so it passes lint.
- Shipped meta pages (`dashboard`, `getting-started`, `methodology-modes`,
  `transport-fallback`) gain the missing `created`/`updated`/`tags`
  frontmatter, so they pass lint.

---

## [2.0.0] — 2026-07-24 — "Engineering Layout"

The vault gets a purpose-built, self-migrating layout, its own first-class
organizational mode, and a loss-safe migration engine. This is a structural
release: the wiki folder layout changed a lot — but **nothing is lost**, a new
migration tool moves your notes for you.

### ⚠️ Upgrade — do this first (testers)

> **Full step-by-step + recovery if `/sync` gets stuck: see [MIGRATING.md](MIGRATING.md).**

On your work laptop, in order:

1. **`bash bin/sync.sh`** (or `/sync`) — pulls the update. It now prints
   `structure: layout advanced vN -> v13` when your content is behind.
2. **`/migrate`** (or `bash bin/migrate-structure.sh`) — shows a **dry-run
   plan** first, asks you to confirm, then moves content with `git mv`
   (history preserved), **merges on collision** (never overwrites), and
   **verifies zero page loss** before committing. It never pushes. If anything
   would drop a page, it hard-resets to the pre-migration snapshot and aborts.
3. **`bash bin/setup-vault.sh`** once — refreshes the Obsidian graph +
   file-explorer config for the new folders.
4. If you use DragonScale: **`bash bin/setup-dragonscale.sh`** (unchanged).

Migrations chain, so a vault on any older version catches up in one `/migrate`.

### ✨ Headline

- **New `engineering` mode** — tablinum's layout is now its own first-class
  methodology mode (alongside Generic / LYT / PARA / Zettelkasten), not a
  mislabeled PARA. The four reference modes are restored to pristine vanilla;
  `engineering` is the shipped default. Set/inspect via `bash bin/setup-mode.sh`.
- **Versioned, loss-safe migration engine** — `bin/structure/schema.json` is the
  single source of truth for the layout (`version` + declarative `renames[]`);
  `bin/migrate-structure.sh` + `/migrate` apply changes safely; `/sync` prompts
  you when the layout advances. Structural changes made upstream now propagate
  to your laptop and migrate existing pages without data loss.
- **Redesigned vault layout** — 15 folders down to 11 top-level, each with one
  clear, non-overlapping purpose.

### 🗂 Layout changes — what moved (the migration does this for you)

| Before | After | Why |
|--------|-------|-----|
| `entities/` (people, orgs, products, repos) | `entities/` = **people + companies/teams only** | one clean org map |
| `resources/tools/` | **`technologies/`** (top-level) | tech/stack inventory is first-class |
| `resources/snippets/` | **`snippets/`** (top-level) | reusable code stands alone |
| `resources/patterns/` | `concepts/` (`type: pattern`) | a pattern is a concept |
| `resources/glossary/` | `concepts/` (`type: glossary`) | a term is a concept |
| `questions/` | `concepts/` (`type: question`) | open questions live with concepts; dashboard still lists them |
| `comparisons/` | `concepts/` | a comparison is a concept |
| `references/` | `meta/` | the operating manual is meta, not a `resources` sibling |
| `areas/` | dissolved → **`operations/`** top-level | concrete folders over abstract PARA buckets |
| `design-system/`, `resources/design/` | removed | no design work in this vault |
| `processes/` | `operations/processes/` | operations is the "how things run" hub |
| `projects/inbox/` | **`sessions/`** (top-level) | sessions aren't projects; captures route by type |
| repos | `sources/` | repos are source material |
| `resources/` | dissolved | its contents got right-sized homes |

New folders: `technologies/` (+`docs/`), `snippets/`, `sessions/`,
`sources/research/`, `sources/incoming/`, `meta/lint-reports/`. Every folder
has a named `<Folder> Index.md` hub page.

### 🧭 Reconciled end-to-end

Every surface that references the layout was brought into agreement:

- **Router** (`scripts/wiki-mode.py`) — engineering routes `source→sources/`,
  `entity→entities/`, `concept→concepts/`, `session→sessions/`,
  `research→sources/research/`. Fixed a long-standing split-brain where the
  router pointed at folders that didn't exist.
- **`wiki-ingest` / `save` / `autoresearch`** routing updated to match.
- **Dashboards** (`engineering.base`, `dashboard.md`) — added a **Teams** view;
  Open Questions now filters by `type` (not folder); dead views removed.
- **Templates** — `process` gains `tools:` + `project:` links; `team` gains a
  queryable `members:` list; `person` `team:` clarified; paths updated.
- **Graph + file-explorer CSS**, **`wiki/index.md`** table + hub pages, all
  five per-agent instruction files (CLAUDE / AGENTS / GEMINI / Copilot).

### 🩹 Fixes

- `wiki-ingest` and `wiki-lint` no longer disagree on whether DragonScale
  addresses are active (both gate on the setup-created counter).
- `.gitattributes` forces **LF** on scripts — CRLF checkouts no longer break
  `bash`/`python` on WSL2.
- Removed dead references throughout: stripped-test-suite links, a nonexistent
  `wiki/domains/` in the CSS, an undefined `wiki/inbox/` in distill, dangling
  audit citations, and demo-vault placeholder links.
- `setup-mode.sh` PARA seeding restored to vanilla; `engineering` seeds the
  real layout.
- DragonScale `legacy-pages.txt` is now per-machine (correct rollout baseline
  instead of a stale shipped date).

### 📄 New files

- `bin/structure/schema.json`, `bin/migrate-structure.sh`, `bin/migrations/`
- `commands/migrate.md` (+ `.opencode/command/migrate.md`) — `/migrate`
- `.github/copilot-instructions.md`
- `CHANGELOG.md` (this file)

### 🧰 Known / deferred

- `technologies/docs/` and `meta/lint-reports/` are utility subfolders without
  their own hub pages (by design).

---

## [1.9.2] and earlier — foundation (pre-fork-overhaul)

The tablinum base this fork builds on: the LLM Wiki pattern (Karpathy),
Compound Vault (v1.7 — CLI transport, hybrid retrieval, per-file locking,
pre-commit verifier), methodology modes (v1.8), the `think` skill (v1.9),
the multi-project engineering layer, technology inventory, org map, and the
`bin/sync.sh` zero-touch pull. Machinery originates from
[AgriciDaniel/tablinum](https://github.com/AgriciDaniel/tablinum) (MIT); see
`ATTRIBUTION.md`.
