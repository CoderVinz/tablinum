# Topic hot cards (optional)

`wiki/hot.md` is read at the start of every session. In a vault with many topics it grows without bound and every session pays for entries that have nothing to do with its task. Topic cards split it: **a router plus one card per topic.** Nothing changes for a vault without a `wiki/hot/` folder.

## Layout

```
wiki/hot.md                      router: what is open per topic, one line each, link to the card (about 40 lines)
wiki/hot/<topic>.md              recent or still-open entries of one topic (each under about 7 KB)
wiki/archives/<year>/hot-archive/hot-archive-<topic>.md
                                 older entries, moved verbatim; found by search, not read by default
```

Topics are the areas you actually work in (for example `project-a`, `home`, `tools`, `finance`). A topic with nothing recent has no card; the router says where to search instead.

## Rules

- **Reading.** Read the router; open only the card of the topic at hand. Do not read all cards.
- **Writing.** At the end of a session add one dated line at the top of the matching card. Touch the router only when what is open changes (a new thread, a closed one).
- **Eviction.** Entries older than about 60 days that are not open move verbatim to the topic's archive page. `distill` applies this; `save`, `wiki-ingest`, `autoresearch`, the `session-close` skill and the Stop hook follow the layout when the folder exists.
- **Router entries are one line.** Detail belongs in the card or, better, in the project or concept page the line links to.

## Migrating an existing `hot.md`

1. Group the entries by topic (a regex table is enough for a first pass; check the leftovers by hand).
2. Write each group to `wiki/hot/<topic>.md`; keep recent or open entries there, move the rest to the archive page. Check that the number of entries before and after is the same.
3. Replace `wiki/hot.md` by the router. Commit.
