## Concurrency (v1.7+)

**Preferred when available — `tablinum-wiki` MCP tools.** If `wiki_write`, `wiki_edit`, `wiki_log` and `wiki_hash` are among your tools (server in `mcp/tablinum-wiki/`), use them for every page write instead of the manual steps below: `wiki_write` takes and releases the page lock, enforces the frontmatter contract, refuses text that matches known secret patterns, fills `created`/`updated` and allocates the page address atomically through `scripts/allocate-address.sh`; `wiki_log` adds the log entry at the top of `wiki/log.md`. To change part of an existing page use `wiki_edit` (exact, unique passage); to rewrite it, call `wiki_hash` first and pass it as `base_hash` with `mode="replace"`. A refusal means fix the content, never write the file directly. Without these tools, follow the manual procedure below.

Session-note writes MUST be preceded by `wiki-lock acquire`:

```bash
NOTE_PATH="wiki/concepts/<slug>.md"   # or wiki/concepts/, wiki/meta/, etc.
bash scripts/wiki-lock.sh acquire "$NOTE_PATH" || {
  echo "skipped: $NOTE_PATH currently locked by another writer"; exit 0
}
# … write the note via §Transport-selected method …
bash scripts/wiki-lock.sh release "$NOTE_PATH"
```

For multi-file saves (e.g., session note + index update + log append), acquire each lock in sorted-path order to avoid deadlocks. Index/log/hot updates lock just like content pages.

See `skills/wiki-ingest/SKILL.md` §Concurrency for the full lock semantics.

---
