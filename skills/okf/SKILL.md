---
name: okf
description: >
  Navigate, maintain, and query an Open Knowledge Format (OKF) repository using
  deterministic index.md navigation, explicit [[wiki-links]], and graded memory
  writes. Use when working with an OKF knowledge base, agent memory/brain
  directory, deterministic context optimization, or when the user invokes /okf.
argument-hint: "[query | init | update | lint | graph] [path]"
license: MIT
compatibility: >
  Works with Claude Code, Codex, Antigravity, WorkBuddy, CodeBuddy, and ZCode.
  Zero required dependencies; optionally uses `okf` CLI (okf-sdk) or bundled
  Python 3 stdlib script `scripts/okf_check.py`.
metadata:
  version: "0.1.0"
  author: "okf-ecosystem"
---

# OKF — Deterministic Knowledge & Agent Memory

Navigate an OKF repository deterministically instead of guessing with broad unstructured scans. Read `references/okf-spec.md` only when you need the full schema.

## 1. Locate the OKF Root

Look for an OKF root containing `index.md` with `type: index` frontmatter in common locations (`company_brain/`, `agent_brain/`, `brain/`, `memory/`, `docs/brain/`, or the path passed by the user). If none exists and the user asks to create one, run `/okf-init`.

## 2. Deterministic Retrieval Protocol (Read Path)

Follow this strict order before falling back to broad search or RAG:

1. **Read `index.md` first**: Open the root `index.md` to map domains and high-frequency entry points.
2. **Drill down or fast-jump**:
   - Small/medium repo (< 100 files): open the target domain's `index.md`, then read the exact concept `.md` file.
   - Large repo (>= 100 files): grep/search filenames, titles, or YAML `type`/`tags` inside the OKF root to jump directly to 1–3 candidate files.
3. **Expand `[[wiki-links]]` (1–2 hops)**: Parse explicit `[[concept_path]]` links in the loaded file and read only the dependencies required to answer the task. Strip `#section` anchors and `|alias` display text when resolving paths.
4. **Cite provenance**: When answering, reference the exact concept file path, `updated_at`, and `citations` if present.

## 3. Graded Write Protocol (Write Path)

Never dump raw conversation logs into curated concept directories:

- **Episodic / temporary notes** (debugging trails, session findings) → append to `journals/YYYY-MM.md`.
- **Raw imported documents** (converted PDF/DOCX/etc.) → isolate under `sources/` with `type: source` and assets under `assets/<doc_slug>/`.
- **Durable rules / SSOT concepts** (metrics, schemas, architecture, gotchas, user preferences):
  1. Search existing files by `id`, `title`, and `tags` first — **update in place** rather than creating duplicates.
  2. Include YAML frontmatter with required `type` plus recommended `id`, `title`, `updated_at` (`YYYY-MM-DD`).
  3. Keep concept files under **200 lines** (`index.md` under **100 lines**). Split and cross-link via `[[path]]` if longer.
  4. Register every new file in its parent `index.md` (no orphan files).

## 4. Tooling Preference

- If `okf` CLI (`okf-sdk`) is installed on `PATH`, prefer `okf lint`, `okf graph`, and `okf init`.
- Otherwise, use the zero-dependency script `scripts/okf_check.py` (relative to this skill directory) for offline linting, 2D/3D Graph JSON export, and impact analysis.

## 5. Companion Slash Commands

- `/okf-init` — Bootstrap a minimal OKF skeleton (`project`, `memory`, or `company` preset).
- `/okf-update` — Dedup-first concept upsert, journal logging, and consolidation.
- `/okf-lint` — Check missing `type`, broken/ambiguous `[[links]]`, orphans, oversized or stale files.
- `/okf-graph` — Export 2D/3D Graph JSON, Mermaid preview, or N-hop impact analysis.
