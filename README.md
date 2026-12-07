# okf-skill

**English** | [中文](./README.zh-CN.md)

> **Zero-dependency Agent Skills for Open Knowledge Format (OKF v0.3)** — pure-stdlib BM25F search, progressive-disclosure `--outline`, dual-link (`[[wiki-links]]` + Markdown) navigation, graded agent memory, `--security` health linting, and 2D/3D knowledge graph export.

Works out of the box with **Claude Code**, **Codex**, **Antigravity**, **WorkBuddy**, **CodeBuddy**, and **ZCode** via the open [Agent Skills (`agentskills.io`)](https://agentskills.io) standard and slash commands.

---

## Included Slash Commands

| Command | Skill Directory | Purpose |
| :--- | :--- | :--- |
| **`/okf`** | `skills/okf` | Core OKF v0.3 navigation (`index.md` → BM25F / `--outline` → 1–2 hop dual links) & graded write protocol |
| **`/okf-init`** | `skills/okf-init` | 5-minute minimal skeleton bootstrap (`project`, `memory`, or `company` preset) |
| **`/okf-update`** | `skills/okf-update` | Read-before-write dedup upsert, structured `playbooks/`, `journals/` logging, and consolidation (GC) |
| **`/okf-lint`** | `skills/okf-lint` | Audit missing `type`, broken/ambiguous dual links, `status`/`superseded_by`, orphans, staleness, and `--security` hygiene |
| **`/okf-graph`** | `skills/okf-graph` | Export standard 2D/3D Graph JSON (`okf-graph` / ECharts / D3), Mermaid preview, and N-hop impact analysis |

### Highlights in v0.4.0

- **Pure-Stdlib BM25F Offline Engine (`okf_check.py`)**: 6-field weighted BM25F (`id`, `title`, `aliases`, `code_refs`, `tags`, `body`) with inverted index, CamelCase/snake_case & CJK 2-gram tokenization, and automatic `status: deprecated` demotion.
- **Progressive Disclosure (`--outline`)**: Both `search --outline` and `context --outline` return compact metadata, headings, summaries, and outgoing links so agents orient in 1 turn without blowing context budgets.
- **OKF v0.3 Interoperability**: Dual-link resolution (`[[wiki-links]]` + relative `[text](path.md)`) across `search`, `context`, `lint`, `graph`, and `impact`, plus lifecycle validation for `status` (`draft|stable|deprecated`), `superseded_by`, `trust`, and per-file `stale_after`.
- **Security Hygiene Audit (`lint --security`)**: Detects hardcoded API keys / private keys (ignoring safe placeholders), prompt-injection / exfiltration directives, and risky remote shell pipes (`curl|wget ... | sh`).
- **Agent-First Ergonomics & Manifests**: Machine-readable `schema --json` & structured `--json` error envelopes, Read-Before-Write & `playbooks/` distillation guidelines (`playbook.md.tpl`), and zero-config manifests (`plugin.json`, `.claude-plugin/plugin.json`, `.codex-plugin/plugin.json`).

---

## Quick Install

### Option 1: `npx skills` (Recommended, requires Node >= 20)

> Requires **Node.js >= 20** (if you are on Node 18 or prefer zero Node dependency, use Option 3 `./install.sh`).

```bash
# Install all OKF skills globally
npx skills add choococo/okf-skill --global

# Install for a specific agent (e.g. Claude Code or Codex)
npx skills add choococo/okf-skill --agent claude-code
npx skills add choococo/okf-skill --agent codex
```

### Option 2: Claude Code Plugin Marketplace

```bash
/plugin marketplace add choococo/okf-skill
/plugin install okf-skill@okf-skill
```

### Option 3: Bundled Multi-Platform Installer (`install.sh`)

```bash
git clone https://github.com/choococo/okf-skill.git
cd okf-skill

# Install into all supported agents globally (symlink)
./install.sh --target all --scope global

# Or target a single platform
./install.sh --target claude --scope global
./install.sh --target codex --scope global
./install.sh --target antigravity --scope global
./install.sh --target workbuddy --scope global
./install.sh --target codebuddy --scope global
./install.sh --target zcode --scope global

# Project-level install (shared via git)
./install.sh --target claude --scope project --project-dir /path/to/your/project --mode copy
```

### Platform Skill Paths

| Platform | Global Path | Project Path |
| :--- | :--- | :--- |
| **Cross-Agent Standard / Antigravity** | `~/.agents/skills/` | `.agents/skills/` |
| **Claude Code** | `~/.claude/skills/` | `.claude/skills/` |
| **Codex** | `~/.agents/skills/` or `~/.codex/skills/` | `.agents/skills/` |
| **WorkBuddy** | `~/.workbuddy/skills/` | `.workbuddy/skills/` |
| **CodeBuddy** | `~/.codebuddy/skills/` | `.codebuddy/skills/` |
| **ZCode** | `~/.agents/skills/` or `~/.zcode/skills/` | `.agents/skills/` |

---

## Zero-Dependency Offline Tool (`okf_check.py`)

Every skill automatically prefers `okf` / `okf-memory` CLI when **`okf-memory`** is installed, and seamlessly falls back to the bundled Python 3 stdlib script `skills/okf/scripts/okf_check.py` (no `pip install` needed):

```bash
# 1. Bootstrap a minimal OKF skeleton (presets: project | memory | company)
python3 skills/okf/scripts/okf_check.py init ./agent_brain --preset memory

# 2. One-turn context bundle: load entry node + 1-hop dual links (optional --outline for low-token scans)
python3 skills/okf/scripts/okf_check.py context ./agent_brain index --hops 1 --max-lines 300 --outline

# 3. Pure-stdlib BM25F search across id, title, aliases, code_refs, tags, body (or --for-path)
python3 skills/okf/scripts/okf_check.py search ./agent_brain "preferences" --outline
python3 skills/okf/scripts/okf_check.py search ./agent_brain --for-path src/auth/jwt.py

# 4. Audit an OKF repository (OKF v0.3 lifecycle + dual links + optional --security scan)
python3 skills/okf/scripts/okf_check.py lint ./agent_brain --stale-days 90 --security

# 5. Export 2D/3D Graph JSON (for okf-graph, ECharts, D3)
python3 skills/okf/scripts/okf_check.py graph ./agent_brain --format json -o graph.json

# 6. Render Mermaid preview
python3 skills/okf/scripts/okf_check.py graph ./agent_brain --format mermaid

# 7. Run 2-hop impact / backlink blast-radius analysis
python3 skills/okf/scripts/okf_check.py impact ./agent_brain analytics/tables/customers --hops 2

# 8. Machine-readable CLI schema & exit-code contract for agents
python3 skills/okf/scripts/okf_check.py schema --json
```

---

## Multi-Host Plugin Manifests

In addition to `npx skills` and `./install.sh`, this repository ships standard zero-config plugin & marketplace manifests (`plugin.json`, `.claude-plugin/plugin.json`, `.claude-plugin/marketplace.json`, `.codex-plugin/plugin.json`) so Antigravity, Claude Code, Codex, and community skill directories can discover and install all 5 skills directly.

---

## Running Tests

```bash
python3 -m unittest discover -s tests -v
```

## OKF Ecosystem

- **`okf-skill`** (this repo) — Lightweight, zero-dependency Agent Skills, pure-stdlib BM25F offline CLI & slash commands
- **`okf-memory`** — Self-contained OKF core engine & multi-agent Memory middleware (`okf` / `okf-memory` CLI, BM25F, `code_refs`, MCP Server, `anydoc` ingest)
- **`okf-graph`** — Pure-frontend 2D/3D interactive knowledge graph workbench (Vue 3 + TypeScript + Pure HTML5 Canvas 2D/3D)
- **`okf-harness`** — Hybrid knowledge & context orchestration engine (combining OKF, PageIndex, RAG, and multimodal workflows)

## References

- [Open Knowledge Format (OKF) Specification](https://github.com/open-knowledge-format/open-knowledge-format) — Official vendor-neutral specification introduced by Google Cloud
- [超越 RAG：谷歌 OKF 详解 (DeepNoMind)](https://www.deepnomind.com/blog/%E8%B6%85%E8%B6%8A%20RAG%EF%BC%9A%E8%B0%B7%E6%AD%8C%20OKF%20%E8%AF%A6%E8%A7%A3) — Technical deep-dive on Google OKF and deterministic navigation vs RAG
- [PageIndex (VectifyAI)](https://github.com/VectifyAI/PageIndex) — Vectorless, reasoning-based tree-index RAG framework (complementary to OKF for static long documents)
- [Agent Skills Open Standard (`agentskills.io`)](https://agentskills.io) — Portable skill format for AI coding agents

## License

MIT
