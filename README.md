# tablinum

Work second brain — Obsidian vault + agent wiki machinery, portable across work laptops and jobs.

**Design rule: this repo carries the *system*, never the *content*.** Work notes are committed locally on the work laptop and are never pushed here. That keeps work data off personal GitHub, and makes the setup trivially portable when changing laptop or employer.

**Optional personal layer.** A vault on your *own* machine can also hold personal life (people, groups, events, trips, places) under `wiki/life/`: switch it on with `bash bin/setup-life.sh`, rules in `wiki/meta/personal-network-conventions.md`. Never on a work laptop, and only with a private `origin` of your own: the script refuses the tablinum work-laptop setup and any remote that can push to this public repo, and installs a pre-push guard. These checks are a heuristic, not a guarantee.

## What lives here

| Path | Purpose |
|------|---------|
| `SETUP.md` | Work-laptop bootstrap — settings block + step-by-step install (WSL2 + opencode + Obsidian) |
| `skills/`, `commands/`, `agents/`, `hooks/` | Agent wiki machinery (/wiki, /save, /distill, wiki-query, ...) |
| `scripts/`, `bin/` | Retrieval/index tooling and setup scripts |
| `wiki/` | Starter scaffold only — real content grows locally, never pushed |
| `wiki/meta/engineering-conventions.md` | Multi-project **engineering** layout (the vault's mode): folders, routing table, note lifecycles |
| `wiki/meta/engineering.base` | Dashboards: active projects, open bugs, improvement backlog, decisions, incidents, runbooks, tech radar, people, teams |
| `bin/structure/schema.json` + `bin/migrate-structure.sh` | Versioned wiki layout + loss-safe migration (run `/migrate` after `/sync` prompts) |
| `_templates/` | Note templates — project, bug, decision, improvement, runbook, incident, design, meeting, snippet, technology, person, team, process, service, glossary |
| `.obsidian/` | Obsidian config + plugins |

## Quick start (work laptop)

```
git clone https://github.com/CoderVinz/tablinum.git
```

Then follow **[SETUP.md](SETUP.md)** — open the repo in your agent (opencode) and say "follow SETUP.md".

**Upgrading an existing vault?** See **[MIGRATING.md](MIGRATING.md)** (incl. recovery if `/sync` gets stuck on the layout change).

## Workflow

- End of session: `/save` — files the session into the wiki
- Monthly: `/distill` — consolidates session notes into concept pages
- Health check: `/wiki-lint`

## Credits

Machinery is [tablinum](https://github.com/AgriciDaniel/tablinum) by AgriciDaniel (MIT), plus a `distill` skill. See `ATTRIBUTION.md` and `LICENSE`.
