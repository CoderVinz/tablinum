---
type: meta
title: "Engineering Conventions"
created: 2026-07-24
updated: 2026-11-29
status: evergreen
tags:
  - meta
  - conventions
related:
  - "[[Meta Index]]"
---

# Engineering Conventions

How this vault organizes developer / operations / design work across multiple projects. Agents: consult this before filing any engineering note. Vault mode is **engineering** (`.vault-meta/mode.json`) — tablinum's own layout (concrete top-level folders), organized by actionability. This file is its authoritative routing table.

Navigation: [[Meta Index]] | [[hot]] | engineering.base (dashboards)

---

## Layout

```
wiki/
  projects/<slug>/          active work with an outcome/deadline
    <Project Name>.md       project MOC (template: project) — named after the project, always exists, links everything
    bugs/                   bug notes (template: bug)
    decisions/              ADRs (template: decision)
    improvements/           future work / ideas / tech debt (template: improvement)
    notes/                  project-specific sessions/meetings/scratch
    design/                 design specs for this project (template: design)
  sessions/                 session + general-meeting notes not tied to one project (/save)
  operations/               how the systems + org run (top-level)
    runbooks/               runbooks (template: runbook)
    incidents/              incidents & postmortems (template: incident)
    services/               service catalog — one page per running system (template: service)
    processes/              how-things-work-here (template: process) —
                            each links the tools it needs and the project it serves
  entities/                 the org map — one page per person AND per company/team
    (people templates: person; company/team templates: team)
  technologies/             tech/stack inventory (template: technology); docs/ for ingested tech docs
  snippets/                 reusable code (template: snippet)
  concepts/                 concepts + patterns (type: pattern) + glossary terms (type: glossary)
                            + open questions (type: question) + comparisons
  archives/<year>/<slug>/   completed projects, moved wholesale from projects/
```

## Routing table

| This happened | File it as | Where |
|---|---|---|
| Found/fixed a bug | `bug` | `projects/<slug>/bugs/YYYY-MM-DD-<slug>.md` |
| Chose between approaches | `decision` | `projects/<slug>/decisions/YYYY-MM-DD-<slug>.md` |
| "We should later..." / tech debt | `improvement` | `projects/<slug>/improvements/<slug>.md` |
| Work session ended (`/save`) | session note | `projects/<slug>/notes/YYYY-MM-DD-<topic>.md` (known project) or `sessions/YYYY-MM-DD-<topic>.md` (ambiguous) |
| Meeting happened | `meeting` | `projects/<slug>/notes/` (project) or `sessions/YYYY-MM-DD-<topic>.md` (general) |
| Prod broke | `incident` | `operations/incidents/YYYY-MM-DD-<slug>.md` |
| Documented a procedure | `runbook` | `operations/runbooks/<service>-<action>.md` |
| Design/architecture spec | `design` | `projects/<slug>/design/` |
| Reusable code worth keeping | `snippet` | `snippets/<slug>.md` |
| Tech enters the stack | `technology` | `technologies/<name>.md` (one page per technology) |
| Docs ingested for a tech | source note | `technologies/docs/<name>-<topic>.md`, linked from the tech page |
| Learned a pattern | concept/source | `concepts/` |
| Met/learned about a person (colleague, client, partner) | `person` | `entities/<Name>.md` |
| Learned about a company or team | `team` | `entities/<name>.md` |
| Encountered a code repository | source | `sources/<repo>.md` |
| Ingested a document/URL | source | `sources/<slug>.md` (summary; raw file stays in `.raw/`) |
| Captured a source, not yet written up | source | `sources/incoming/<slug>.md` (triage queue — process later) |
| Research synthesis (`/autoresearch`) | source | `sources/research/<slug>.md` |
| New service/system encountered | `service` | `operations/services/<name>.md` |
| New jargon/acronym heard | `glossary` | `concepts/<term>.md` |
| Figured out a company process | `process` | `operations/processes/<name>.md` (link its `tools:` + `project:`) |
| Person/group/event from private life (only if `wiki/life/` exists) | `life-person` / `life-group` / `life-event` / `life-place` | `life/people/`, `life/groups/`, `life/events/`, `life/travel/`, `life/places/` — see [[personal-network-conventions]] |
| Project finished | — | move `projects/<slug>/` → `archives/<year>/<slug>/`, set the project note status to `archived` |

Cross-project note → see next section. Unsure which project → ask, don't guess.

## Cross-project and project-less knowledge

The rule: **knowledge lives once, links many times. Never duplicate a note into two projects.**

- **Belongs to no project** → it doesn't go in `projects/` at all. Reusable knowledge goes to its type's home: tech → `technologies/`, code → `snippets/`, patterns/terms/explanations → `concepts/`. Ongoing ops → `operations/`; people/companies → `entities/`. Projects are only for work with an outcome and an end.
- **Knowledge shared by 2+ projects** → same thing: it's reference, so it lives in its home (`technologies/`, `snippets/`, `concepts/`, or the relevant technology/service page), and each project note wikilinks it. If both projects hit the same postgres quirk, that's a Gotcha on the `postgres` tech page (i.e. its `technologies/` page), not two bug notes.
- **A decision/bug/improvement that concretely affects 2+ projects** → file it ONCE, in the project where it surfaced (or the one owning the fix), and set `project:` to a list: `project: [slug-a, slug-b]`. Wikilink it from the other project's main note. Dashboards filter with `project.contains("slug-a")`.
- **Promotion**: when a note written inside one project turns out to matter to a second one, promote it — move the file to its home (`technologies/`/`snippets/`/`concepts/`, or merge into the tech/service page), leave wikilinks from both projects. Move, don't copy; update `related:` links after moving.

