#!/usr/bin/env python3
"""Mechanical health checks for the wiki. Read-only, standard library only, no network.

Does the part of wiki-lint that needs no judgement, so the agent reads the findings instead of every page:

  dead-links      [[wikilinks]] and embeds that match no file, path or alias
  orphans         pages no other page, canvas or base links to
  frontmatter     no frontmatter, or missing type / status / created / updated / tags (meta pages: type / updated)
  empty-sections  headings with nothing under them
  duplicates      two notes with the same file name, or the same `address:`

Usage:
  python3 scripts/wiki-check.py                      report for people and agents
  python3 scripts/wiki-check.py --json               the same as JSON
  python3 scripts/wiki-check.py --only dead-links    one or more checks, comma separated
  python3 scripts/wiki-check.py --under projects/    only findings in pages under this folder

Exit code: 0 nothing found, 1 findings, 2 wrong usage.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import unicodedata
from collections import defaultdict
from pathlib import Path
from urllib.parse import unquote

CHECKS = ("dead-links", "orphans", "frontmatter", "empty-sections", "duplicates")
REQUIRED = ("type", "status", "created", "updated", "tags")
NOT_PAGES = {"AGENTS.md", "CLAUDE.md", "GEMINI.md"}  # agent instructions, not notes
ENTRY_PAGES = {"index.md", "_index.md", "hot.md", "log.md", "overview.md", "dashboard.md", "getting-started.md"}
HISTORY = ("log.md", "log/", "folds/", "meta/lint-reports/")  # append-only text: old links may be dead on purpose
FENCE = re.compile(r"^((?:[ \t]|>)*(?:(?:[-*+]|\d+[.)])[ \t]+)?)(`{3,}|~{3,})(.*)$")
INLINE_CODE = re.compile(r"(?<!`)(`+)(?!`).+?(?<!`)\1(?!`)")
COMMENT = re.compile(r"<!--.*?-->|%%.*?%%", re.S)
WIKILINK = re.compile(r"\[\[([^\[\]]+)\]\]")
MDLINK = re.compile(r"\]\(<?([^)<>]+?\.md)(?:#[^)>]*)?>?\)")
FRONTMATTER = re.compile(r"\A---[ \t]*\n(.*?)\n---[ \t]*(?:\n|\Z)", re.S)
HEADING = re.compile(r"^(#{1,6})\s+(.+?)\s*$")


def blank_code(text: str) -> str:
    """Drop code and comments but keep the line count. An unclosed fence runs to the end, as in Markdown."""
    out, fence, quoted = [], "", False
    for line in text.split("\n"):
        m = FENCE.match(line)
        if fence and quoted and not line.lstrip().startswith(">"):
            fence = ""  # a fence opened in a quote or callout ends with it
        if fence:
            if m and m.group(2).startswith(fence) and not m.group(3).strip():
                fence = ""
            out.append("")
        elif m and not (m.group(2)[0] == "`" and "`" in m.group(3)):
            fence, quoted = m.group(2), ">" in m.group(1)
            out.append("")
        else:
            out.append(INLINE_CODE.sub("", line))
    return COMMENT.sub(lambda c: "\n" * c.group(0).count("\n"), "\n".join(out))


def norm(s: str) -> str:
    return unicodedata.normalize("NFC", s).lower()  # macOS may store accents decomposed


def value(raw: str) -> str:
    """A scalar without quotes or trailing comment; "" when YAML would read it as empty."""
    raw = raw.strip()
    if raw[:1] in ("'", '"'):
        return raw[1:].split(raw[0])[0].strip()
    raw = re.sub(r"(^|\s)#.*", "", raw, flags=re.S if raw.startswith("#") else 0).strip()
    return "" if raw.lower() in ("null", "~", "[]", "{}") else raw


def frontmatter(text: str) -> tuple[dict[str, str] | None, int]:
    """Top-level keys with their raw value (block lists included) and the length of the block."""
    m = FRONTMATTER.match(text)
    if not m:
        return None, 0
    fields: dict[str, str] = {}
    key = None
    for line in m.group(1).split("\n"):
        km = re.match(r"^([A-Za-z_][\w-]*):(.*)$", line)
        if km:
            key = km.group(1)
            fields[key] = km.group(2).strip()
        elif key and line.strip():
            fields[key] += "\n" + line.strip()
    return fields, m.end()


def aliases(fields: dict[str, str]) -> list[str]:
    raw = fields.get("aliases") or fields.get("alias") or ""
    if raw.startswith("["):
        return [(a or b or c).strip() for a, b, c in re.findall(r"\"([^\"]*)\"|'([^']*)'|([^\[\],\"'\s][^,\]]*)", raw)]
    return [value(i.strip().removeprefix("- ")) for i in raw.split("\n") if value(i.strip().removeprefix("- "))]


def link_target(raw: str) -> str:
    return raw.replace("\\|", "|").split("|")[0].split("#")[0].split("^")[0].strip()


def tails(rel: str) -> list[str]:
    parts = norm(rel).split("/")
    return ["/".join(parts[i:]) for i in range(len(parts))]


class Vault:
    def __init__(self, root: Path):
        self.wiki = root / "wiki"
        self.text: dict[str, str] = {}
        self.fields: dict[str, dict[str, str] | None] = {}
        self.start: dict[str, int] = {}
        self.where: dict[str, set[str]] = defaultdict(set)  # what a link can say -> files it can mean
        self.other: list[Path] = []
        for p in sorted(self.wiki.rglob("*")):
            rel = p.relative_to(self.wiki).as_posix()
            if not p.is_file() or any(s.startswith(".") for s in rel.split("/")):
                continue
            for t in tails(rel):
                self.where[t].add(rel)
                if t.endswith(".md"):
                    self.where[t[:-3]].add(rel)
            if p.suffix == ".md" and p.name not in NOT_PAGES:
                text = p.read_text(encoding="utf-8-sig", errors="replace").replace("\r\n", "\n")
                self.text[rel] = text
                self.fields[rel], self.start[rel] = frontmatter(text)
                for a in aliases(self.fields[rel] or {}):
                    self.where[norm(a)].add(rel)
            elif p.suffix in (".canvas", ".base"):
                self.other.append(p)
        for extra in ("_attachments", "_templates", ".raw"):  # linked from pages, never checked themselves
            for p in (root / extra).rglob("*"):
                if p.is_file():
                    for t in tails(p.relative_to(root).as_posix()):
                        self.where[t].add("../" + p.relative_to(root).as_posix())
                        if t.endswith(".md"):
                            self.where[t[:-3]].add("../" + p.relative_to(root).as_posix())

    def resolve(self, target: str) -> set[str]:
        t = re.sub(r"^(?:\.{0,2}/)+", "", norm(target)).removeprefix("wiki/")
        return self.where.get(t, set())

    def links(self, rel: str):
        for n, line in enumerate(blank_code(self.text[rel]).split("\n"), 1):
            for m in WIKILINK.finditer(line):
                t = link_target(m.group(1))
                if t:
                    yield n, t


def history(rel: str) -> bool:
    return any(rel == h or (h.endswith("/") and rel.startswith(h)) for h in HISTORY)


def dead_links(v: Vault):
    for rel in v.text:
        if history(rel):
            continue
        seen = set()
        for n, t in v.links(rel):
            if t.lower() not in seen and not v.resolve(t):
                seen.add(t.lower())
                yield rel, n, f"[[{t}]]"


def orphans(v: Vault):
    linked: set[str] = set()
    for rel in v.text:
        if history(rel):
            continue
        targets = [t for _, t in v.links(rel)] + [unquote(m) for m in MDLINK.findall(blank_code(v.text[rel]))]
        for t in targets:
            linked |= v.resolve(t) - {rel}
    for p in v.other:
        raw = p.read_text(encoding="utf-8", errors="replace")
        found = [link_target(m) for m in WIKILINK.findall(raw)] + re.findall(r'"file"\s*:\s*"([^"]+)"', raw)
        for t in found:
            linked |= v.resolve(t)
    for rel, fields in v.fields.items():
        name = rel.rsplit("/", 1)[-1]
        if rel in linked or name in ENTRY_PAGES or history(rel) or value((fields or {}).get("type", "")) == "meta":
            continue
        yield rel, 1, "no page links here"


def frontmatter_gaps(v: Vault):
    for rel, fields in v.fields.items():
        if fields is None:
            yield rel, 1, "no frontmatter"
            continue
        meta = value(fields.get("type", "")) in ("meta", "fold")
        missing = [k for k in REQUIRED if not value(fields.get(k, "")) and not (meta and k not in ("type", "updated"))]
        if missing:
            yield rel, 1, "missing " + ", ".join(missing)


def empty_sections(v: Vault):
    for rel, text in v.text.items():
        if history(rel):
            continue
        offset = text[: v.start[rel]].count("\n")
        plain = blank_code(text[v.start[rel]:]).split("\n")
        source = text[v.start[rel]:].split("\n")  # a section holding only code or a comment is not empty
        heads = [(i, len(m.group(1)), m.group(2)) for i, line in enumerate(plain) if (m := HEADING.match(line))]
        for k, (i, level, title) in enumerate(heads):
            end = heads[k + 1][0] if k + 1 < len(heads) else len(source)
            if any(s.strip() for s in source[i + 1:end]):
                continue
            if k + 1 < len(heads) and heads[k + 1][1] > level:  # its content is in the subsections
                continue
            yield rel, offset + i + 1, f"{'#' * level} {title}"


def duplicates(v: Vault):
    names, addresses = defaultdict(list), defaultdict(list)
    for rel, fields in v.fields.items():
        folder, _, name = rel.rpartition("/")
        parent = link_target(value((fields or {}).get("parent", "")).strip("[]")).rsplit("/", 1)[-1]
        part = parent and norm(parent) == norm(folder.rsplit("/", 1)[-1])  # parts of a split page share names
        if not part and name not in ENTRY_PAGES:
            names[norm(name)].append(rel)
        if a := value((fields or {}).get("address", "")):
            addresses[a].append(rel)
    for rels in names.values():
        if len(rels) > 1:
            yield rels[0], 1, "same file name as " + ", ".join(rels[1:])
    for a, rels in addresses.items():
        if len(rels) > 1:
            yield rels[0], 1, f"address {a} also in " + ", ".join(rels[1:])


RUN = {"dead-links": dead_links, "orphans": orphans, "frontmatter": frontmatter_gaps,
       "empty-sections": empty_sections, "duplicates": duplicates}


def check(root: Path, only=CHECKS, under: str = "") -> dict:
    v = Vault(root)
    found = {c: [{"page": p, "line": n, "what": w} for p, n, w in RUN[c](v)
                 if not under or p == under or p.startswith(under + "/")] for c in only}
    return {"pages": len(v.text), "findings": found}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Mechanical health checks for the wiki (read-only).")
    ap.add_argument("--vault", type=Path, default=Path(__file__).resolve().parent.parent)
    ap.add_argument("--only", default=",".join(CHECKS), help="comma separated: " + ", ".join(CHECKS))
    ap.add_argument("--under", default="", help="folder or page inside wiki/")
    ap.add_argument("--limit", type=int, default=50, help="findings shown per check, 0 for all (default 50)")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    only = [c.strip() for c in a.only.split(",") if c.strip()]
    if not only or any(c not in CHECKS for c in only):
        ap.error("--only takes: " + ", ".join(CHECKS))
    if not (a.vault / "wiki").is_dir():
        ap.error(f"no wiki/ folder in {a.vault}")
    under = re.sub(r"^(?:\.?/)+", "", a.under + "/").removeprefix("wiki/").strip("/")
    if under and not (a.vault / "wiki" / under).exists():
        ap.error(f"no {under} in wiki/")
    result = check(a.vault, only, under)
    total = sum(map(len, result["findings"].values()))
    if a.json:
        print(json.dumps(result, ensure_ascii=False, indent=1))
    else:
        print(f"{result['pages']} pages, {total} findings")
        for c, items in result["findings"].items():
            print(f"\n{c}: {len(items)}")
            shown = items if a.limit <= 0 else items[: a.limit]
            for i in shown:
                print(f"  {i['page']}:{i['line']}  {i['what']}")
            if len(shown) < len(items):
                print(f"  ... {len(items) - len(shown)} more (--limit 0 shows all)")
    return 1 if total else 0


if __name__ == "__main__":
    sys.exit(main())
