# tablinum: Agent Instructions

This repo is a Claude Code plugin **and** an Obsidian vault that builds persistent, compounding knowledge bases using Andrej Karpathy's LLM Wiki pattern. It works with **any AI coding agent** that supports the Agent Skills standard, including Codex CLI, OpenCode, and similar.

Originally built for Claude Code, the skills follow the cross-platform Agent Skills spec. Newer skills (`wiki-fold`, `wiki-ingest`, `wiki-lint`) use only `name` and `description` frontmatter (kepano convention). Some older skills still carry an optional `allowed-tools` field for Claude Code compatibility; cross-platform agents that do not recognize it should ignore it.

## Skills Discovery

All skills live in `skills/<name>/SKILL.md`. Codex / OpenCode / other Agent Skills compatible agents will auto-discover them when you symlink the directory:

```bash
# Codex CLI
ln -s "$(pwd)/skills" ~/.codex/skills/tablinum

# OpenCode
ln -s "$(pwd)/skills" ~/.opencode/skills/tablinum
```

Or run the bundled installer:

```bash
bash bin/setup-multi-agent.sh
```

## Available Skills

| Skill | Trigger phrases |
|---|---|
| `wiki` | `/wiki`, set up wiki, scaffold vault |
| `wiki-ingest` | ingest, ingest this url, ingest this image, batch ingest |
| `wiki-query` | query, what do you know about, query quick:, query deep: |
| `wiki-lint` | lint the wiki, health check, find orphans |
| `wiki-fold` | fold the log, run a fold, log rollup (DragonScale Mechanism 1, opt-in) |
| `save` | /save, file this conversation |
| `autoresearch` | autoresearch, autonomous research loop |
| `canvas` | /canvas, add to canvas, create canvas |
| `defuddle` | clean this url, defuddle |
| `obsidian-markdown` | obsidian syntax, wikilink, callout |
| `obsidian-bases` | obsidian bases, .base file, dynamic table |

## Key Conventions

- **Vault root**: the directory containing `wiki/` and `.raw/`
- **Hot cache**: `wiki/hot.md` (read at session start, updated at session end)
- **Source documents**: `.raw/` (immutable: agents never modify these)
- **Generated knowledge**: `wiki/` (agent-owned, links to sources via wikilinks)
- **Manifest**: `.raw/.manifest.json` tracks ingested sources (delta tracking)

## Bootstrap

When the user opens this project for the first time:

1. Read this file (`AGENTS.md`) and the project `CLAUDE.md` for full context
2. Read `skills/wiki/SKILL.md` for the orchestration pattern
3. If `wiki/hot.md` exists, read it silently to restore recent context
4. If the user types `/wiki` (or "set up wiki"), follow the wiki skill's scaffold workflow

## Reference

- Plugin homepage (public canonical): https://github.com/AgriciDaniel/tablinum
- Community early-access mirror (Pro): https://github.com/AI-Marketing-Hub
- Pattern source: https://gist.github.com/karpathy/442a6bf555914893e9891c11519de94f
- Cross-reference: https://github.com/kepano/obsidian-skills (authoritative Obsidian-specific skills)

## Engineering layer (tablinum)

This vault runs in **engineering mode** (`.vault-meta/mode.json`, committed) — tablinum's own layout for multi-project developer / operations / design work (concrete top-level folders, not vanilla PARA).

**Before filing any engineering note, read `wiki/meta/engineering-conventions.md`** — it defines the routing table, folder layout, frontmatter contract, and status lifecycles. Summary:

- Active work: `wiki/projects/<slug>/` — each has a project-named MOC note (for example `Billing API.md`) plus `bugs/`, `decisions/`, `improvements/`, `notes/`, `design/`
- Ongoing ops: `wiki/operations/` (runbooks/incidents/services/processes)
- People + companies/teams: `wiki/entities/`; repeatable procedures: `wiki/operations/processes/`
- Tech inventory: `wiki/technologies/`; reusable code: `wiki/snippets/`; concepts/patterns/glossary/questions: `wiki/concepts/`
- Done: `wiki/archives/<year>/<slug>/`

Templates for `project`, `bug`, `decision`, `improvement`, `runbook`, `incident`, `design`, `meeting`, `snippet` live in `_templates/`. Every engineering note needs `type`, `project`, `status` frontmatter — the dashboards in `wiki/meta/engineering.base` key on them. `/save` files session notes into `wiki/projects/<slug>/notes/`; if the session's project is ambiguous, ask.

If the vault has `wiki/operations/Access and infrastructure.md`, read it before connecting to any machine (rules in `wiki/meta/engineering-conventions.md`, "Access and infrastructure note"). Never write secrets in the vault.

## Personal network (optional)

- Only if `wiki/life/` exists: personal life (family, friends, groups, events, trips, places) is filed there, as described in `wiki/meta/personal-network-conventions.md` (templates `life-person`, `life-group`, `life-event`, `life-place`). Read it before filing anything there. People from private life go to `wiki/life/people/`, never `wiki/entities/` (that is the work org map) — even when the mode router says `entity`.
- If `wiki/life/` does not exist, the layer is off: never create it and file nothing personal. It is switched on only by the user, with `bash bin/setup-life.sh`.

## Syncing

Update machinery from the remote with `bash bin/sync.sh` (or `/sync`) — never plain `git pull`. It snapshots local state, rebases, auto-resolves conflicts (local wins for wiki content, upstream wins for machinery), and never pushes.

## Safe wiki writes (MCP)

If the `tablinum-wiki` MCP tools are available (`wiki_write`, `wiki_edit`, `wiki_log`, `wiki_hash`; server in `mcp/tablinum-wiki/`), use them for every write to `wiki/` instead of the manual lock procedure. They take the page lock, enforce the frontmatter contract, refuse text that matches known secret patterns, allocate the page address and write atomically: `wiki_write` creates or replaces a whole page (replace with the hash from `wiki_hash`), `wiki_edit` changes an exact unique passage, and `wiki_log` adds an entry at the top of `wiki/log.md`. A refusal means fixing the content, never writing the file directly. Without the tools, take the page lock by hand as the write skills describe (`bash scripts/wiki-lock.sh acquire <path>`, then `release`).

## Context efficiency (optional features)

- **Search before reading.** If an MCP `wiki-search` tool exists (`docs/hybrid-search.md`), use it for unknown locations: one broad query, a few results, then open the best one. Use `grep` first for exact strings. Never commit or delete `wiki/.obsidian-hybrid-search.db`.
- **Topic hot cards.** If `wiki/hot/` exists, read the router `wiki/hot.md` and only the card of the topic at hand; update that card at the end of a session (`docs/hot-cache-topics.md`).
- **Long pages** are split into parts with an index in the page itself (`scripts/split-long-page.py`): open only the part you need. Skills keep optional sections in `references/`.
- **Encrypted pages** (`encrypted: true`, content in `<page>.md.age`): read with `bash scripts/wiki-private.sh show`, edit only with `edit-start` / `edit-end`, never copy their content elsewhere (`docs/encrypted-pages.md`).
- Installing or enabling any of this on a machine: follow `SETUP.md` step 8b.
