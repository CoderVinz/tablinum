#!/usr/bin/env python3
"""split-long-page.py — split a long wiki page into parts.

The page keeps its path and becomes a short index: its frontmatter, the text before the
first `## ` heading, and a list of the parts with the headings each one holds. The body
moves, unchanged and in order, into `<page-dir>/<Page>/part-NN.md` (`parte-NN.md` with
`--lang it`). Parts are cut at `## ` headings; a long section without headings is cut at
blank lines (inside a table, at a row, repeating the header after a `<!--rep-->` marker).

After writing, the script reads everything back and checks that every non-blank line of
the original body appears, in order, in the index text plus the parts (the repeated table
headers excluded). If the check fails, the original page is restored and the new files
are removed. Blank lines at the boundaries between parts are not preserved.

Refuses: pages without frontmatter, CRLF files, a destination folder that already holds
parts, and pages too short to split.

Usage: python3 scripts/split-long-page.py "wiki/path/Page.md" [--target 16000] [--lang en|it] [--dry-run]
"""
import argparse, datetime, json, os, re, subprocess, sys

REP = "<!--rep-->"
FENCE = re.compile(r"^\s*(```+|~~~+)")
LANG = {
    "en": dict(part="part", Part="Part", cont="continuation", parts="Parts",
               note="> [!info] Page split on {today} into {n} parts (same order; blank lines between parts are not kept). Open only the part you need; to find a spot, use search.\n\n"),
    "it": dict(part="parte", Part="Parte", cont="continuazione", parts="Parti",
               note="> [!info] Pagina divisa il {today} in {n} parti (stesso ordine; le righe vuote tra le parti non sono conservate). Apri solo la parte che serve; per trovare un punto usa la ricerca.\n\n"),
}


def fail(msg):
    sys.exit("split-long-page: " + msg)


