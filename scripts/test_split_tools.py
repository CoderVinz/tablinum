#!/usr/bin/env python3
"""Tests for scripts/split-long-page.py and scripts/split-skill-references.py (standard library only).
Run: python3 -I scripts/test_split_tools.py
"""
import os, re, shutil, subprocess, sys, tempfile, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
PAGE_TOOL = os.path.join(HERE, "split-long-page.py")
SKILL_TOOL = os.path.join(HERE, "split-skill-references.py")


def read(path):
    with open(path, encoding="utf-8") as fh:
        return fh.read()


def write(path, text):
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(text)


def run(tool, *args, cwd=None):
    return subprocess.run([sys.executable, "-I", tool, *args], capture_output=True, text=True, cwd=cwd)


def body_lines(text):
    m = re.match(r"---\n.*?\n---\n", text, re.S)
    return [l for l in (text[m.end():] if m else text).split("\n") if l.strip()]


class Fixture(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        os.makedirs(os.path.join(self.tmp, "scripts")); os.makedirs(os.path.join(self.tmp, "wiki"))
        os.makedirs(os.path.join(self.tmp, "skills", "demo"))
        for f in ("split-long-page.py", "split-skill-references.py"):
            shutil.copy(os.path.join(HERE, f), os.path.join(self.tmp, "scripts", f))
        self.page_tool = os.path.join(self.tmp, "scripts", "split-long-page.py")
        self.skill_tool = os.path.join(self.tmp, "scripts", "split-skill-references.py")


class SplitLongPage(Fixture):
    def make_page(self, name="Big Page.md"):
        rows = "\n".join(f"| row {i} | {'x' * 60} |" for i in range(300))
        sections = "\n\n".join(f"## Section {i}\n\n" + "\n".join(f"- line {i}.{j} " + "y" * 70 for j in range(30)) for i in range(8))
        text = ("---\ntype: note\ntitle: \"Big Page\"\nstatus: evergreen\ncreated: 2026-01-01\nupdated: 2026-01-01\ntags:\n  - t\n---\n\n"
                "# Big Page\n\nIntro line.\n\n" + sections + "\n\n## Table\n\n| a | b |\n|---|---|\n" + rows + "\n")
        path = os.path.join(self.tmp, "wiki", name)
        write(path, text)
        return path, text

    def test_split_is_lossless_and_indexed(self):
        path, original = self.make_page()
        r = run(self.page_tool, path, "--target", "6000")
        self.assertEqual(r.returncode, 0, r.stderr)
        index = read(path)
        folder = os.path.join(self.tmp, "wiki", "Big Page")
        parts = sorted(os.listdir(folder))
        self.assertGreaterEqual(len(parts), 3)
        self.assertTrue(all(p.startswith("part-") for p in parts))
        self.assertIn("## Parts", index)
        for p in parts:
            self.assertIn(f"[[Big Page/{p[:-3]}|", index)
        # every original body line appears once, in order (index intro first, then the parts)
        got = [l for l in body_lines(index.split("> [!info]")[0])]
        for p in parts:
            lines = body_lines(read(os.path.join(folder, p)))
            while lines and lines[0] == "<!--rep-->":  # repeated table header: marker + 2 lines
                lines = lines[3:]
            got += lines
        self.assertEqual(got, body_lines(original))
        for p in parts:
            self.assertLess(len(read(os.path.join(folder, p))), 6000 * 1.6)

    def test_part_frontmatter_links_back(self):
        path, _ = self.make_page()
        run(self.page_tool, path, "--target", "6000")
        first = read(os.path.join(self.tmp, "wiki", "Big Page", "part-01.md"))
        self.assertIn('parent: "[[Big Page]]"', first)
        self.assertNotIn("address:", first)  # DragonScale addresses are off in the fixture

    def test_italian_names(self):
        path, _ = self.make_page()
        r = run(self.page_tool, path, "--target", "6000", "--lang", "it")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue(os.path.exists(os.path.join(self.tmp, "wiki", "Big Page", "parte-01.md")))
        self.assertIn("## Parti", read(path))

    def test_dry_run_writes_nothing(self):
        path, original = self.make_page()
        r = run(self.page_tool, path, "--target", "6000", "--dry-run")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(read(path), original)
        self.assertFalse(os.path.exists(os.path.join(self.tmp, "wiki", "Big Page")))

    def test_small_page_is_refused(self):
        path = os.path.join(self.tmp, "wiki", "Small.md")
        write(path, "---\ntype: note\ntitle: \"Small\"\n---\n\n# Small\n\n## A\n\ntext\n")
        r = run(self.page_tool, path)
        self.assertNotEqual(r.returncode, 0)


class SplitSkillReferences(Fixture):
    SKILL = ("---\nname: demo\ndescription: Demo skill.\n---\n\n# Demo\n\nCore workflow.\n\n"
             "## Concurrency (v1.7+)\n\n" + "Take the lock before writing. " * 30 + "\n\n"
             "## Steps\n\n1. Do the thing.\n\n"
             "## How to think (10-principle mapping)\n\n" + "| 1 | OBSERVE | look |\n" * 40 + "\n")

    def test_sections_move_verbatim(self):
        path = os.path.join(self.tmp, "skills", "demo", "SKILL.md")
        write(path, self.SKILL)
        r = run(self.skill_tool, os.path.join(self.tmp, "skills", "demo"))
        self.assertEqual(r.returncode, 0, r.stderr)
        new = read(path)
        self.assertIn("## Steps", new)
        self.assertNotIn("Take the lock before writing.", new)
        self.assertIn("## Reference files (read on demand)", new)
        refs = os.listdir(os.path.join(self.tmp, "skills", "demo", "references"))
        self.assertEqual(sorted(refs), ["concurrency-v1-7.md", "how-to-think-10-principle-mapping.md"])
        moved = read(os.path.join(self.tmp, "skills", "demo", "references", "concurrency-v1-7.md"))
        self.assertIn("## Concurrency (v1.7+)", moved)
        self.assertEqual(moved.count("Take the lock before writing."), 30)

    def test_nested_fences_and_tight_headings(self):
        section = ("## Address Validation\n" + "filler text\n" * 40 + "```markdown\n## Not a section\n```bash\nx\n```\n"
                   "````md\n```\n## Nor this\n```\n````\nlast line of the section")
        path = os.path.join(self.tmp, "skills", "demo", "SKILL.md")
        write(path, "---\nname: demo\ndescription: d\n---\n\n# Demo\n\nIntro.\n## Steps\n\nDo it.\n" + section + "\n## Tail\n\nEnd.\n")
        r = run(self.skill_tool, os.path.join(self.tmp, "skills", "demo"))
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(os.listdir(os.path.join(self.tmp, "skills", "demo", "references")), ["address-validation.md"])
        self.assertEqual(read(os.path.join(self.tmp, "skills", "demo", "references", "address-validation.md")), section + "\n")
        self.assertIn("Intro.\n## Steps\n\nDo it.\n## Tail\n\nEnd.\n", read(path))

    def test_second_run_is_a_no_op(self):
        path = os.path.join(self.tmp, "skills", "demo", "SKILL.md")
        write(path, self.SKILL)
        run(self.skill_tool, os.path.join(self.tmp, "skills", "demo"))
        before = read(path)
        r = run(self.skill_tool, os.path.join(self.tmp, "skills", "demo"))
        self.assertNotEqual(r.returncode, 0)
        self.assertEqual(read(path), before)

    def test_dry_run_writes_nothing(self):
        path = os.path.join(self.tmp, "skills", "demo", "SKILL.md")
        write(path, self.SKILL)
        run(self.skill_tool, os.path.join(self.tmp, "skills", "demo"), "--dry-run")
        self.assertEqual(read(path), self.SKILL)
        self.assertFalse(os.path.exists(os.path.join(self.tmp, "skills", "demo", "references")))


class Hardening(Fixture):
    """Cases found in review: overwrite, CRLF, YAML, fences, links, existing references."""

    make_page = SplitLongPage.make_page

    def test_existing_parts_are_not_overwritten(self):
        path, original = self.make_page()
        os.makedirs(os.path.join(self.tmp, "wiki", "Big Page"))
        write(os.path.join(self.tmp, "wiki", "Big Page", "part-01.md"), "keep me")
        r = run(self.page_tool, path, "--target", "6000")
        self.assertNotEqual(r.returncode, 0)
        self.assertEqual(read(os.path.join(self.tmp, "wiki", "Big Page", "part-01.md")), "keep me")
        self.assertEqual(read(path), original)

    def test_crlf_is_refused(self):
        path, original = self.make_page()
        with open(path, "wb") as fh:
            fh.write(original.replace("\n", "\r\n").encode("utf-8"))
        self.assertNotEqual(run(self.page_tool, path, "--target", "6000").returncode, 0)

    def test_title_with_quotes_gives_valid_yaml_and_inline_tags_survive(self):
        text = ('---\ntype: note\ntitle: "Quoted"\nstatus: developing\ntags: [a, b]\ncreated: 2026-01-01\nupdated: 2026-01-01\n---\n\n# Q\n\n'
                + "\n\n".join('## Say "hi" ' + str(i) + "\n\n" + ("z" * 200 + "\n") * 40 for i in range(4)) + "\n")
        path = os.path.join(self.tmp, "wiki", "Quoted.md"); write(path, text)
        self.assertEqual(run(self.page_tool, path, "--target", "5000").returncode, 0)
        part = read(os.path.join(self.tmp, "wiki", "Quoted", "part-01.md"))
        fm = re.match(r"---\n(.*?)\n---\n", part, re.S).group(1)
        self.assertIn("tags: [a, b]", fm)
        self.assertIn("status: developing", fm)
        title = re.search(r"(?m)^title: (.*)$", fm).group(1)
        import json
        self.assertIsInstance(json.loads(title), str)  # a JSON string is a valid YAML double-quoted scalar

    def test_headings_inside_fences_do_not_split(self):
        fence = "```\n## not a heading\n" + ("code line\n" * 5) + "```\n"
        text = ("---\ntype: note\ntitle: \"F\"\n---\n\n# F\n\n## A\n\n" + fence + ("a\n" * 800) + "\n## B\n\n" + ("b\n" * 800) + "\n")
        path = os.path.join(self.tmp, "wiki", "F.md"); write(path, text)
        self.assertEqual(run(self.page_tool, path, "--target", "1500").returncode, 0)
        joined = "".join(read(os.path.join(self.tmp, "wiki", "F", f)) for f in sorted(os.listdir(os.path.join(self.tmp, "wiki", "F"))))
        self.assertEqual(joined.count("## not a heading"), 1)

    def test_bad_language_is_refused(self):
        path, _ = self.make_page()
        self.assertNotEqual(run(self.page_tool, path, "--lang", "xx").returncode, 0)

    def test_links_are_rewritten_for_the_new_depth(self):
        skill = ("---\nname: demo\ndescription: Demo.\n---\n\n# Demo\n\nCore.\n\n## Cross-reference\n\n"
                 "See [the guide](../../docs/guide.md), [think](../think/SKILL.md), [more](references/other.md), [web](https://example.com) and `../../wiki/meta/x.md`.\n"
                 + "padding text. " * 40 + "\n")
        path = os.path.join(self.tmp, "skills", "demo", "SKILL.md"); write(path, skill)
        self.assertEqual(run(self.skill_tool, os.path.join(self.tmp, "skills", "demo")).returncode, 0)
        ref = read(os.path.join(self.tmp, "skills", "demo", "references", "cross-reference.md"))
        self.assertIn("](../../../docs/guide.md)", ref)
        self.assertIn("](../../think/SKILL.md)", ref)
        self.assertIn("](other.md)", ref)
        self.assertIn("](https://example.com)", ref)
        self.assertIn("`../../../wiki/meta/x.md`", ref)

    def test_existing_reference_file_is_not_overwritten(self):
        path = os.path.join(self.tmp, "skills", "demo", "SKILL.md"); write(path, SplitSkillReferences.SKILL)
        os.makedirs(os.path.join(self.tmp, "skills", "demo", "references"))
        write(os.path.join(self.tmp, "skills", "demo", "references", "concurrency-v1-7.md"), "mine")
        self.assertNotEqual(run(self.skill_tool, os.path.join(self.tmp, "skills", "demo")).returncode, 0)
        self.assertEqual(read(os.path.join(self.tmp, "skills", "demo", "references", "concurrency-v1-7.md")), "mine")
        self.assertEqual(read(path), SplitSkillReferences.SKILL)

    def test_skill_without_frontmatter_is_refused_cleanly(self):
        path = os.path.join(self.tmp, "skills", "demo", "SKILL.md"); write(path, "# no frontmatter\n")
        r = run(self.skill_tool, os.path.join(self.tmp, "skills", "demo"))
        self.assertNotEqual(r.returncode, 0)
        self.assertNotIn("Traceback", r.stderr)


if __name__ == "__main__":
    unittest.main(verbosity=1)
