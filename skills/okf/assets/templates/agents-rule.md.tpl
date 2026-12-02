## OKF Knowledge Base Protocol (active when `{{okf_root}}/index.md` exists)

- **Read first**: Before broad codebase searches, load `{{okf_root}}/index.md` via `/okf` (`context` command, 1-hop) to get architecture, commands, and gotchas in one turn.
- **Auto-capture durable findings**: Proactively invoke `/okf-update` (or propose an update) only when:
  1. The user corrects a mistake (wrong command, wrong path, wrong business logic);
  2. A non-obvious pitfall is resolved (env, permissions, dependency quirks, hidden invariants);
  3. Build/test/deploy commands or core module boundaries change.
- **Skip noise**: Never record routine CRUD, obvious typos, or one-off debug edits. Put unconfirmed debugging trails in `{{okf_root}}/journals/YYYY-MM.md`.
- **Keep clean**: Dedup before writing, keep concept files `< 200` lines, and run `/okf-lint` after structural updates.
