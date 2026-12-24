"""Tests for wiki-check.py. Run: python3 -I scripts/test_wiki_check.py"""
import contextlib
import importlib.util
import io
import json
import shutil
import tempfile
import unicodedata
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("wiki_check", HERE / "wiki-check.py")
wc = importlib.util.module_from_spec(spec)
spec.loader.exec_module(wc)

FM = "---\ntype: note\ntitle: {t}\nstatus: active\ncreated: 2026-01-01\nupdated: 2026-01-01\ntags: [x]\n---\n\n"


class WikiCheckTest(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp(prefix="wiki-check-"))
        self.addCleanup(shutil.rmtree, self.root, True)
        self.page("index.md", "[[A]] [[B]]")
        self.page("A.md", "Text.")
        self.page("B.md", "Text.")

    def page(self, rel, body, fm=None):
        p = self.root / "wiki" / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text((FM.format(t=p.stem) if fm is None else fm) + body, encoding="utf-8")

    def found(self, check, **kw):
        return [(i["page"], i["line"], i["what"]) for i in wc.check(self.root, [check], **kw)["findings"][check]]

    def test_clean_vault(self):
        self.assertEqual({k: v for k, v in wc.check(self.root)["findings"].items() if v}, {})

    def test_dead_link_with_line_number(self):
        self.page("A.md", "One.\n\nSee [[Missing|that]] and [[Missing]].\n")
        self.assertEqual(self.found("dead-links"), [("A.md", 12, "[[Missing]]")])

    def test_links_that_resolve(self):
        self.page("Long/part-01.md", "Text.")
        self.page("C.md", "Text.", FM.format(t="C").replace("tags:", "aliases:\n  - See Me\n  - 'Quoted'\ntags:"))
        self.page("D.md", "Text.", FM.format(t="D").replace("tags:", 'aliases: [Inline, "Two Words"]\ntags:'))
        (self.root / "_attachments").mkdir()
        (self.root / "_attachments/pic.png").write_bytes(b"x")
        self.page("A.md", "[[b]] [[B#Head]] [[B.md]] [[wiki/B]] [[#Here]] [[Long/part-01]] ![[pic.png]] [[see me]] "
                          "[[Quoted]] [[inline]] [[Two Words]]\n\n| [[B\\|alias]] |\n")
        self.assertEqual(self.found("dead-links"), [])

    def test_the_whole_path_must_match(self):
        self.page("Long/part-01.md", "Text.")
        self.page("Other/part-02.md", "Text.")
        self.page("A.md", "[[Long/part-02]]")
        self.assertEqual([f[2] for f in self.found("dead-links")], ["[[Long/part-02]]"])

    def test_code_comments_and_history_are_skipped(self):
        self.page("A.md", "`[[No]]`\n\n```bash\nif [[ -f x ]]; then echo [[No]]; fi\n```\n\n<!-- [[No]] -->\n\n[[Late]]")
        self.page("log.md", "[[Gone]]")
        self.page("meta/lint-reports/lint-report-2026-01-01.md", "[[Gone]]")
        self.assertEqual(self.found("dead-links"), [("A.md", 18, "[[Late]]")])

    def test_orphans(self):
        self.page("Lonely.md", "[[Lonely]]")
        self.page("From Canvas.md", "Text.")
        self.page("From Markdown.md", "Text.")
        self.page("Only In Log.md", "Text.")
        self.page("log.md", "[[Only In Log]]")
        self.page("A.md", "[x](From%20Markdown.md)")
        (self.root / "wiki/map.canvas").write_text(json.dumps({"nodes": [{"type": "file", "file": "wiki/From Canvas.md"}]}))
        self.assertEqual([f[0] for f in self.found("orphans")], ["Lonely.md", "Only In Log.md"])

    def test_frontmatter(self):
        self.page("A.md", "Text.", "")
        self.page("B.md", "Text.", "---\ntype: note\nstatus:\ncreated: 2026-01-01\nupdated: 2026-01-01\ntags:\n  - x\n---\n")
        self.page("Meta.md", "Text.", "---\ntype: meta\nupdated: 2026-01-01\n---\n")
        self.assertEqual(self.found("frontmatter"), [("A.md", 1, "no frontmatter"), ("B.md", 1, "missing status")])

    def test_empty_sections(self):
        self.page("A.md", "# A\n\n## Full\n\nText.\n\n## Empty\n\n## Parent\n\n### Child\n\n```\n# not a heading\n```\n\n## Last\n")
        self.assertEqual(self.found("empty-sections"), [("A.md", 16, "## Empty"), ("A.md", 26, "## Last")])

    def test_duplicates(self):
        self.page("x/Same.md", "Text.", FM.format(t="s").replace("tags:", "address: c-000001\ntags:"))
        self.page("y/same.md", "Text.", FM.format(t="s").replace("tags:", "address: c-000001\ntags:"))
        for d in ("P", "Q"):
            self.page(f"{d}/part-01.md", "Text.", FM.format(t="p").replace("tags:", f'parent: "[[{d}]]"\ntags:'))
        self.assertEqual([f[2] for f in self.found("duplicates")],
                         ["same file name as y/same.md", "address c-000001 also in y/same.md"])

    def test_nested_and_unclosed_code(self):
        self.page("A.md", "- item\n  ```\n  [[No]]\n  # c\n  ```\n\n> ```\n> [[No]]\n\n````\n```\n[[No]]\n````\n\n"
                          "``[[No]]`` [[Late]]\n\n```\n# c\n[[No]]\n")
        self.assertEqual([f[2] for f in self.found("dead-links")], ["[[Late]]"])
        self.assertEqual(self.found("empty-sections"), [])

    def test_accents_relative_paths_and_encoded_links(self):
        self.page(unicodedata.normalize("NFD", "Città.md"), "Text.")
        self.page("Più.md", "Text.")
        self.page("A.md", "[[" + unicodedata.normalize("NFC", "Città") + "]] [[../B]] [[./B]] [[/B]] [x](Pi%C3%B9.md)")
        self.assertEqual(self.found("dead-links") + self.found("orphans"), [])

    def test_yaml_values_that_are_empty(self):
        for i, raw in enumerate(('""', "null", "# todo", "~")):
            self.page("A.md", "Text.", FM.format(t="A").replace("status: active", f"status: {raw}"))
            self.assertEqual([f[2] for f in self.found("frontmatter")], ["missing status"], raw)
        self.page("A.md", "Text.", FM.format(t="A").replace("[x]", "[]"))
        self.assertEqual([f[2] for f in self.found("frontmatter")], ["missing tags"])
        self.page("A.md", "Text.", "\ufeff" + FM.format(t="A").replace("active", "active  # now"))
        self.assertEqual(self.found("frontmatter"), [])

    def test_alias_with_a_comma(self):
        self.page("B.md", "Text.", FM.format(t="B").replace("tags:", 'aliases: ["Rossi, M.", Plain Name]\ntags:'))
        self.page("A.md", "[[Rossi, M.]] [[Plain Name]]")
        self.assertEqual(self.found("dead-links"), [])

    def test_index_pages_may_share_a_name(self):
        for d in ("x", "y"):
            self.page(f"{d}/_index.md", "Text.")
        self.assertEqual(self.found("duplicates") + self.found("orphans"), [])

    def test_agent_files_and_hidden_folders_are_not_pages(self):
        self.page("life/AGENTS.md", "[[Nope]]", "")
        self.page(".obsidian/x.md", "[[Nope]]", "")
        self.assertEqual(wc.check(self.root)["pages"], 3)

    def test_cli(self):
        def run(*a):
            out = io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
                try:
                    return wc.main(["--vault", str(self.root), *a]), out.getvalue()
                except SystemExit as e:
                    return e.code, out.getvalue()
        self.assertEqual(run()[0], 0)
        self.page("projects/P.md", "[[Nope]] [[Nope2]]")
        self.assertEqual(run("--only", "nonsense")[0], 2)
        self.assertEqual(run("--only", "dead-links", "--under", "wiki/projects/")[0], 1)
        self.assertEqual(run("--only", "dead-links", "--under", "./projects")[0], 1)
        self.assertEqual(run("--only", "dead-links", "--under", "wiki")[0], 1)
        self.assertEqual(run("--only", "dead-links", "--under", "A.md")[0], 0)
        self.assertEqual(run("--under", "missing")[0], 2)
        self.assertIn("1 more", run("--only", "dead-links", "--limit", "1")[1])
        self.assertEqual(len(json.loads(run("--only", "dead-links", "--json")[1])["findings"]["dead-links"]), 2)


if __name__ == "__main__":
    unittest.main()
