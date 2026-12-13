# Hybrid search over the vault (optional)

Reading whole pages to find one fact is the main cost of a long-lived vault. A hybrid index (keyword match + embeddings, fused by rank) returns the right passages with short excerpts, so an agent opens a page only when the excerpt is not enough. Nothing here is required: without it the skills use the existing path (`hot.md`, `index.md`, pages) and `wiki-retrieve`.

## What `bin/setup-search.sh` installs

- [`obsidian-hybrid-search`](https://github.com/flowing-abyss/obsidian-hybrid-search) (MIT) 0.17.10, installed with `npm ci` from `bin/search/package-lock.json` (every dependency pinned and integrity-checked) into `~/.local/share/tablinum-search` — **outside the repository**. SQLite FTS5 + `sqlite-vec` + a ~120 MB local multilingual embedding model; no API key, text never leaves the machine (the only network use is the model download and an npm version check).
- An index file `wiki/.obsidian-hybrid-search.db`. It contains copies of the page text: the script adds it to `.git/info/exclude` (not `.gitignore`, which `sync-upstream.sh` treats as machinery). **Never commit it. Never delete it by hand** — a search then creates an empty one and every query returns nothing until `ohs reindex`.
- Nothing in your agent configuration: the script prints the MCP entry and you add it.

Read the package's code before installing it: it runs with your permissions, and `--ignore-scripts` only skips install-time scripts, not the package itself. Three locked dependencies declare install scripts (`onnxruntime-node`, twice, and `protobufjs`); they are not needed on macOS arm64. If a native module is reported missing on your platform, read those scripts and rerun with `TABLINUM_SEARCH_ALLOW_SCRIPTS=1`. Setting `OHS_VERSION` to another version skips the lockfile (dependencies are then not pinned). To upgrade, regenerate the lockfile (`npm install --package-lock-only --ignore-scripts` in a scratch folder) and review the diff.

```bash
bash bin/setup-search.sh --dry-run     # the plan
bash bin/setup-search.sh               # install + index (a few minutes for ~700 notes)
bash bin/setup-search.sh --check       # status + a probe query
bash bin/setup-search.sh --print-mcp   # MCP entries for Claude/Cursor and for OpenCode
bash bin/setup-search.sh --uninstall   # only removes a directory this script created
```

## How agents should use it

1. Do not search when the path is known, the page is open, or the task needs no lookup.
2. For exact strings (host names, file names, error messages) use `grep` first: embeddings blur them.
3. One broad query in natural language close to the page's own vocabulary, `limit` 3–5 and a short `snippet_length`; open one result before searching again.
4. If the first result is wrong: **one** reformulation from a different angle (not a paraphrase), then narrow with `scope` or `tag`, or fall back to `grep`.
5. Folders tell what a page is (`operations/runbooks` procedures, `technologies` systems, `archives` history).

## Measured on one vault (about 700 notes, 16 hand-picked questions)

| Setup | Right page first | In top 3 | In top 5 | Time per query |
|---|---|---|---|---|
| obsidian-hybrid-search, default | 11 | 14 | 16 | 1 s |
| same + cross-encoder rerank (~570 MB) | 12 | 14 | 16 | 11 s |
| qmd, hybrid, no rerank | 9 | 15 | 15 | 1 s |
| qmd, hybrid + LLM rerank (~2.2 GB of models) | 9 | 15 | 15 | 8 s |
| `wiki-retrieve` (224 of 733 pages indexed) | 12 | 14 | 14 | 1 s |

Small anecdotal sample judged by hand, not reproducible as is: differences of one or two questions are noise. The reranker did not pay for its latency here, so it stays off.
