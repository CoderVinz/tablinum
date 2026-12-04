"""Safe write helpers for a tablinum vault: locked page writes, frontmatter checks,
secret screening and log entries. Pure standard library, no MCP dependency, so the
logic can be tested and reused by other front ends.
"""

from __future__ import annotations

import contextlib
import datetime as _dt
import hashlib
import os
import re
import subprocess
import tempfile
import time
from pathlib import Path

LOCK_RETRIES = 6
LOCK_WAIT_SECONDS = 0.7
_UMASK = os.umask(0)  # read once at import (single-threaded); restored on the next line
os.umask(_UMASK)

# type -> allowed status values (from wiki/meta/engineering-conventions.md)
STATUS_BY_TYPE = {
    "bug": {"open", "investigating", "fixed", "wontfix"},
    "improvement": {"idea", "planned", "in-progress", "done", "rejected"},
    "decision": {"proposed", "accepted", "superseded"},
    "incident": {"open", "resolved", "postmortem-done"},
    "design": {"exploring", "spec", "shipped"},
    "runbook": {"evergreen"},
}
# notes that dashboards key on: these need `project` and `status`
NEEDS_PROJECT_STATUS = {"bug", "decision", "design", "improvement", "incident", "runbook", "snippet", "project"}
NEEDS_PROJECT = NEEDS_PROJECT_STATUS | {"meeting"}
BASE_REQUIRED = ("type", "title", "created", "updated")

SECRET_PATTERNS = {
    "private key block": re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    "GitHub token": re.compile(r"\b(?:ghp|gho|ghu|ghs|ghr|github_pat)_[A-Za-z0-9_]{20,}"),
    "API key (sk-...)": re.compile(r"\bsk-[A-Za-z0-9_-]{20,}"),
    "AWS access key": re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b"),
    "Slack token": re.compile(r"\bxox[abprs]-[A-Za-z0-9-]{10,}"),
    "bearer/JWT token": re.compile(r"\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}"),
    "password with a value": re.compile(
        r"(?i)\b(?:password|passwd|pwd|passphrase|secret|api[_ -]?key|token)\b\s*[:=]\s*(?![<\[{$*])(?=\S*\d)(?=\S*[A-Za-z])\S{8,}"
    ),
    "credentials in URL": re.compile(r"\b[a-z][a-z0-9+.-]*://[^\s/:@]+:[^\s/@]{3,}@"),
}
PRIVACY_FILE = ".vault-meta/privacy-patterns.txt"  # local, one regex per line, never shipped

WIKILINK = re.compile(r"\[\[([^\]|#]+)(?:#[^\]|]*)?(?:\|[^\]]*)?\]\]")
TYPE_RE = re.compile(r"^[a-z][a-z0-9-]{1,30}$")


class WikiError(Exception):
    """A request the tool refuses; the message is safe to show to the model."""


# ---------------------------------------------------------------- vault ----

def find_vault(start: str | os.PathLike | None = None) -> Path:
    env = os.environ.get("TABLINUM_VAULT")
    cur = Path(env or start or os.getcwd()).expanduser().resolve()
    for p in [cur, *cur.parents]:
        if (p / "wiki").is_dir() and (p / "scripts" / "wiki-lock.sh").is_file():
            return p
        if env:
            break
    raise WikiError("vault not found: set TABLINUM_VAULT to the directory that contains wiki/ and scripts/wiki-lock.sh")


def _resolve_page(vault: Path, rel: str) -> tuple[Path, str]:
    """rel is relative to wiki/ (an optional leading 'wiki/' is accepted)."""
    rel = rel.strip().replace("\\", "/")
    if rel.startswith("wiki/"):
        rel = rel[len("wiki/"):]
    if not rel or rel.startswith("/") or ".." in Path(rel).parts or rel.startswith("."):
        raise WikiError("path must be relative to wiki/ and stay inside it")
    if not rel.endswith(".md"):
        raise WikiError("only Markdown pages (.md) can be written")
    wiki = (vault / "wiki").resolve()
    first = rel.split("/", 1)[0]
    if first.lower().rstrip(". ") == "life":
        # exact spelling only: Life/ or life./ would escape the case-sensitive exclusions
        # (pre-push guard, tiling, contextual prefixing) or alias wiki/life on Windows
        if first != "life":
            raise WikiError("the personal layer lives in wiki/life/ (exact spelling)")
        if not (wiki / "life").is_dir():
            raise WikiError("wiki/life/ (personal layer) is off; only the user switches it on, with bash bin/setup-life.sh")
    target = (wiki / rel)
    # resolve the deepest existing parent to catch symlink escapes
    probe = target
    while not probe.exists() and probe != wiki:
        probe = probe.parent
    if not probe.resolve().is_relative_to(wiki):
        raise WikiError("path escapes wiki/")
    return target, "wiki/" + rel


