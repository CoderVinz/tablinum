---
name: session-close
description: Use at the end of a work session in a tablinum vault, or when the user says "wrap up", "close the session", "save everything". Logs what was done, refreshes the hot cache, checks page locks, and commits; pushes only to the user's own private remote.
---

# Session close

Use the `tablinum-wiki` MCP tools (`wiki_edit`, `wiki_write`, `wiki_log`, `wiki_hash`) when they are available; otherwise take the page lock by hand (`bash scripts/wiki-lock.sh acquire|release <path>`).

0. **Session note**: if the session produced knowledge worth keeping and no `/save` ran yet, run `/save` first (it files the note in the right project folder); this skill does not duplicate it.
1. **Log**: one `wiki_log` entry per piece of work finished in this session (short type such as update, feature, fix, maintenance, decision; a title; 1-4 bullets linking the pages touched). Do not repeat entries already written during the work.
2. **Hot cache** (`wiki/hot.md`): add a dated line at the top for what the next session must know at once (work in progress, things waiting on someone, fresh decisions); shorten or remove lines about work that is now finished. Edit it with `wiki_edit` for a targeted change, or `wiki_hash` followed by `wiki_write` with mode=replace to rewrite it.
3. **Open work**: what the next session needs goes in the hot cache (step 2); real follow-ups go where the conventions put them (an `improvement` or `bug` note in the project). A harness task list is fine in addition, never instead.
4. **Locks**: `bash scripts/wiki-lock.sh list` must be empty. Release your own; clear abandoned ones with `bash scripts/wiki-lock.sh clear-stale --max-age 3600`.
5. **Checks**: no secrets in the staged diff (passwords, tokens, private keys); no stray temporary files in the vault root; clean `git status` after the commit.
6. **Commit**: the auto-commit hook fires only on the client's own Write/Edit tools, so writes made through the MCP tools are not committed yet. Run `git status`, stage only the files of this work, and commit (short message, `wiki: ...` for content). **Push** only if the vault has a private remote of the user's and the user asks: on a tablinum work laptop push is disabled by design, and a vault with `wiki/life/` never pushes to a public repository (the `bin/hooks/pre-push` guard refuses it). Never force-push without asking.
7. **Tell the user** in a few lines what was done, what is left and what waits on them.
