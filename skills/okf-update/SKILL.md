---
name: okf-update
description: >
  Incrementally update an OKF knowledge base or agent memory with dedup-first
  upsert, episodic journal logging, and journal-to-concept consolidation (GC).
  Use after fixing a tricky bug, learning a user preference, changing a metric
  or schema, or when the user invokes /okf-update.
argument-hint: "[--journal | --consolidate] <topic or finding>"
license: MIT
compatibility: >
  Works with Claude Code, Codex, Antigravity, WorkBuddy, CodeBuddy, and ZCode.
metadata:
  version: "0.1.0"
  author: "okf-ecosystem"
---

# OKF Update — Dedup-First Upsert & Consolidation

Keep the OKF repository clean and accurate during ongoing work without creating duplicate or conflicting fragments.

## 1. Classify the Write

Decide which tier the new information belongs to:

- **Tier A — Episodic / Temporary (`--journal` or unverified trail)**:
  - Append a dated bullet entry to `journals/YYYY-MM.md` (create from `../okf/assets/templates/journal.md.tpl` if missing).
  - Do not modify curated concept directories yet.
- **Tier B — Durable SSOT Concept (default for confirmed rules, schemas, preferences, gotchas, ADRs)**:
  - Proceed to Step 2 (Dedup-First Upsert).
- **Tier C — Memory Consolidation (`--consolidate`)**:
  - Read `journals/YYYY-MM.md`, extract durable patterns/rules repeated or confirmed as permanent, upsert them into formal concept files (Step 2), and mark those journal entries as `[consolidated → [[target_path]]]`.

## 2. Dedup-First Upsert Procedure

1. **Search before writing**: Check `index.md` and search existing concept files by `id`, `title`, and `tags`.
   - If a matching concept exists → **update it in place** (merge new facts, remove contradicted stale lines).
   - Only create a new file if no existing concept covers the topic.
2. **Enforce frontmatter & size**:
   - Ensure `type` is present and update `updated_at` to today (`YYYY-MM-DD`).
   - Add `citations` if derived from a code file, PR, or `[[sources/...]]` doc.
   - Keep the file under **200 lines**; if it grows beyond 200 lines, split into sub-concepts and connect them with `[[wiki-links]]`.
3. **Maintain graph & index**:
   - Add explicit `[[root-relative-path]]` links to related concepts.
   - If a new file was created, register it in its parent `index.md` (and root `index.md` if it is a top-level hub).

## 3. Validate & Report Diff

Run `okf lint <root>` (or `python3 ../okf/scripts/okf_check.py lint <root>` relative to this skill directory). Report:
- Files updated or created;
- Any new `[[links]]` added;
- Lint status (pass/warnings).
