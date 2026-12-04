# tablinum-wiki (MCP server)

Writes to a tablinum vault the safe way, from any MCP client (OpenCode, Claude Code, Copilot, ...).

| Tool | What it does |
|---|---|
| `wiki_write(path, content, mode, base_hash, dry_run)` | Creates or replaces a page under `wiki/`. Takes the page lock (`scripts/wiki-lock.sh`), checks the frontmatter contract, refuses text that matches known secret patterns (a heuristic, not a guarantee), fills `created`/`updated`/`address`, writes atomically. |
| `wiki_edit(path, old_text, new_text, replace_all)` | Replaces an exact, unique passage of an existing page under the lock; same secret and frontmatter checks; bumps `updated`. For small changes to long pages. |
| `wiki_log(type, title, bullets)` | Adds `## [today] type \| title` plus bullets at the top of `wiki/log.md` (append-only) and bumps its `updated`. |
| `wiki_hash(path)` | Content hash of a page; pass it as `base_hash` when replacing, so a page that changed meanwhile is never overwritten blindly. |

## What `wiki_write` checks

- **Path**: relative to `wiki/`, `.md` only, no `..`, no symlink escape, not `log.md` (use `wiki_log`), not under `wiki/life/` unless the personal layer is switched on (`bin/setup-life.sh`).
- **Replace**: needs `base_hash` from `wiki_hash`, so a page changed meanwhile is never overwritten.
- **Edits on older pages**: `wiki_edit` refuses only frontmatter problems the edit introduces; pages that predate the contract (for example `hot.md` without `created`) stay editable, with a warning.
- **Frontmatter**: `type`, `title`, `created`, `updated`; `project` and `status` for engineering notes (`bug`, `decision`, `design`, `improvement`, `incident`, `runbook`, `snippet`, `project`; `project` for `meeting`), because the dashboards key on them. A status outside the documented lifecycle is a warning.
- **Secrets**: private keys, GitHub/Slack/AWS/`sk-` tokens, JWTs, password/token assignments whose value mixes letters and digits (and 8+ characters), credentials in URLs. The message says what matched, never the value.
- **Local rules**: optional `.vault-meta/privacy-patterns.txt`, one regex per line, for things only you know are off limits (IBAN shapes, ids). Nothing personal ships with this server.
- **Links**: unresolved `[[wikilinks]]` come back as warnings.
- **Concurrency**: the page is locked while it is written; a page locked by someone else is refused after a few retries. Addresses come from `scripts/allocate-address.sh` when DragonScale addresses are enabled (`bash bin/setup-dragonscale.sh`).

Page locks and address allocation use the vault's `scripts/wiki-lock.sh` and `scripts/allocate-address.sh`, which need the `flock` command (not part of a default macOS install) and have no fallback without it, so the write is refused when it is missing.

It does not commit, and the vault's auto-commit hook does not see these writes (it fires only on the client's own Write/Edit tools): commit them at session close (`session-close` skill) or by hand.

## Run

```bash
TABLINUM_VAULT=/path/to/vault uv run --script mcp/tablinum-wiki/server.py
```

Without `TABLINUM_VAULT` it looks for a vault (a directory with `wiki/` and `scripts/wiki-lock.sh`) upwards from the working directory.

OpenCode (`opencode.json`, under `mcp.servers` or `mcp`):

```json
"tablinum-wiki": {
  "type": "local",
  "command": ["/usr/bin/env", "TABLINUM_VAULT=/path/to/vault", "uv", "run", "--script", "/path/to/vault/mcp/tablinum-wiki/server.py"]
}
```

## Test

```bash
python3 -I mcp/tablinum-wiki/test_wikitools.py
```
