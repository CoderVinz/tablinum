"""Tests for wikitools. Run: python3 -I mcp/tablinum-wiki/test_wikitools.py -v"""

import os
import shutil
import subprocess
import sys
import tempfile
import threading
import unicodedata
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import wikitools as w  # noqa: E402

REPO = Path(__file__).resolve().parents[2]
PAGE = """---
type: decision
title: "Use X"
project: demo
status: proposed
tags:
  - decision
---

# Use X

Body with [[Existing Page]].
"""


def make_vault() -> Path:
    v = Path(tempfile.mkdtemp(prefix="tablinum-wiki-test-"))
    (v / "scripts").mkdir()
    for n in ("wiki-lock.sh", "allocate-address.sh"):
        shutil.copy(REPO / "scripts" / n, v / "scripts" / n)
    (v / ".vault-meta").mkdir()
    (v / ".vault-meta" / "address-counter.txt").write_text("7\n")
    (v / "wiki" / "projects" / "demo" / "decisions").mkdir(parents=True)
    (v / "wiki" / "Existing Page.md").write_text("---\ntype: concept\ntitle: Existing Page\ncreated: 2026-01-01\nupdated: 2026-01-01\n---\n")
    (v / "wiki" / "log.md").write_text(
        "---\ntype: meta\ntitle: Operation Log\ncreated: 2026-01-01\nupdated: 2026-01-01\n---\n\n# Operation Log\n\n"
        "Append-only. New entries go at the TOP.\n\n## [2026-01-02] setup | Old entry\n- old\n\n")
    return v


