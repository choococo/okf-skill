# okf-skill

[English](./README.md) | **中文**

> **零依赖的 OKF v0.3（Open Knowledge Format）Agent Skills 集合** —— 内置纯标准库 BM25F 检索、渐进式 `--outline` 大纲、双链（`[[wiki-links]]` + Markdown）导航、分级记忆写入、`--security` 安全巡检以及 2D/3D 知识图谱导出。

完全遵循开放的 [Agent Skills (`agentskills.io`)](https://agentskills.io) 标准，支持通过 `/斜杠命令` 在 **Claude Code、Codex、Antigravity、WorkBuddy、CodeBuddy、ZCode** 中开箱即用。

---

## 内置斜杠命令（Slash Commands）

| 命令 | Skill 目录 | 核心用途 |
| :--- | :--- | :--- |
| **`/okf`** | `skills/okf` | 核心 OKF v0.3 导航协议（`index.md` → BM25F / `--outline` → 1–2 跳双链展开）与分级写入规范 |
| **`/okf-init`** | `skills/okf-init` | 5 分钟最小骨架初始化（支持 `project` / `memory` / `company` 三套预设，不搞全量暴力转换） |
| **`/okf-update`** | `skills/okf-update` | 先读后改的查重增量更新、结构化 `playbooks/` 沉淀、`journals/` 情景日志与记忆蒸馏（GC） |
| **`/okf-lint`** | `skills/okf-lint` | 知识库健康与安全巡检（缺失 `type`、双链死链/歧义、`status`/`superseded_by`、孤岛、过期与 `--security` 防投毒/密钥扫描） |
| **`/okf-graph`** | `skills/okf-graph` | 导出 2D/3D 前端标准 Graph JSON（`okf-graph` / ECharts / D3）、Mermaid 预览与 N 跳影响范围分析 |

### v0.4.0 核心更新亮点

- **纯标准库 BM25F 离线搜索引擎（`okf_check.py`）**：与 `okf-memory` 对齐的 6 字段加权 BM25F（`id`、`title`、`aliases`、`code_refs`、`tags`、`body`）、倒排索引、中英代码分词，以及 `status: deprecated` 自动降权与 `superseded_by` 指向提示。
- **渐进式披露（`--outline`）**：`search --outline` 与 `context --outline` 仅输出元信息、标题大纲、首段摘要与出链，避免大文档撑爆上下文窗口。
- **OKF v0.3 协议互通**：全面支持 `[[wiki-links]]` 与标准相对 Markdown 链接 `[text](path.md)` 双链解析，新增 `status`（`draft|stable|deprecated`）、`superseded_by`、`trust` 及单文件 `stale_after` 生命周期校验。
- **知识库安全卫生巡检（`lint --security`）**：静态检测硬编码 API Key / 私钥泄露（自动跳过占位符示例）、Prompt Injection / 凭据外泄指令，以及高危远程管道脚本（`curl|wget ... | sh`）。
- **Agent 友好契约与多宿主清单**：新增 `schema --json` 能力自发现与结构化 `--json` 错误信封、先读后改护栏与 `playbooks/` 模板（`playbook.md.tpl`），并内置 `plugin.json` / `.claude-plugin/plugin.json` / `.codex-plugin/plugin.json`。

---

## 快速安装

### 方式一：`npx skills`（推荐，需 Node >= 20）

> 需要 **Node.js >= 20**（若本机为 Node 18 或希望零 Node 依赖，直接使用方式三 `./install.sh`）。

```bash
# 全局安装全部 OKF Skills
npx skills add choococo/okf-skill --global

# 按指定 Agent 安装（例如 Claude Code 或 Codex）
npx skills add choococo/okf-skill --agent claude-code
npx skills add choococo/okf-skill --agent codex
```

### 方式二：Claude Code 插件市场一键安装

```bash
/plugin marketplace add choococo/okf-skill
/plugin install okf-skill@okf-skill
```

### 方式三：使用自带多平台安装脚本（`install.sh`）

```bash
git clone https://github.com/choococo/okf-skill.git
cd okf-skill

# 一键软链安装到本机全部主流 Agent（推荐）
./install.sh --target all --scope global

# 或者只安装到指定平台
./install.sh --target claude --scope global
./install.sh --target codex --scope global
./install.sh --target antigravity --scope global
./install.sh --target workbuddy --scope global
./install.sh --target codebuddy --scope global
./install.sh --target zcode --scope global

# 项目级安装（可随项目 Git 仓库共享给团队成员）
./install.sh --target claude --scope project --project-dir /path/to/your/project --mode copy

# 卸载
./install.sh --target all --scope global --uninstall
```

### 各主流平台 Skills 目录对照

| 平台 | 全局目录 | 项目级目录 |
| :--- | :--- | :--- |
| **跨 Agent 通用标准 / Antigravity** | `~/.agents/skills/` | `.agents/skills/` |
| **Claude Code** | `~/.claude/skills/` | `.claude/skills/` |
| **Codex** | `~/.agents/skills/` 或 `~/.codex/skills/` | `.agents/skills/` |
| **WorkBuddy** | `~/.workbuddy/skills/` | `.workbuddy/skills/` |
| **CodeBuddy** | `~/.codebuddy/skills/` | `.codebuddy/skills/` |
| **ZCode** | `~/.agents/skills/` 或 `~/.zcode/skills/` | `.agents/skills/` |

---

## 零依赖离线检查与图谱脚本（`okf_check.py`）

当本机安装了 **`okf-memory`**（`okf` / `okf-memory` CLI）时，所有 Skill 会自动优先调用；未安装时则自动降级使用内置的纯 Python 3 标准库脚本 `skills/okf/scripts/okf_check.py`（无需安装任何第三方依赖）：

```bash
# 1. 10ms 一键初始化最小 OKF 骨架（预设：project | memory | company）
python3 skills/okf/scripts/okf_check.py init ./agent_brain --preset memory

# 2. 单轮打包加载目标节点 + 1 跳双链依赖（加 --outline 输出精简大纲省 Token）
python3 skills/okf/scripts/okf_check.py context ./agent_brain index --hops 1 --max-lines 300 --outline

# 3. 纯标准库 BM25F 本地检索（支持 id/title/aliases/code_refs/tags/正文、deprecated 降权与 --for-path）
python3 skills/okf/scripts/okf_check.py search ./agent_brain "preferences" --outline
python3 skills/okf/scripts/okf_check.py search ./agent_brain --for-path src/auth/jwt.py

# 4. 巡检 OKF 仓库健康度与安全卫生（v0.3 生命周期 + 双链 + 可选 --security 扫描）
python3 skills/okf/scripts/okf_check.py lint ./agent_brain --stale-days 90 --security

# 5. 导出 2D/3D 前端标准 Graph JSON（兼容 okf-graph / ECharts / D3）
python3 skills/okf/scripts/okf_check.py graph ./agent_brain --format json -o graph.json

# 6. 导出 Mermaid 流程图用于文档或聊天快速预览
python3 skills/okf/scripts/okf_check.py graph ./agent_brain --format mermaid

# 7. N 跳反向链接影响范围分析（修改表结构/指标/接口前查下游依赖）
python3 skills/okf/scripts/okf_check.py impact ./agent_brain analytics/tables/customers --hops 2

# 8. 导出机器可读的 CLI 契约与退出码说明（供 Agent 自主发现能力）
python3 skills/okf/scripts/okf_check.py schema --json
```

---

## 多宿主插件清单（Plugin Manifests）

除 `npx skills` 与 `./install.sh` 外，本仓库已内置标准插件与市场清单（`plugin.json`、`.claude-plugin/plugin.json`、`.claude-plugin/marketplace.json`、`.codex-plugin/plugin.json`），支持 Antigravity、Claude Code、Codex 及第三方 Skill 聚合市场直接发现与安装全部 5 个技能。

---

## 运行测试

```bash
python3 -m unittest discover -s tests -v
```

## OKF 开源生态

- **`okf-skill`**（本仓库）—— 零依赖、跨平台的 Agent Skills、纯标准库 BM25F 离线工具与 `/斜杠命令`
- **`okf-memory`** —— 自包含 OKF 核心引擎与多 Agent 记忆中间件（`okf` / `okf-memory` CLI、内存 BM25F、`code_refs`、MCP Server、`anydoc` 文档摄入）
- **`okf-graph`** —— 纯前端 2D/3D 交互式知识图谱工作台（Vue 3 + TypeScript + 纯 HTML5 Canvas 2D/3D）
- **`okf-harness`** —— 混合知识与上下文编排引擎（组装 OKF、PageIndex、RAG 与多模态检索）

## 参考链接

- [Open Knowledge Format (OKF) 官方规范](https://github.com/open-knowledge-format/open-knowledge-format) — Google Cloud 推出的供应商中立开放知识格式规范
- [超越 RAG：谷歌 OKF 详解（DeepNoMind）](https://www.deepnomind.com/blog/%E8%B6%85%E8%B6%8A%20RAG%EF%BC%9A%E8%B0%B7%E6%AD%8C%20OKF%20%E8%AF%A6%E8%A7%A3) — 谷歌 OKF 确定性导航与传统 RAG 对比的深度技术解读
- [PageIndex（VectifyAI）](https://github.com/VectifyAI/PageIndex) — 无向量、基于推理的层级树索引 RAG 框架（与 OKF 互补，擅长长篇静态专业文档精读）
- [Agent Skills 开放标准（`agentskills.io`）](https://agentskills.io) — 跨平台 AI Agent Skill 规范

## 开源协议

MIT
