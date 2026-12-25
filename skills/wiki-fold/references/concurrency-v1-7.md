## Concurrency (v1.7+)

**Preferred when available — `tablinum-wiki` MCP tools.** If `wiki_write`, `wiki_edit`, `wiki_log` and `wiki_hash` are among your tools (server in `mcp/tablinum-wiki/`), use them for every page write instead of the manual steps below: `wiki_write` takes and releases the page lock, enforces the frontmatter contract, refuses text that matches known secret patterns, fills `created`/`updated` and allocates the page address atomically through `scripts/allocate-address.sh`; `wiki_log` adds the log entry at the top of `wiki/log.md`. To change part of an existing page use `wiki_edit` (exact, unique passage); to rewrite it, call `wiki_hash` first and pass it as `base_hash` with `mode="replace"`. A refusal means fix the content, never write the file directly. Without these tools, follow the manual procedure below.

The fold-page write in commit mode MUST be preceded by `wiki-lock acquire`:

```bash
FOLD_PATH="wiki/folds/${FOLD_ID}.md"
bash scripts/wiki-lock.sh acquire "$FOLD_PATH" || {
  echo "FAIL: another writer holds $FOLD_PATH; aborting fold."; exit 75
}
# … write the fold via Write/Edit (which fires the PostToolUse hook) …
bash scripts/wiki-lock.sh release "$FOLD_PATH"
```

Fold pages are deterministically named (`fold-k{K}-from-{DATE}-to-{DATE}-n{COUNT}.md`), so two parallel folds with the same parameters target the same path. Without the lock, they could overwrite each other's outputs. The duplicate-detection check inside this skill (already documented below) handles the "fold already exists" case at the SKILL level; the lock handles the in-flight-write race at the OS level.

Dry-run mode does not acquire a lock (no writes happen).

See `skills/wiki-ingest/SKILL.md` §Concurrency for the full lock semantics.

---