class WikiToolsTest(unittest.TestCase):
    def setUp(self):
        self.v = make_vault()
        self.addCleanup(shutil.rmtree, self.v, True)

    def write(self, **kw):
        kw.setdefault("today", "2026-12-01")
        return w.write_page(self.v, kw.pop("path", "projects/demo/decisions/use-x.md"), kw.pop("content", PAGE), **kw)

    def test_create_fills_dates_and_address(self):
        r = self.write()
        text = (self.v / "wiki/projects/demo/decisions/use-x.md").read_text()
        self.assertIn("created: 2026-12-01", text)
        self.assertIn("updated: 2026-12-01", text)
        self.assertRegex(r["address"], r"^c-\d{6}$")
        self.assertIn(f"address: {r['address']}", text)
        self.assertEqual(r["warnings"], [])
        self.assertEqual(os.listdir(self.v / ".vault-meta/locks") if (self.v / ".vault-meta/locks").exists() else [], [])

    def test_create_refuses_existing_and_replace_needs_page(self):
        self.write()
        with self.assertRaises(w.WikiError):
            self.write()
        with self.assertRaises(w.WikiError):
            self.write(path="projects/demo/decisions/nope.md", mode="replace")

    def test_replace_keeps_created_and_address_and_checks_hash(self):
        r1 = self.write(today="2026-12-01")
        with self.assertRaises(w.WikiError):
            self.write(mode="replace", base_hash="deadbeefdeadbeef")
        r2 = self.write(mode="replace", base_hash=r1["hash"], today="2026-12-05")
        text = (self.v / "wiki/projects/demo/decisions/use-x.md").read_text()
        self.assertIn("created: 2026-12-01", text)
        self.assertIn("updated: 2026-12-05", text)
        self.assertEqual(r2["address"], r1["address"])
        self.assertFalse(r2["created"])

    def test_frontmatter_contract(self):
        for bad in (PAGE.replace("project: demo\n", ""), PAGE.replace("status: proposed\n", ""), "no frontmatter\n",
                    PAGE.replace("type: decision\n", "")):
            with self.assertRaises(w.WikiError):
                self.write(content=bad)
        r = self.write(content=PAGE.replace("status: proposed", "status: weird"))
        self.assertTrue(any("lifecycle" in x for x in r["warnings"]))

    def test_secrets_refused(self):
        for secret in ("password: Abcdef123456", "key sk-abcdefghijklmnopqrstuvwx", "ghp_abcdefghijklmnopqrstuvwxyz0123",
                       "-----BEGIN OPENSSH PRIVATE KEY-----", "ssh://user:hunter2x@host/", "token=abc12345XYZ99"):
            with self.assertRaises(w.WikiError, msg=secret):
                self.write(content=PAGE + "\n" + secret + "\n")
        # prose and item names are fine
        self.write(content=PAGE + "\nPassword: see the password manager entry. Token: obtained from the portal.\n")

    def test_local_privacy_rules(self):
        (self.v / ".vault-meta/privacy-patterns.txt").write_text("# local\n\\bIT\\d{2}[A-Z]\\d{22}\\b\n")
        with self.assertRaises(w.WikiError):
            self.write(content=PAGE + "IBAN IT60X0542811101000000123456\n")

    def test_path_safety(self):
        for p in ("../x.md", "/etc/passwd.md", "projects/../../x.md", "notes.txt", ".hidden.md", ""):
            with self.assertRaises(w.WikiError, msg=p):
                self.write(path=p)
        with self.assertRaises(w.WikiError):
            self.write(path="log.md")
        outside = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, outside, True)
        (self.v / "wiki" / "link").symlink_to(outside)
        with self.assertRaises(w.WikiError):
            self.write(path="link/x.md")
        # sibling folder whose name starts like wiki/ (wiki_old) must not pass the prefix check
        sibling = self.v / "wiki_old"
        sibling.mkdir()
        (self.v / "wiki" / "sib").symlink_to(sibling)
        with self.assertRaises(w.WikiError):
            self.write(path="sib/x.md")

    def test_dry_run_writes_nothing(self):
        r = self.write(dry_run=True)
        self.assertFalse(r["written"])
        self.assertFalse((self.v / "wiki/projects/demo/decisions/use-x.md").exists())
        self.assertEqual((self.v / ".vault-meta/address-counter.txt").read_text().strip(), "7")

    def test_broken_links_check_the_whole_path(self):
        for page in ("Long Page", "Other Page"):
            (self.v / "wiki" / page).mkdir()
        (self.v / "wiki/Long Page/part-01.md").write_text("x")
        (self.v / "wiki/Other Page/part-02.md").write_text("x")
        (self.v / "wiki/projects/demo/shot.png").write_bytes(b"x")
        ok = "[[Long Page/part-01|1]] [[wiki/Long Page/part-01]] [[demo/shot.png]] ![[shot.png]] [[Existing Page.md]]"
        self.assertEqual(w.broken_links(self.v, ok), [])
        self.assertEqual(w.broken_links(self.v, "[[Long Page/part-02]]"), ["Long Page/part-02"])

    def test_broken_links_ignore_code_and_table_escapes(self):
        text = "`[[Nope]]`\n\n```\n[[Nope Too]]\n```\n\n| [[Existing Page\\|alias]] |\n"
        self.assertEqual(w.broken_links(self.v, text), [])
        text = "- item\n  ```\n  [[Nope]]\n  ```\n\n> ```\n> [[Nope]]\n\n````\n```\n[[Nope]]\n````\n\n``[[Nope]]`` [[Late]]\n\n```\n[[Nope]]\n"
        self.assertEqual(w.broken_links(self.v, text), ["Late"])

    def test_broken_links_relative_paths_and_accents(self):
        (self.v / "wiki" / unicodedata.normalize("NFD", "Città.md")).write_text("x")
        text = "[[../Existing Page]] [[./Existing Page]] [[/Existing Page]] [[" + unicodedata.normalize("NFC", "Città") + "]]"
        self.assertEqual(w.broken_links(self.v, text), [])

    def test_broken_links_warn(self):
        r = self.write(content=PAGE + "See [[Missing Page]] and [[Existing Page|alias]].\n")
        self.assertTrue(any("Missing Page" in x for x in r["warnings"]))

    def test_lock_conflict(self):
        subprocess.run(["bash", str(self.v / "scripts/wiki-lock.sh"), "acquire", "wiki/projects/demo/decisions/use-x.md"],
                       cwd=self.v, check=True)
        old = (w.LOCK_RETRIES, w.LOCK_WAIT_SECONDS)
        w.LOCK_RETRIES, w.LOCK_WAIT_SECONDS = 2, 0.05
        self.addCleanup(lambda: setattr(w, "LOCK_RETRIES", old[0]) or setattr(w, "LOCK_WAIT_SECONDS", old[1]))
        with self.assertRaises(w.WikiError) as cm:
            self.write()
        self.assertIn("locked", str(cm.exception))

    def test_parallel_creates_get_distinct_addresses(self):
        out, errs = [], []

        def go(i):
            try:
                out.append(self.write(path=f"projects/demo/decisions/p{i}.md")["address"])
            except Exception as e:  # pragma: no cover
                errs.append(e)

        ts = [threading.Thread(target=go, args=(i,)) for i in range(6)]
        [t.start() for t in ts]
        [t.join() for t in ts]
        self.assertEqual(errs, [])
        self.assertEqual(len(set(out)), 6)

    def test_log_entry_goes_on_top_and_updates_frontmatter(self):
        r = w.add_log_entry(self.v, "Fix", "Something fixed", ["first", "- second"], today="2026-12-01")
        text = (self.v / "wiki/log.md").read_text()
        self.assertIn("updated: 2026-12-01", text)
        new = text.index("## [2026-12-01] fix | Something fixed")
        self.assertLess(new, text.index("## [2026-01-02] setup | Old entry"))
        self.assertIn("- first\n- second\n", text)
        self.assertGreater(new, text.index("Append-only"))
        self.assertEqual(r["bullets"], 2)
        for bad in (("BAD TYPE", "t"), ("fix", ""), ("fix", "pw password: Abcdef123456")):
            with self.assertRaises(w.WikiError, msg=bad):
                w.add_log_entry(self.v, *bad)

    def test_edit(self):
        self.write()
        p = "projects/demo/decisions/use-x.md"
        r = w.edit_page(self.v, p, "Body with", "Sample text", today="2026-12-09")
        text = (self.v / "wiki" / p).read_text()
        self.assertIn("Sample text [[Existing Page]]", text)
        self.assertIn("updated: 2026-12-09", text)
        self.assertEqual(r["replacements"], 1)
        for old, new in (("missing", "x"), ("e", "E"), ("Sample", "password: Abcdef123456"),
                         ("project: demo\n", ""), ("x", "x")):
            with self.assertRaises(w.WikiError, msg=old):
                w.edit_page(self.v, p, old, new)
        self.assertEqual(w.edit_page(self.v, p, "Use X", "Use Y", replace_all=True)["replacements"], 2)
        with self.assertRaises(w.WikiError):
            w.edit_page(self.v, "log.md", "Old", "New")

    def test_hash(self):
        r = self.write()
        self.assertEqual(w.read_hash(self.v, "projects/demo/decisions/use-x.md")["hash"], r["hash"])


if __name__ == "__main__":
    unittest.main()
