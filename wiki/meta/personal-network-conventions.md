---
type: meta
title: "Personal Network Conventions"
created: 2026-11-08
updated: 2026-11-08
status: evergreen
tags:
  - meta
  - conventions
  - personal-network
related:
  - "[[Meta Index]]"
  - "[[engineering-conventions]]"
---

# Personal Network Conventions

Optional layer for vaults that also hold the user's **personal life** (people, groups, events, trips, places) next to the work-oriented engineering layout. It is independent of projects: nothing in `wiki/projects/` depends on it, and a vault that never creates `wiki/life/` is unaffected.

Navigation: [[Meta Index]] | [[engineering-conventions]] | `life-network.base` (dashboard)

## Switching it on

Run `bash bin/setup-life.sh` from the vault root. It creates the folders below and installs a **pre-push guard** (`bin/hooks/pre-push`) that refuses any push carrying `wiki/life/` to the public tablinum repository. It refuses to run when:

- `origin` has push `DISABLED`, or there is no `origin` but a remote has push `DISABLED` — that is the tablinum work-laptop setup;
- any remote (any push URL, any host or SSH alias) can push to the public tablinum repository.

These checks are a heuristic, not a guarantee: a work laptop whose `origin` is a company git server isn't recognised, so don't run it there. Use it only on your own machine, with a **private** `origin` of your own and tablinum as a fetch-only `upstream`:

```bash
git remote add upstream https://github.com/CoderVinz/tablinum.git
git remote set-url --push upstream DISABLED
git branch -u upstream/main     # bin/sync.sh pulls machinery from the tracking branch
git push origin main            # back up to your private origin (name it explicitly)
```

`bin/sync.sh` rebases your local commits onto upstream, so after a sync the backup push needs `git push --force-with-lease origin main` (it refuses if origin has commits you haven't seen). A bare `git push` goes to `upstream` and fails on `DISABLED`, which is safe. The guard checks the whole history of what you push: a repository that ever had `wiki/life/` in its history can never push to tablinum again, even after deleting the folder. Propose machinery changes from a clean clone instead.

Agents never create `wiki/life/` on their own. In a machinery clone that pushes to tablinum, install the guard too: `cp bin/hooks/pre-push .git/hooks/pre-push`.

## Layout

```
wiki/life/
  people/      one note per person          (template: life-person)
  groups/      recurring groups of people   (template: life-group)
  events/      parties, outings, weekends   (template: life-event)
  travel/      trips                        (template: life-event)
  places/      meaningful places            (template: life-place)
```

Work contacts and companies stay in `wiki/entities/`; personal people live here. The `life-network.base` view lists everything under `wiki/life/` that is not a `meta` page, grouped by type, plus a timeline by year.

## Frontmatter

| Field | Used by | Meaning |
|---|---|---|
| `type` | all | `family \| friend \| acquaintance \| colleague` for people, otherwise `group`, `event`, `place` |
| `relationship_status` | people | `confirmed \| probable \| candidate` |
| `confidence` | events, places | `confirmed \| probable \| candidate` |
| `participants`, `participants_status` | events | who was there, and whether the roster is `complete`, `partial` or `unknown` |
| `groups`, `members`, `events`, `people` | all | wikilinks that connect the layer |
| `sensitive` | all | `true` for anything about people; keep the vault private |

## Certainty rules

- **confirmed** — the user said so, or at least two independent sources agree (for example a photo album and a chat).
- **probable** — one good source or consistent circumstantial evidence.
- **candidate** — a hint only. Never present a candidate as a fact.
- A presence is recorded only if it is confirmed or probable. Being a member of a chat is **not** evidence of attending an event.
- Do not infer people from faces in photos.
- Keep a single queue page (for example `wiki/life/Candidates to confirm.md`) with open questions, and clear it in batches with the user instead of interrupting every session.

## Privacy

Keep out of the vault, even in a private one: phone numbers, e-mails, street addresses of other people, health data, money matters of third parties, and private conflicts. Keep originals, transcripts and media outside the vault and link to a source note that only holds an index and a short description.

Use `sensitive: true` on every person, group and event note and never copy this layer into a public repository.

The agent you use reads these notes like any other, so they reach its model provider. The optional tools that can send pages elsewhere skip `wiki/life/` in bulk runs: the tiling check (remote Ollama) and contextual prefixing (`--all --allow-egress`); naming a single life page explicitly still sends it. `sensitive:` itself is a label; nothing else reads it.