def nonblank(text):
    return [l for l in text.split("\n") if l.strip()]


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("page")
    ap.add_argument("--target", type=int, default=16000, help="target size of a part in characters")
    ap.add_argument("--lang", choices=sorted(LANG), default="en")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    L = LANG[a.lang]
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    path = a.page if os.path.isabs(a.page) else os.path.join(root, a.page)
    raw = open(path, "rb").read()
    if b"\r" in raw:
        fail("CRLF line endings: convert the page to LF first")
    text = raw.decode("utf-8")
    m = re.match(r"---\n(.*?)\n---\n", text, re.S)
    if not m:
        fail("no frontmatter")
    fm, body = m.group(1), text[m.end():]
    base = os.path.basename(path)[:-3]
    title = (re.search(r'(?m)^title:\s*"?(.*?)"?\s*$', fm) or [None, base])[1]

    # 1. blocks: text before the first "## " heading, then one block per heading (outside code fences)
    blocks, fence = [[]], None
    for line in body.split("\n"):
        f = FENCE.match(line)
        if f:
            fence = None if fence == f.group(1)[0] else (fence or f.group(1)[0])
        if fence is None and line.startswith("## ") and blocks[-1]:
            blocks.append([])
        blocks[-1].append(line)
    blocks = ["\n".join(b) for b in blocks]
    intro = "" if blocks[0].lstrip().startswith("## ") else blocks[0]
    rest = blocks[1:] if intro else blocks
    if len(intro) > 3000:  # a long intro: keep the text before its first list/table/code block in the index
        il = intro.split("\n"); k = len(il)
        for i, l in enumerate(il):
            if i > 0 and re.match(r"(\||- |\d+\. |```|~~~)", l):
                k = i; break
        head, tail = "\n".join(il[:k]), "\n".join(il[k:])
        if tail.strip():
            intro, rest = head, [tail] + rest

    def cut_block(b):
        if len(b) <= a.target * 1.3:
            return [b]
        bl, hdr = b.split("\n"), None
        for i in range(len(bl) - 1):
            if bl[i].startswith("|") and re.match(r"^\|[ :|-]+\|\s*$", bl[i + 1]):
                hdr = (bl[i], bl[i + 1], i); break
        out, cur, fence, size = [], [], None, 0
        for i, l in enumerate(bl):
            f = FENCE.match(l)
            if f:
                fence = None if fence == f.group(1)[0] else (fence or f.group(1)[0])
            cur.append(l); size += len(l) + 1
            nxt = bl[i + 1] if i + 1 < len(bl) else ""
            in_tab = hdr is not None and i > hdr[2] + 1 and l.startswith("|") and nxt.startswith("|")
            brk = l.strip() == "" or in_tab or (size >= a.target * 1.25 and re.match(r"(- |\d+\. |### )", nxt))
            if fence is None and brk and size >= a.target:
                out.append("\n".join(cur)); cur, size = [], 0
                if in_tab:
                    cur, size = [REP, hdr[0], hdr[1]], len(hdr[0]) + len(hdr[1]) + len(REP) + 3
        if cur:
            out.append("\n".join(cur))
        return out

    pieces = [p for b in rest for p in cut_block(b)]
    parts, cur = [], []
    for p in pieces:  # 2. group pieces into parts up to the target size
        if cur and sum(len(x) + 1 for x in cur) + len(p) > a.target:
            parts.append(cur); cur = []
        cur.append(p)
    if cur:
        parts.append(cur)
    if len(parts) < 2:
        fail("nothing to split (page too short)")

    def heads(p):
        return [l[3:].strip() for b in p for l in b.split("\n") if l.startswith("## ")]

    name = lambda i: f"{L['part']}-{i:02d}"
    folder = os.path.join(os.path.dirname(path), base)
    if a.dry_run:
        for i, p in enumerate(parts, 1):
            print(f"{name(i)}: {sum(len(x) + 1 for x in p):6d} chars  {heads(p)[:3]}")
        return
    existing = [name(i) + ".md" for i in range(1, len(parts) + 1) if os.path.exists(os.path.join(folder, name(i) + ".md"))]
    if existing:
        fail(f"{os.path.relpath(folder, root)} already holds {existing[0]}: refusing to overwrite")

    # 3. write
    today = datetime.date.today().isoformat()
    tags = re.search(r"(?m)^tags:.*(?:\n[ ]+- .*)*", fm)
    ptype = (re.search(r"(?m)^type:\s*(.*)$", fm) or [None, "note"])[1].strip()
    proj = re.search(r"(?m)^(project|projects):.*$", fm)
    status = re.search(r"(?m)^status:.*$", fm)
    counter = os.path.join(root, ".vault-meta", "address-counter.txt")  # DragonScale addresses, only if enabled
    os.makedirs(folder, exist_ok=True)
    created, links = [], []
    try:
        for i, p in enumerate(parts, 1):
            hs = heads(p)
            label = f"{title} — {L['part']} {i}: " + (", ".join(h[:48] for h in hs[:3]) if hs else L["cont"])
            sfm = ["---", f"type: {ptype}", f"title: {json.dumps(label, ensure_ascii=False)}"]
            if proj: sfm.append(proj.group(0))
            sfm += [f'parent: "[[{base}]]"', status.group(0) if status else "status: evergreen", f"created: {today}", f"updated: {today}"]
            if os.path.exists(counter):
                sfm.append("address: " + subprocess.run(["bash", os.path.join(root, "scripts/allocate-address.sh")], capture_output=True, text=True, check=True).stdout.strip())
            if tags: sfm.append(tags.group(0))
            target = os.path.join(folder, name(i) + ".md")
            with open(target, "w", encoding="utf-8") as fh:
                fh.write("\n".join(sfm) + "\n---\n\n" + "\n".join(p))
            created.append(target)
            links.append(f"- [[{base}/{name(i)}|{L['Part']} {i}]] — " + ("; ".join(h[:70] for h in hs) if hs else L["cont"]))
        index = ("---\n" + re.sub(r"(?m)^updated:.*$", f"updated: {today}", fm) + "\n---\n"
                 + (intro.rstrip("\n") + "\n\n" if intro else f"\n# {title}\n\n")
                 + L["note"].format(today=today, n=len(parts)) + f"## {L['parts']}\n\n" + "\n".join(links) + "\n")
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(index)
        # 4. read everything back and compare the non-blank lines, in order
        got = nonblank(intro)
        for t in created:
            lines = nonblank(re.sub(r"\A---\n.*?\n---\n", "", open(t, encoding="utf-8").read(), flags=re.S))
            while lines and lines[0] == REP:  # repeated table header: marker + 2 lines
                lines = lines[3:]
            got += lines
        if got != nonblank(body):
            raise RuntimeError("reassembly differs from the original")
    except Exception as e:  # restore the page and remove what was created
        with open(path, "wb") as fh:
            fh.write(raw)
        for t in created:
            os.remove(t)
        try:
            os.rmdir(folder)
        except OSError:
            pass
        fail(f"{e}; original page restored")
    print(f"{a.page}: {len(parts)} parts in {os.path.relpath(folder, root)}/")


main()
