---
name: okf-init
description: >
  Bootstrap a minimal, deterministic OKF knowledge base or multi-agent memory
  skeleton (project, memory, or company preset) in minutes without bulk-converting
  every file. Use when starting a new OKF repo, setting up agent_brain/ or
  company_brain/, or when the user invokes /okf-init.
argument-hint: "[target_dir] [--preset project|memory|company]"
license: MIT
compatibility: >
  Works with Claude Code, Codex, Antigravity, WorkBuddy, CodeBuddy, and ZCode.
metadata:
  version: "0.1.0"
  author: "okf-ecosystem"
---

# OKF Init — Minimal Skeleton Bootstrap

Initialize a lean, immediately usable OKF repository. Follow the 80/20 rule: scaffold only the minimal high-value skeleton; never bulk-convert all existing project files upfront.

## 1. Choose Preset & Target Directory

If the user did not specify a preset, pick the best fit or ask briefly:

- **`project`** (default for code repos, e.g. `docs/brain/` or `.okf/`):
  - `index.md`, `architecture.md`, `commands.md`, `gotchas.md`, `journals/`, `sources/`
- **`memory`** (for multi-agent personal/workspace memory, e.g. `agent_brain/`):
  - `index.md`, `profile/preferences.md`, `profile/environment.md`, `projects/index.md`, `playbooks/index.md`, `journals/`, `sources/`
- **`company`** (for team/enterprise SSOT, e.g. `company_brain/`):
  - `index.md`, `engineering/index.md`, `analytics/index.md`, `operations/index.md`, `journals/`, `sources/`

## 2. Inspect Existing Context (Fast Scan Only)

If initializing inside an existing codebase (`project` preset), read only top-level manifests (`README.md`, `package.json`, `pyproject.toml`, `go.mod`, `Makefile`, top-level directory listing) to populate real facts in `architecture.md` and `commands.md`. Never invent commands or file paths.

## 3. Create Files Using OKF v0.1 Templates

Follow the templates in `../okf/assets/templates/` (`index.md.tpl`, `concept.md.tpl`, `journal.md.tpl`):

1. Every `.md` file starts with YAML frontmatter containing at least `type`, `id`, `title`, and today's `updated_at` (`YYYY-MM-DD`).
2. Root `index.md` stays under **100 lines** and links every created concept via `[[root-relative-path]]`.
3. Add `citations` pointing to real source files (e.g. `pyproject.toml`, `README.md`) where applicable.

## 4. Verify Immediately

Run `okf lint <target_dir>` if `okf` CLI is installed, otherwise run:

```bash
python3 ../okf/scripts/okf_check.py lint <target_dir>
```

Confirm zero broken links, zero orphans, and zero missing `type` fields before reporting completion.
