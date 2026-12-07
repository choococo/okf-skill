# OKF v0.3 Specification (Skill Reference)

Open Knowledge Format (OKF) organizes deterministic, single-source-of-truth (SSOT) knowledge as plain-text Markdown + YAML Frontmatter + explicit `[[wiki-links]]`, versioned in Git.

## 1. Directory Layout

```text
<okf_root>/
├── index.md                     # Root navigation map (<100 lines, progressive disclosure entry)
├── <domain>/
│   ├── index.md                 # Domain index listing concepts and sub-domains
│   └── <concept>.md             # Atomic concept file (100-200 lines max)
├── sources/                     # Isolated raw ingested documents (type: source)
│   └── ...
├── assets/                      # Extracted images & attachments from ingested docs
│   └── <doc_slug>/
│       ├── images/
│       └── attachments/
└── journals/                    # Episodic / session logs (YYYY-MM.md), periodically consolidated
    └── 2026-12.md
```

## 2. YAML Frontmatter Rules

- **Required**: `type` (non-empty string).
- **Built-in recommended `type` values**: `index`, `metric`, `schema`, `architecture`, `api`, `runbook`, `adr`, `preference`, `gotcha`, `playbook`, `source`, `journal`. Custom strings are allowed.
- **Recommended fields**:
  - `id`: root-relative path without `.md` (e.g. `analytics/metrics/active_users`)
  - `title`: human-readable title
  - `owner`: responsible person or team
  - `updated_at`: ISO date `YYYY-MM-DD`
  - `tags`: list of short keywords
  - `aliases`: optional list of Obsidian-compatible synonyms/abbreviations (e.g. `[WAU, 周活]`)
  - `code_refs`: optional list of bound source paths or globs (e.g. `["src/auth/*.py"]`) for `--for-path` & `--drift-git`
  - `okf_version`: optional specification version marker (e.g. `"0.3"`)
  - `status`: optional lifecycle state (`draft` | `stable` | `deprecated`); `deprecated` concepts are demoted in BM25F search and should point to `superseded_by`
  - `superseded_by`: optional replacement concept ID or `[[wiki-link]]` when `status: deprecated`
  - `trust`: optional provenance tier (`verified` | `generated`); `verified` concepts require explicit human `--force` to overwrite
  - `protected`: optional boolean (`true` blocks automated overwrites and routes proposals into `journals/`)
  - `stale_after`: optional per-file staleness override (e.g. `30d`, `4w`, `3m`)
  - `citations`: list of source files, URLs, or `[[sources/...]]` references

## 3. Explicit Link Rules (Dual-Link OKF v0.3)

Both `[[wiki-links]]` and standard relative Markdown links `[label](path.md)` are first-class links across `search`, `context`, `lint`, `graph`, and `impact`:

- **Preferred wiki-link**: root-relative path without `.md` — e.g. `[[analytics/tables/customers]]`.
- **Standard Markdown relative link**: `[Customers Table](../tables/customers.md)` or `[Architecture](./architecture.md#overview)` — resolved relative to the linking file's directory (external `http(s)://` URLs and non-`.md` assets are ignored by link validation).
- **Short name**: `[[customers]]` is allowed **only if** unambiguous across the repository; duplicate short names are reported as lint errors.
- **Section anchors & display aliases**: `[[analytics/tables/customers#primary-keys]]` and `[[analytics/tables/customers|Customers Table]]` are supported; link resolution strips `#section` and `|alias`.
- **No broken links**: every internal link must resolve to an existing `.md` file.

## 4. Hygiene & Security Constraints

- **Atomic length**: keep concept files under `200` lines (`index.md` under `100` lines; `profile/preferences.md` under `60` lines). Split large files into sub-concepts and connect via explicit links.
- **Read-before-write & write protection**: read existing concepts before updating; never silently overwrite or delete concepts with `protected: true` or `trust: verified` (deflect automated proposals into `journals/YYYY-MM.md`).
- **No secrets or prompt injection**: never commit raw API keys, private keys, or hidden instruction-override directives into OKF files; audit with `lint --security`.
- **No orphans**: every formal concept file must be linked from an `index.md` or another concept file.
- **Graded writes**:
  - Temporary session notes / troubleshooting logs → append to `journals/YYYY-MM.md`.
  - Formal concepts → dedup first (`id`/`title`/`path`), update in place, refresh `updated_at`, ensure `index.md` lists it.
- **Source isolation**: raw converted documents (PDF/DOCX/etc.) belong in `sources/` with `type: source`; curated concepts reference them rather than dumping raw dumps into formal directories.
