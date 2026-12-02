---
name: okf-lint
description: >
  Audit an OKF knowledge base or agent memory repository for health issues:
  missing YAML frontmatter `type`, broken or ambiguous [[wiki-links]], orphan
  files, oversized files (>200 lines), and stale timestamps. Use for OKF QA,
  pre-commit checks, or when the user invokes /okf-lint.
argument-hint: "[okf_root] [--stale-days 90] [--json]"
license: MIT
compatibility: >
  Works with Claude Code, Codex, Antigravity, WorkBuddy, CodeBuddy, and ZCode.
metadata:
  version: "0.1.0"
  author: "okf-ecosystem"
---

# OKF Lint — Knowledge Base Health Audit

Run a fast, deterministic audit of an OKF repository without modifying files unless the user explicitly asks to fix issues.

## 1. Run the Checker

1. Prefer `okf lint <okf_root>` if `okf` CLI (`okf-sdk`) is installed.
2. Otherwise run the bundled zero-dependency checker:

```bash
python3 ../okf/scripts/okf_check.py lint <okf_root> --stale-days 90
```

Pass `--json` when machine-readable output is needed.

## 2. Checks Performed

- **Errors (must fix)**:
  - Missing YAML frontmatter or missing required `type` field.
  - Broken `[[wiki-links]]` pointing to non-existent files.
  - Ambiguous short-name links `[[name]]` matching multiple files.
- **Warnings (should review)**:
  - Orphan concept files (not linked from any `index.md` or peer concept).
  - Oversized files (`> 200` lines for concepts, `> 100` lines for `index.md`).
  - Missing recommended fields (`id`, `title`, `updated_at`) or stale `updated_at` older than `--stale-days`.

## 3. Present Actionable Findings

Group findings by severity (**Errors** first, then **Warnings**), include exact file paths and line numbers, and suggest concrete fixes (e.g. replacing an ambiguous `[[customers]]` with `[[analytics/tables/customers]]` or registering an orphan in `index.md`).