# ---------------------------------------------------------------- locks ----

@contextlib.contextmanager
def page_lock(vault: Path, vault_rel: str):
    script = vault / "scripts" / "wiki-lock.sh"
    acquired = False
    for _ in range(LOCK_RETRIES):
        r = subprocess.run(["bash", str(script), "acquire", vault_rel], cwd=vault, capture_output=True, text=True)
        if r.returncode == 0:
            acquired = True
            break
        if r.returncode != 75:
            raise WikiError(f"wiki-lock failed (rc={r.returncode}): {r.stderr.strip()[:200]}")
        time.sleep(LOCK_WAIT_SECONDS)
    if not acquired:
        raise WikiError(f"page is locked by another writer: {vault_rel} (see: bash scripts/wiki-lock.sh list)")
    try:
        yield
    finally:
        subprocess.run(["bash", str(script), "release", vault_rel], cwd=vault, capture_output=True, text=True)


# ----------------------------------------------------------- frontmatter ----

KEY_RE = re.compile(r"^([A-Za-z_][\w-]*):(?:\s+(.*))?$")


def split_frontmatter(text: str) -> tuple[list[str], str] | tuple[None, str]:
    """Return (frontmatter lines without the --- fences, body) or (None, text)."""
    if not text.startswith("---\n"):
        return None, text
    end = text.find("\n---\n", 4)
    if end == -1:
        if text.rstrip().endswith("\n---"):  # frontmatter only, no body
            return text[4:text.rstrip().rfind("\n---")].split("\n"), ""
        return None, text
    return text[4:end].split("\n"), text[end + 5:]


def fm_keys(lines: list[str]) -> dict[str, str]:
    out: dict[str, str] = {}
    for ln in lines:
        m = KEY_RE.match(ln)
        if m:
            out[m.group(1)] = (m.group(2) or "").strip().strip('"').strip("'")
    return out


def set_key(lines: list[str], key: str, value: str) -> list[str]:
    for i, ln in enumerate(lines):
        m = KEY_RE.match(ln)
        if m and m.group(1) == key:
            lines[i] = f"{key}: {value}"
            return lines
    lines.append(f"{key}: {value}")
    return lines


def assemble(lines: list[str], body: str) -> str:
    return "---\n" + "\n".join(lines) + "\n---\n" + body


# --------------------------------------------------------------- checks ----

def secret_hits(text: str, vault: Path | None = None) -> set[tuple[str, str]]:
    """(rule name, matched text) pairs, so an edit can be judged on what it adds."""
    hits = {(name, m.group(0)) for name, pat in SECRET_PATTERNS.items() for m in pat.finditer(text)}
    if vault:
        pf = vault / PRIVACY_FILE
        if pf.is_file():
            for n, raw in enumerate(pf.read_text(encoding="utf-8").splitlines(), 1):
                raw = raw.strip()
                if not raw or raw.startswith("#"):
                    continue
                try:
                    hits |= {(f"local privacy rule {n}", m.group(0)) for m in re.finditer(raw, text)}
                except re.error:
                    hits.add((f"local privacy rule {n} is not a valid regex", ""))
    return hits


def secret_findings(text: str, vault: Path | None = None) -> list[str]:
    return sorted({name for name, _ in secret_hits(text, vault)})


def validate_frontmatter(fm: dict[str, str]) -> tuple[list[str], list[str]]:
    errors, warnings = [], []
    for k in BASE_REQUIRED:
        if not fm.get(k):
            errors.append(f"frontmatter missing `{k}`")
    t = fm.get("type", "")
    if t and not TYPE_RE.match(t):
        errors.append(f"frontmatter `type` looks wrong: {t!r}")
    if t in NEEDS_PROJECT and not fm.get("project"):
        errors.append(f"`project` is required for type {t} (dashboards key on it)")
    if t in NEEDS_PROJECT_STATUS and not fm.get("status"):
        errors.append(f"`status` is required for type {t} (dashboards key on it)")
    allowed = STATUS_BY_TYPE.get(t)
    if allowed and fm.get("status") and fm["status"] not in allowed:
        warnings.append(f"status {fm['status']!r} is not in the {t} lifecycle: {', '.join(sorted(allowed))}")
    for k in ("created", "updated"):
        v = fm.get(k, "")
        if v and not re.match(r"^\d{4}-\d{2}-\d{2}", v):
            errors.append(f"`{k}` must start with YYYY-MM-DD, got {v!r}")
    return errors, warnings


