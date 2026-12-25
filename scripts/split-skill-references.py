#!/usr/bin/env python3
"""split-skill-references.py — move rarely needed sections of a SKILL.md into references/.

The frontmatter and the core workflow stay in SKILL.md. Boilerplate or optional sections
(concurrency notes, mode awareness, transport, DragonScale details, the 10-principle
mapping, roadmap...) go to `references/<slug>.md`, and SKILL.md gets a short
"Reference files (read on demand)" list saying when to read each. A skill body is loaded
on every use; supporting files only when read.

Text is moved unchanged except that relative links are rewritten for the new depth
(`](../x)` becomes `](../../x)`, a link into references/ loses its prefix). After writing,
the script reads the files back and checks that every original section is in SKILL.md
(unchanged) or in a reference file (with the links rewritten). If a check fails, the
original is restored.

Refuses: no frontmatter, a skill already split, an existing file in references/ with the
same name, nothing worth moving (sections under 350 characters stay in place).

Usage: python3 scripts/split-skill-references.py skills/<name> [--dry-run]
"""
import os, re, sys

RULES = [  # (heading regex, when to read)
    (r"^How to think", "only when asked to apply the 10-principle thinking loop"),
    (r"^Concurrency", "before writing or editing wiki pages (locks, parallel writers)"),
    (r"^Mode awareness", "when the vault has `.vault-meta/mode.json`"),
    (r"^Transport", "when choosing how to read or write the vault"),
    (r"^Address (Assignment|Validation)", "only for the DragonScale address feature (opt-in)"),
    (r"^Semantic Tiling", "only for the DragonScale semantic tiling feature (opt-in)"),
    (r"^Future tiers", "only when planning future retrieval tiers"),
    (r"^(Cross-reference|See Also)$", "for links to related skills"),
    (r"^Why v", "background only"),
    (r"^Example dry-run", "for a worked example"),
]
FENCE = re.compile(r"^\s*(```+|~~~+)(.*)")
LINK = re.compile(r"(\]\()(?!https?:|mailto:|#|/|<)([^)\s]+)")
TICKS = re.compile(r"(`)(\.\./[^`\s]+)(`)")


def fail(msg):
    sys.exit("split-skill-references: " + msg)


def sections(body):
    """Split at `## ` headings that are not inside a code fence. A fence closes only on a bare
    run of the same character, at least as long (CommonMark), so nested examples stay whole.
    "\\n".join(sections(body)) == body."""
    parts, fence = [[]], None
    for line in body.split("\n"):
        f = FENCE.match(line)
        if f:
            run, rest = f.group(1), f.group(2)
            if fence is None:
                fence = run
            elif run[0] == fence[0] and len(run) >= len(fence) and not rest.strip():
                fence = None
        if fence is None and line.startswith("## ") and parts[-1]:
            parts.append([])
        parts[-1].append(line)
    return ["\n".join(p) for p in parts]


def rewrite_links(text):
    text = LINK.sub(lambda m: m.group(1) + (m.group(2)[len("references/"):] if m.group(2).startswith("references/") else "../" + m.group(2)), text)
    return TICKS.sub(lambda m: m.group(1) + "../" + m.group(2) + m.group(3), text)


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    dry = "--dry-run" in sys.argv
    if len(args) != 1:
        sys.exit(__doc__)
    skill = os.path.abspath(args[0])
    path = os.path.join(skill, "SKILL.md")
    text = open(path, encoding="utf-8").read()
    m = re.match(r"---\n.*?\n---\n", text, re.S)
    if not m:
        fail("no frontmatter")
    fm, body = text[: m.end()], text[m.end():]
    if "## Reference files (read on demand)" in body:
        fail(f"{os.path.basename(skill)} is already split")

    parts = sections(body)
    if "\n".join(parts) != body:
        fail("internal error: sections do not add up to the original")
    keep, moved, used = [parts[0]], [], set()
    for p in parts[1:]:
        head = p.split("\n", 1)[0][3:].strip()
        rule = next((w for rx, w in RULES if re.search(rx, head)), None)
        if rule and len(p) > 350:
            slug = re.sub(r"[^a-z0-9]+", "-", head.lower()).strip("-")[:50]
            while slug in used:
                slug += "-2"
            used.add(slug)
            moved.append((slug, head, rule, p))
        else:
            keep.append(p)
    if not moved:
        fail(f"{os.path.basename(skill)}: nothing to move")
    refdir = os.path.join(skill, "references")
    clash = [s for s, _, _, _ in moved if os.path.exists(os.path.join(refdir, s + ".md"))]
    if clash:
        fail(f"references/{clash[0]}.md already exists: refusing to overwrite")

    saved = sum(len(p) for _, _, _, p in moved)
    print(f"{os.path.basename(skill)}: {len(text)} -> ~{len(text) - saved + 200 + 120 * len(moved)} chars, {len(moved)} sections to references/")
    if dry:
        return

    new_body = "\n".join(keep).rstrip("\n") + "\n\n## Reference files (read on demand)\n\n" + "\n".join(
        f"- `references/{s}.md` — {h}: read {w}." for s, h, w, _ in moved) + "\n"
    os.makedirs(refdir, exist_ok=True)
    written = []
    try:
        for s, h, w, p in moved:
            target = os.path.join(refdir, s + ".md")
            with open(target, "w", encoding="utf-8") as fh:
                fh.write(rewrite_links(p).rstrip("\n") + "\n")
            written.append(target)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(fm + new_body)
        # read back: every original section is kept verbatim or moved (links rewritten)
        now = [x.rstrip("\n") for x in sections(open(path, encoding="utf-8").read()[len(fm):])]
        for p in parts:
            if not p.strip():
                continue
            head = p.split("\n", 1)[0]
            hit = next((x for x in moved if x[3] == p), None)
            if hit:
                if open(os.path.join(refdir, hit[0] + ".md"), encoding="utf-8").read().rstrip("\n") != rewrite_links(p).rstrip("\n"):
                    raise RuntimeError(f"reference differs: {hit[0]}")
            elif p.rstrip("\n") not in now:
                raise RuntimeError(f"section lost: {head[:60]}")
    except Exception as e:
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(text)
        for t in written:
            os.remove(t)
        try:
            os.rmdir(refdir)
        except OSError:
            pass
        fail(f"{e}; original restored")


main()
