---
name: privacy-rules
description: "Privacy rules for an agent working on a tablinum vault. Use before writing a wiki page, a commit or pull request to a shared or public repository, or a request to an external service, and whenever a secret or other people's personal data comes up."
---

# Privacy rules

## Secrets

- Passwords, tokens, private keys and one-time codes never go into the vault, commits, logs or chat. The vault holds only the name of the password-manager item.
- Ask for secrets through the harness's secret mechanism (a private prompt that runs a command with the value in its environment), never in chat. If the user pastes one in chat, tell them to rotate it.
- Local copies for agents: files readable only by the user (mode 0600) outside the vault. To check a file that holds keys, print field names and lengths, never values.
- If a secret leaks into an output anyway, say so at once and make it useless (rotate it, or cancel before it becomes valid).

## The vault (even a private one)

- Keep out: other people's phone numbers, e-mail and street addresses, health data, their money matters, private conflicts.
- Originals, transcripts, chats and media stay outside the vault; the vault keeps a source note with an index and a short description.
- Personal-life notes only if the optional `wiki/life/` layer exists, with `sensitive: true` (see `wiki/meta/personal-network-conventions.md`).
- Optional local rules: `.vault-meta/privacy-patterns.txt`, one regex per line, enforced by `wiki_write` when the tablinum-wiki MCP server is in use. Never commit real data into that file in a shared repository.

## Shared and public repositories

- Propose only generic machinery: no personal data, no names of people, homes, devices or accounts, no password-manager references.
- Build contribution branches from the upstream branch in a clean worktree, never from a personal vault; keep the `bin/hooks/pre-push` guard installed (`cp bin/hooks/pre-push .git/hooks/pre-push`) and never bypass it with `--no-verify`.
- Commit with the author's no-reply address if they prefer not to publish an e-mail.
- Before pushing, search the diff for names, e-mail addresses, private IP addresses, home-directory paths and text in the user's own language.

## External services

- Never put the user's name, e-mail, project or personal data into requests to outside services (headers, URLs, payloads, User-Agent) without explicit consent.
- Do not send personal notes to free models or services that keep or train on data.

- **Encrypted pages** (`encrypted: true`, content in `<page>.md.age`, see `docs/encrypted-pages.md`): treat as read-only unless the user asks; read with `bash scripts/wiki-private.sh show`, edit only with `edit-start` / `edit-end`; never copy their content into other pages, logs, hot cards, commit messages or messages to external services.
