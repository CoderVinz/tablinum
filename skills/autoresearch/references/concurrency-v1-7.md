## Concurrency (v1.7+)

**Preferred when available — `tablinum-wiki` MCP tools.** If `wiki_write`, `wiki_edit`, `wiki_log` and `wiki_hash` are among your tools (server in `mcp/tablinum-wiki/`), use them for every page write instead of the manual steps below: `wiki_write` takes and releases the page lock, enforces the frontmatter contract, refuses text that matches known secret patterns, fills `created`/`updated` and allocates the page address atomically through `scripts/allocate-address.sh`; `wiki_log` adds the log entry at the top of `wiki/log.md`. To change part of an existing page use `wiki_edit` (exact, unique passage); to rewrite it, call `wiki_hash` first and pass it as `base_hash` with `mode="replace"`. A refusal means fix the content, never write the file directly. Without these tools, follow the manual procedure below.

The research loop is a high write-rate skill (often 10-30 page writes per topic). Every wiki page write MUST be preceded by `wiki-lock acquire <path>`:

```bash
bash scripts/wiki-lock.sh acquire wiki/sources/<slug>.md || sleep 2 && bash scripts/wiki-lock.sh acquire wiki/sources/<slug>.md
# … write via §Transport-selected method …
bash scripts/wiki-lock.sh release wiki/sources/<slug>.md
```

If autoresearch is invoked in parallel (e.g., two `/autoresearch` commands fired at once on overlapping topics), the locks ensure that the same source/concept/entity page is written by only one loop at a time. The losing acquire skips that page for the current pass and logs `wiki/log.md`; the page will be picked up in the next iteration of the winning loop's pass.

See `skills/wiki-ingest/SKILL.md` §Concurrency for the full lock semantics.

---