Litmus test when filing: "if this project ended tomorrow, is the note dead?" Dead with the project → `projects/<slug>/`. Still useful → `technologies/` / `snippets/` / `concepts/` / `operations/`.

## Frontmatter contract

Every engineering note carries `type`, `title`, `project`, `status`, `created`, `updated`, `tags`. Dashboards (engineering.base) key on these — a note with missing `type`/`project`/`status` is invisible to them. `wiki-lint` should flag violations.

Project notes may also carry `portfolio:` to classify the project at a glance (the engineering.base **Project Portfolio** view groups by it):

- `main-work` — the main work project(s) in focus (template default)
- `side-work` — work-related but secondary (side client, support work)
- `personal` — personal projects and experiments (only on a vault you keep on your own machine; see [[personal-network-conventions]])

Keep it stable when the project is archived. The field is optional; projects without it appear ungrouped.

`project:` is a single slug, a list (`[slug-a, slug-b]` for notes affecting several projects), or `cross` for company-wide notes with no specific project.

Status lifecycles:

- bug: `open → investigating → fixed | wontfix` (root cause filled before `fixed`)
- improvement: `idea → planned → in-progress → done | rejected`
- decision: `proposed → accepted → superseded` (set `supersedes:` on the replacement)
- incident: `open → resolved → postmortem-done` (action items link to improvement/bug notes)
- design: `exploring → spec → shipped`
- runbook: `evergreen`, bump `last_verified` whenever executed successfully

## Technology pages

One page per technology in the stack: `technologies/<name>.md` from `_templates/technology.md`. This is the inventory — languages, frameworks, libraries, databases, infra, services, design tools.

Rules:

- `projects:` frontmatter lists every project slug using it; the "What we use it for" table explains purpose per project. Keep both in sync with each project's `stack:` field (stack entries are wikilinks to tech pages).
- `status:` is radar-style: `trial → adopted → deprecated → retired`. Deprecating a tech → link the `decision` note that killed it.
- **Ingesting documentation for a tech** ("ingest <url> for <tech>"): run wiki-ingest/defuddle as usual, file the source note under `technologies/docs/`, then update the tech page — append the source to `sources:` and "## Ingested documentation", and fold anything that changes how we use it into "## How we use it" / "## Gotchas". The tech page stays the single readable summary; source notes hold the detail.
- Bugs caused by a tech's behavior link both ways (bug note ↔ tech page Gotchas).

Dashboard: engineering.base "Tech Radar" view (grouped by category).

## Org map: people, teams, services, glossary, processes

The "who/what/how" layer — highest-value queries a work brain answers: *who owns X, who do I ask about Y, what does term Z mean, how do we deploy*.

- **People** (`entities/`): every person — colleagues, clients, partners. Factual and professional only — role, expertise, what they own, how to engage. Rule: nothing you wouldn't be comfortable with the person reading. No opinions, no performance judgments. Interaction log = context ("agreed Y on date"), not surveillance.
- **Companies / teams** (`entities/`): mission, members, owned services, intake process. Members are the join point: the team's `members:` frontmatter + `## Members` table wikilink each person page, and each person page points back via `team:`. The `engineering.base` **Teams** view lists teams with their members. People and organizations share `entities/` — it is the single org map.
- **Services** (`operations/services/`): one page per running system. Distinct from technology pages: postgres = technology (`technologies/`), billing-db = service (an instance, with an owner and incidents). Services wikilink their `tech:`, `owner_team:`, runbooks, and incident notes — incidents and runbooks link back. "Who to page" lives here.
- **Glossary** (`concepts/`): one page per term, cheap to capture the moment jargon appears in a meeting. Ask-don't-guess: if the agent meets an unknown acronym in a session, it should check the glossary before asking.
- **Processes** (`operations/processes/`): deploy flow, access requests, release rituals. Like runbooks but organizational. Every process wikilinks the **tools** it depends on (`technologies/` pages, mirrored in the `tools:` frontmatter) and, if it serves one, the **project** it belongs to (`project:` + a link to that project's main note). Bump `last_verified` when followed successfully.

Everything wikilinks: person → team → services → tech → projects → bugs/incidents. wiki-query walks these chains, so a well-linked page multiplies the value of every other page.

## Access and infrastructure note

If you use the vault to operate real machines (servers, jump hosts, databases, cloud accounts), keep **one** page for access, `operations/Access and infrastructure.md`, and link the per-task runbooks and services from it:

- host aliases (the real ones live in `~/.ssh/config`), which key or account to use, and what privileges it has;
- mistakes not to repeat (commands that locked an account, services that must not be restarted);
- **never** passwords, tokens or private keys — only the *name* of the password-manager entry that holds them.

Agents read this page before connecting to any machine, and update it (and the matching runbook) in the same commit that creates or changes an access, key, service or long-running job.

## Starting a new project

1. Create `wiki/projects/<slug>/<Project Name>.md` from `_templates/project.md` (+ empty `bugs/ decisions/ improvements/ notes/`). The file name is the project's `title:`, unique in the vault, without `/ \ : * ? " < > | # ^ [ ]`. Vaults from before structure v14 still have `_project.md`; `/migrate` renames them.
2. Add the project to [[hot]] under Active context
3. Log it in [[log]]

## Role checklists — what belongs in here

**Developer:** every non-trivial bug (symptom + root cause, not just the fix), every architecture/library decision, tech-debt improvements as you spot them, snippets you'd otherwise re-google, per-session `/save`.

**Operations:** every incident within 24h while memory is fresh, runbook for anything done twice, infra/services as entity notes under `technologies/`, verify+bump runbooks when used.