def broken_links(vault: Path, text: str, limit: int = 20) -> list[str]:
    names = {p.stem.lower() for p in (vault / "wiki").rglob("*.md")}
    names |= {p.name.lower() for p in (vault / "wiki").rglob("*") if p.is_file() and p.suffix != ".md"}
    bad = []
    for m in WIKILINK.finditer(text):
        target = m.group(1).strip().split("/")[-1].lower()
        target = target[:-3] if target.endswith(".md") else target
        if target and target not in names and m.group(1).strip() not in bad:
            bad.append(m.group(1).strip())
            if len(bad) >= limit:
                break
    return bad


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def _atomic_write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    # keep the page's mode; new pages get 0666 & ~umask like any editor (mkstemp would leave 0600)
    mode = (path.stat().st_mode & 0o777) if path.exists() else (0o666 & ~_UMASK)
    fd, tmp = tempfile.mkstemp(prefix=".wiki-", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as f:
            f.write(text)
        with contextlib.suppress(OSError):  # cosmetic; some filesystems refuse it
            os.chmod(tmp, mode)
        os.replace(tmp, path)
    except BaseException:
        with contextlib.suppress(OSError):
            os.unlink(tmp)
        raise


def _allocate_address(vault: Path) -> str | None:
    script = vault / "scripts" / "allocate-address.sh"
    counter = vault / ".vault-meta" / "address-counter.txt"
    if not (script.is_file() and counter.is_file()):
        return None
    r = subprocess.run(["bash", str(script)], cwd=vault, capture_output=True, text=True)
    addr = r.stdout.strip()
    return addr if r.returncode == 0 and re.match(r"^c-\d{6}$", addr) else None


def _today(today: str | None) -> str:
    return today or _dt.date.today().isoformat()


# ------------------------------------------------------------ operations ----

def write_page(vault: Path, path: str, content: str, mode: str = "create", base_hash: str | None = None,
               dry_run: bool = False, check_links: bool = True, today: str | None = None) -> dict:
    """Create or replace a page under wiki/, with lock, validation and atomic write."""
    if mode not in ("create", "replace"):
        raise WikiError("mode must be 'create' or 'replace'")
    target, vault_rel = _resolve_page(vault, path)
    if vault_rel in ("wiki/log.md",):
        raise WikiError("use wiki_log to add entries to wiki/log.md")
    if "\x00" in content:
        raise WikiError("content contains NUL bytes")
    content = content.replace("\r\n", "\n")
    if not content.endswith("\n"):
        content += "\n"

    secrets = secret_findings(content, vault)
    if secrets:
        raise WikiError("refused, the text looks like it contains: " + ", ".join(secrets)
                        + ". Remove it and keep only the name of the password-manager item.")

    lines, body = split_frontmatter(content)
    if lines is None:
        raise WikiError("page must start with a YAML frontmatter block (--- ... ---)")
    day = _today(today)

    with page_lock(vault, vault_rel):
        exists = target.is_file()
        old_text = target.read_text(encoding="utf-8") if exists else ""
        if mode == "create" and exists:
            raise WikiError(f"{vault_rel} already exists; use mode='replace' with the hash from reading it")
        if mode == "replace":
            if not exists:
                raise WikiError(f"{vault_rel} does not exist; use mode='create'")
            if not base_hash:
                raise WikiError(f"replacing {vault_rel} needs base_hash (call wiki_hash after reading it), "
                                "so changes made meanwhile are not overwritten")
            if base_hash != _sha(old_text):
                raise WikiError(f"{vault_rel} changed since you read it (hash {_sha(old_text)}); read it again and merge")
        old_fm = fm_keys(split_frontmatter(old_text)[0] or []) if exists else {}
        fm = fm_keys(lines)
        if "created" not in fm:
            lines = set_key(lines, "created", old_fm.get("created") or day)
        lines = set_key(lines, "updated", day)
        fm = fm_keys(lines)
        address = old_fm.get("address")
        if address and "address" not in fm:
            lines = set_key(lines, "address", address)
        elif not address and "address" not in fm and not exists:
            if not dry_run:
                new_addr = _allocate_address(vault)
                if new_addr:
                    lines = set_key(lines, "address", new_addr)
        fm = fm_keys(lines)
        errors, warnings = validate_frontmatter(fm)
        if errors:
            raise WikiError("; ".join(errors))
        text = assemble(lines, body)
        if check_links:
            bad = broken_links(vault, text)
            if bad:
                warnings.append("unresolved wikilinks: " + ", ".join(bad))
        if not dry_run:
            _atomic_write(target, text)
        return {"path": vault_rel, "written": not dry_run, "created": not exists, "address": fm.get("address"),
                "hash": _sha(text), "bytes": len(text.encode("utf-8")), "warnings": warnings}


def read_hash(vault: Path, path: str) -> dict:
    target, vault_rel = _resolve_page(vault, path)
    if not target.is_file():
        raise WikiError(f"{vault_rel} does not exist")
    text = target.read_text(encoding="utf-8")
    return {"path": vault_rel, "hash": _sha(text), "bytes": len(text.encode("utf-8"))}


def add_log_entry(vault: Path, entry_type: str, title: str, bullets: list[str] | None = None,
                  today: str | None = None) -> dict:
    """Insert `## [date] type | title` plus bullets at the top of wiki/log.md (entries are append-only)."""
    entry_type = entry_type.strip().lower()
    title = " ".join(title.split())
    if not TYPE_RE.match(entry_type):
        raise WikiError("type must be a short lowercase slug, e.g. update, ingest, fix, decision")
    if not title or len(title) > 200:
        raise WikiError("title is required (max 200 characters)")
    bullets = [" ".join(b.split()) for b in (bullets or []) if b and b.strip()]
    block_text = "\n".join([title, *bullets])
    secrets = secret_findings(block_text, vault)
    if secrets:
        raise WikiError("refused, the text looks like it contains: " + ", ".join(secrets))
    day = _today(today)
    target, vault_rel = _resolve_page(vault, "log.md")
    entry = f"## [{day}] {entry_type} | {title}\n" + "".join(
        (b if b.startswith("- ") else f"- {b}") + "\n" for b in bullets) + "\n"
    with page_lock(vault, vault_rel):
        if not target.is_file():
            raise WikiError("wiki/log.md not found")
        text = target.read_text(encoding="utf-8")
        m = re.search(r"^## \[\d{4}-\d{2}-\d{2}\]", text, re.M)
        if m:
            new = text[:m.start()] + entry + text[m.start():]
        else:  # fresh vault: the template holds a placeholder comment, or nothing after the header
            ph = re.search(r"^<!--\s*No entries yet.*?-->\n?", text, re.M | re.S)
            new = (text[:ph.start()] + entry + text[ph.end():]) if ph else text.rstrip("\n") + "\n\n" + entry
        lines, body = split_frontmatter(new)
        if lines is not None:
            lines = set_key(lines, "updated", day)
            new = assemble(lines, body)
        _atomic_write(target, new)
    return {"path": vault_rel, "heading": f"## [{day}] {entry_type} | {title}", "bullets": len(bullets)}


def edit_page(vault: Path, path: str, old: str, new: str, replace_all: bool = False,
              today: str | None = None) -> dict:
    """Replace an exact passage of an existing page (unique unless replace_all), under the page lock."""
    target, vault_rel = _resolve_page(vault, path)
    if vault_rel == "wiki/log.md":
        raise WikiError("use wiki_log to add entries to wiki/log.md")
    if not old:
        raise WikiError("old text is required")
    if old == new:
        raise WikiError("old and new text are identical")
    secrets = secret_findings(new, vault)
    if secrets:
        raise WikiError("refused, the new text looks like it contains: " + ", ".join(secrets)
                        + ". Keep only the name of the password-manager item.")
    with page_lock(vault, vault_rel):
        if not target.is_file():
            raise WikiError(f"{vault_rel} does not exist; use wiki_write with mode='create'")
        text = target.read_text(encoding="utf-8")
        n = text.count(old)
        if n == 0:
            raise WikiError("old text not found (it must match exactly, including spaces and line breaks)")
        if n > 1 and not replace_all:
            raise WikiError(f"old text occurs {n} times; add surrounding context or set replace_all")
        before_lines = split_frontmatter(text)[0]
        before_hits = secret_hits(text, vault)
        text = text.replace(old, new) if replace_all else text.replace(old, new, 1)
        added = sorted({name for name, _ in secret_hits(text, vault) - before_hits})
        if added:
            raise WikiError("refused, the edited page would contain: " + ", ".join(added)
                            + ". Keep only the name of the password-manager item.")
        lines, body = split_frontmatter(text)
        if lines is None:
            raise WikiError("the edit would break the frontmatter block")
        lines = set_key(lines, "updated", _today(today))
        errors, warnings = validate_frontmatter(fm_keys(lines))
        # pages that predate the contract (hot.md, index.md, hub pages lack `created`) stay editable:
        # refuse only what this edit breaks, report what was already missing
        before = set(validate_frontmatter(fm_keys(before_lines))[0]) if before_lines is not None else set()
        warnings += [f"already on the page: {e}" for e in errors if e in before]
        errors = [e for e in errors if e not in before]
        if errors:
            raise WikiError("; ".join(errors))
        text = assemble(lines, body)
        bad = broken_links(vault, new)
        if bad:
            warnings.append("unresolved wikilinks: " + ", ".join(bad))
        _atomic_write(target, text)
    return {"path": vault_rel, "replacements": n if replace_all else 1, "hash": _sha(text), "warnings": warnings}
