---
name: okf
description: >
  Navigate, maintain, and query an Open Knowledge Format (OKF) repository using
  deterministic index.md navigation, 1-turn [[wiki-link]] context bundling, and
  graded agent memory writes. Use for OKF knowledge bases, agent_brain / memory,
  deterministic context optimization, 查知识库, 查项目规范, 查架构文档, 记忆优化, or /okf.
argument-hint: "[query | context | search | init | update | lint | graph] [path]"
license: MIT
compatibility: >
  Works with Claude Code, Codex, Antigravity, WorkBuddy, CodeBuddy, and ZCode.
  Zero required dependencies; prefers `okf` / `okf-memory` CLI when installed and
  falls back to bundled Python 3 stdlib script `scripts/okf_check.py`.
metadata:
  version: "0.3.0"
  author: "okf-ecosystem"
---

# OKF — Deterministic Knowledge & Agent Memory

Navigate an OKF repository deterministically in 1–2 tool turns instead of burning tokens on broad scans. Read `references/okf-spec.md` only when you need the full schema.

## 1. Locate the OKF Root & Script Path

- **OKF root**: Look for a directory containing `index.md` with `type: index` frontmatter (`company_brain/`, `agent_brain/`, `brain/`, `memory/`, `docs/brain/`, or the path passed by the user). If none exists and the user wants one, invoke `/okf-init`.
- **Tool resolution (never assume `cwd` is the skill folder)**:
  1. If `okf-memory` or `okf` CLI (from `okf-memory`) is on `PATH`, prefer them (supports BM25F, `--for-path`, `--drift-git`, `--scorecard`, and `changes`).
  2. Otherwise resolve `<okf-script>` as the **absolute path** to `scripts/okf_check.py` inside this skill's own directory (the folder containing this `SKILL.md`).

## 2. Fast Deterministic Retrieval Protocol (Read Path)

1. **Before editing a source file (`--for-path`)**: Check whether any OKF concept binds rules to that file via `code_refs`:
   ```bash
   okf-memory recall --for-path <path/to/file> --hops 1
   # Fallback (zero-dep):
   python3 "<abs-path-to-okf-skill>/scripts/okf_check.py" search <okf_root> --for-path <path/to/file>
   ```
2. **One-turn context bundle (fastest when entry node is known)**: Pull the node + 1-hop `[[wiki-links]]` in **one single turn**:
   ```bash
   python3 "<abs-path-to-okf-skill>/scripts/okf_check.py" context <okf_root> <node_id> --hops 1 --max-lines 300
   ```
3. **Fast BM25F / keyword jump (supports EN, CJK 2-gram, `aliases`, and `code_refs`)**:
   ```bash
   python3 "<abs-path-to-okf-skill>/scripts/okf_check.py" search <okf_root> "<keywords>"
   ```
4. **Recent knowledge changes**: Use `okf-memory changes --since 7d` to inspect recently added or updated concepts.
5. **Cite provenance**: Reference exact concept paths, `updated_at`, and `citations` when answering.

## 3. Graded Write Protocol (Write Path)

- **Episodic / temporary notes** (debugging trails, session logs) → append to `journals/YYYY-MM.md`.
- **Raw imported documents** (PDF/DOCX/etc.) → isolate under `sources/` (`type: source`) with assets in `assets/<doc_slug>/`.
- **Durable SSOT concepts** (metrics, schemas, architecture, gotchas, playbooks, user preferences):
  1. Search existing files first — **update in place** rather than creating duplicates.
  2. **Respect write protection**: Never silently overwrite files marked `protected: true` or `trust: verified`; append the proposed update to `journals/YYYY-MM.md` and ask for human confirmation.
  3. Include YAML frontmatter with required `type` plus `id`, `title`, `updated_at` (`YYYY-MM-DD`), plus optional `aliases` (Obsidian-compatible synonyms) and `code_refs` (bound source paths/globs).
  4. Keep concepts under **200 lines** (`index.md` under **100 lines**; `profile/preferences.md` compact under **60 lines**); split and cross-link via `[[path]]`.
  5. Register every new file in its nearest ancestor `index.md` (no orphans).

## 4. Companion Slash Commands

- `/okf-init` — 10ms minimal skeleton bootstrap (`project`, `memory`, or `company` preset).
- `/okf-update` — Dedup-first concept upsert, journal logging, and consolidation.
- `/okf-lint` — Audit missing `type`, broken/ambiguous `[[links]]`, orphans, oversized, and stale files.
- `/okf-graph` — Export 2D/3D Graph JSON, Mermaid preview, or N-hop impact analysis.
