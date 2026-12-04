#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.10"
# dependencies = ["mcp>=1.9,<2"]
# ///
"""tablinum-wiki: MCP server that writes to a tablinum vault the safe way.

Tools:
  wiki_write  create or replace a page: page lock, frontmatter contract, secret screening,
              address allocation, atomic write
  wiki_edit   replace an exact passage of an existing page (same checks, bumps `updated`)
  wiki_log    add an entry at the top of wiki/log.md
  wiki_hash   hash of a page, to pass as base_hash when replacing it

The vault is found from TABLINUM_VAULT, or from the working directory upwards.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from mcp.server.fastmcp import FastMCP  # noqa: E402
from mcp.types import ToolAnnotations  # noqa: E402

import wikitools  # noqa: E402

INSTRUCTIONS = """Use these tools for every write to a tablinum vault's wiki/ instead of editing files directly:
they take the page lock, enforce the frontmatter contract, refuse text that matches known secret patterns (a heuristic, not a guarantee) and allocate the page address.
- New page: wiki_write(mode="create") with the full page, frontmatter first (type, title; project and
  status for engineering notes). created/updated/address are filled in. wiki/life/ only if it exists.
- Change a page: read it, call wiki_hash, then wiki_write(mode="replace", base_hash=...) with the whole
  new page. If it refuses because the page changed, read it again and merge.
- Small change to an existing page: wiki_edit(path, old_text, new_text) with an exact, unique passage.
- Log: wiki_log(type, title, bullets). Never edit wiki/log.md by hand.
- On a refusal, fix the content (e.g. replace a secret with the password-manager item name); never work
  around it by writing the file directly. Warnings (unresolved wikilinks, odd status) are not errors.
- These tools do not commit, and the vault's auto-commit hook does not see MCP writes (it fires on the
  client's own file tools only): commit them at session close (skill session-close) or ask the user."""

mcp = FastMCP("tablinum-wiki", instructions=INSTRUCTIONS)

WRITE = ToolAnnotations(title="Write wiki page", readOnlyHint=False, destructiveHint=True,
                        idempotentHint=False, openWorldHint=False)
LOG = ToolAnnotations(title="Add wiki log entry", readOnlyHint=False, destructiveHint=False,
                      idempotentHint=False, openWorldHint=False)
EDIT = ToolAnnotations(title="Edit wiki page", readOnlyHint=False, destructiveHint=True,
                       idempotentHint=False, openWorldHint=False)
READ = ToolAnnotations(title="Wiki page hash", readOnlyHint=True, openWorldHint=False)


def _run(fn, *a, **kw) -> str:
    try:
        return json.dumps({"ok": True, **fn(wikitools.find_vault(), *a, **kw)}, ensure_ascii=False)
    except wikitools.WikiError as e:
        return json.dumps({"ok": False, "error": str(e)}, ensure_ascii=False)


@mcp.tool(annotations=WRITE)
def wiki_write(path: str, content: str, mode: str = "create", base_hash: str = "", dry_run: bool = False) -> str:
    """Create or replace a wiki page safely.

    path: relative to wiki/, e.g. "projects/foo/notes/2026-12-01-idea.md".
    content: the whole page, starting with YAML frontmatter (type, title, and project/status for
      engineering notes). `created`, `updated` and `address` are filled in for you.
    mode: "create" (fails if the page exists) or "replace" (fails if it does not).
    base_hash: required for replace: the hash from wiki_hash/a previous write; refuses if the page changed since.
    dry_run: validate only; the page is not written (the page lock is still taken briefly).
    Refuses text that looks like a secret (keys, tokens, passwords with a value): keep only the name
    of the password-manager item. wiki/log.md is not writable here; use wiki_log.
    """
    return _run(wikitools.write_page, path, content, mode=mode, base_hash=base_hash or None, dry_run=dry_run)


@mcp.tool(annotations=EDIT)
def wiki_edit(path: str, old_text: str, new_text: str, replace_all: bool = False) -> str:
    """Replace an exact passage of an existing wiki page (path relative to wiki/), under the page lock.

    old_text must match exactly and be unique (add context or set replace_all). `updated` is bumped,
    the frontmatter is re-validated and secrets in new_text are refused. Prefer this to wiki_write for
    small changes to long pages. Not for wiki/log.md (use wiki_log).
    """
    return _run(wikitools.edit_page, path, old_text, new_text, replace_all=replace_all)


@mcp.tool(annotations=LOG)
def wiki_log(type: str, title: str, bullets: list[str] | None = None) -> str:
    """Add an entry at the top of wiki/log.md as `## [today] type | title` with bullet lines.

    type: short lowercase slug (update, ingest, fix, decision, maintenance, ...).
    Entries are append-only: this never edits past entries. Text that matches known secret patterns is refused (a heuristic, not a guarantee).
    """
    return _run(wikitools.add_log_entry, type, title, bullets or [])


@mcp.tool(annotations=READ)
def wiki_hash(path: str) -> str:
    """Return the content hash of a wiki page (use it as base_hash with wiki_write mode=replace)."""
    return _run(wikitools.read_hash, path)


if __name__ == "__main__":
    mcp.run()
