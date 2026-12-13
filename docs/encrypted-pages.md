# Encrypted pages (optional)

For pages that must not sit in plaintext in the repository or on a phone (health, money, family papers). Uses [age](https://github.com/FiloSottile/age) (`brew install age`, `apt install age`).

## Model

- A private page keeps its path. `<page>.md` becomes a **placeholder**: the original frontmatter plus `encrypted: true`, the title and one neutral summary line. The content is in `<page>.md.age` next to it (ASCII armor). Links, the graph and search keep working on the placeholder; the content is not indexed.
- **The key is never in the repository.** `~/.config/age/tablinum.key` (mode 600; `TABLINUM_AGE_KEY` overrides it). Recipients (public keys) are in `.vault-meta/age-recipients.txt` and are safe to commit. The placeholder keeps the page's original frontmatter (title, tags, links): do not put anything you want hidden there. **Back the key up outside the machine** (a password manager document and a paper copy): without it the pages are lost.
- `.vault-meta/private-paths.txt` lists glob patterns (from the repository root) of pages that must stay encrypted. `check` refuses plaintext there and refuses a placeholder that holds more than a few lines.

## Commands

```bash
bash scripts/wiki-private.sh init                       # create the key and the recipient once
bash scripts/wiki-private.sh encrypt wiki/life/x.md "One neutral line."
bash scripts/wiki-private.sh show wiki/life/x.md        # print the decrypted page
T=$(bash scripts/wiki-private.sh edit-start wiki/life/x.md)   # private temp file outside the repo
#   ... edit "$T" ...
bash scripts/wiki-private.sh edit-end wiki/life/x.md "$T"     # verify, re-encrypt, delete the temp file
bash scripts/wiki-private.sh edit-abort "$T"            # drop the temp file without saving
bash scripts/wiki-private.sh clean [MINUTES]            # delete leftover temp files older than MINUTES (default 60)
bash scripts/wiki-private.sh decrypt wiki/life/x.md     # back to plaintext (then drop it from private-paths.txt)
bash scripts/wiki-private.sh rekey                      # re-encrypt every page to the current recipients
bash scripts/wiki-private.sh list
bash scripts/wiki-private.sh check [--staged]
```

Pre-commit check (local, not versioned): if `.git/hooks/pre-commit` does not exist, `cp bin/hooks/pre-commit .git/hooks/pre-commit`; if you already have one, add a call to `bash scripts/wiki-private.sh check --staged` instead of replacing it.

**On another machine:** restore the key from your backup to `~/.config/age/tablinum.key` (mode 600) **before** anything else, then run `init`. `init` refuses to create a new key when encrypted pages exist; `init --new-key` is for starting over (old pages then stay unreadable). To add a second key as recipient: `init` on that machine, commit its line in `.vault-meta/age-recipients.txt`, then run `rekey` where the old key is.

## Limits

- Git history keeps what was committed in plaintext before. To remove it, rewrite the history (`git filter-repo`) and force-push, after a backup.
- Anyone who can read the key file (your user, an unlocked disk) can read the pages: rely on disk encryption and the screen lock.
- Whatever `show` prints enters the transcript of the agent or terminal that ran it (and, for a hosted agent, goes to its provider). Prefer targeted reads of the decrypted text over printing a whole page, and decrypt only when the task needs it. `edit-start` leaves plaintext in a private temp folder (`$XDG_RUNTIME_DIR` or `$TMPDIR`, one folder per user) until `edit-end`, `edit-abort` or `clean`; run `clean` at the start of a session.
- Never copy decrypted content into other pages, logs, hot cards, commit messages or chats sent to external services.
- Skills that write the vault must treat `encrypted: true` pages as read-only unless the user asks; edit them only through `edit-start` / `edit-end`.
