"""Hermetic check for tiling-check.py chunked embedding (no network, no Ollama).

Run: python3 scripts/test_tiling_chunking.py
"""
import importlib.util
import sys
import types
import urllib.error
from pathlib import Path

if sys.platform == "win32":  # script targets WSL/Linux; fcntl is unused by the code under test
    sys.modules.setdefault("fcntl", types.ModuleType("fcntl"))

spec = importlib.util.spec_from_file_location("tc", Path(__file__).with_name("tiling-check.py"))
tc = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tc)

LIMIT = 1000  # pretend model context, in characters
calls: list[int] = []


def fake_embed(text, model, url):
    calls.append(len(text))
    if len(text) > LIMIT:
        raise urllib.error.HTTPError(url, 500, "input exceeds context length", None, None)
    return [1.0, float(len(text))]


def down_embed(text, model, url):
    calls.append(len(text))
    raise urllib.error.URLError("connection refused")


# split: pieces within limit, no whitespace-only pieces, content preserved
text = "a" * 5000 + "\n\n   \n\n" + "b" * 100
pieces = tc._split_text(text, 2000)
assert all(0 < len(p) <= 2000 and p.strip() for p in pieces), pieces
assert "".join(pieces).replace("\n", "").replace(" ", "") == "a" * 5000 + "b" * 100

tc.embed = fake_embed

# page the model accepts: exactly one call, untouched vector
calls.clear()
assert tc.embed_long("x" * 900, "m", "u") == [1.0, 900.0] and calls == [900]

# page the model rejects: chunked, chunks over the limit halved, result averaged
calls.clear()
vec = tc.embed_long("x" * 3000 + "\n\n" + "y" * 3000, "m", "u")
assert calls[0] == 6002 and len(vec) == 2 and vec[0] == 1.0, (calls, vec)
assert max(calls[1:]) <= 2000 and min(calls[1:]) <= LIMIT

# Ollama down: no halving retries, error propagates after one call
tc.embed = down_embed
calls.clear()
try:
    tc.embed_long("z" * 6000, "m", "u")
    raise AssertionError("expected URLError")
except urllib.error.URLError as exc:
    assert not isinstance(exc, urllib.error.HTTPError)
assert calls == [6000], calls

# parts written by split-long-page.py and agent instruction files are not compared
fm, _ = tc.parse_frontmatter('---\ntype: note\nparent: "[[Long Page]]"\n---\nbody')
wiki = tc.VAULT_ROOT / "wiki"
assert tc.included(wiki / "Long Page" / "part-01.md", fm) == (False, "part of a split page")
assert tc.included(wiki / "Long Page.md", {"type": "note"}) == (True, "included")
assert tc.included(wiki / "projects" / "AGENTS.md", {})[0] is False
for value in ("", ' ""', ' "[[Topic]]"'):  # an unrelated or empty parent does not hide a page
    fm, _ = tc.parse_frontmatter(f"---\ntype: note\nparent:{value}\nstatus: active\n---\nbody")
    assert tc.included(wiki / "Long Page" / "x.md", fm) == (True, "included"), (value, fm)

print("ok")
