# okf-skill

[English](./README.md) | **中文**

> **零依赖的 OKF（Open Knowledge Format）Agent Skills 集合** —— 提供确定性的 `index.md` 递进导航、显式 `[[双链]]` 展开、分级记忆写入、离线健康巡检以及 2D/3D 知识图谱导出。

完全遵循开放的 [Agent Skills (`agentskills.io`)](https://agentskills.io) 标准，支持通过 `/斜杠命令` 在 **Claude Code、Codex、Antigravity、WorkBuddy、CodeBuddy、ZCode** 中开箱即用。

---

## 内置斜杠命令（Slash Commands）

| 命令 | Skill 目录 | 核心用途 |
| :--- | :--- | :--- |
| **`/okf`** | `skills/okf` | 核心 OKF 导航协议（`index.md` → 概念文件 → 1–2 跳 `[[双链]]`）与分级写入规范 |
| **`/okf-init`** | `skills/okf-init` | 5 分钟最小骨架初始化（支持 `project` / `memory` / `company` 三套预设，不搞全量暴力转换） |
| **`/okf-update`** | `skills/okf-update` | 查重优先的增量概念更新、`journals/` 情景日志记录，以及日志到概念的记忆蒸馏（GC） |
| **`/okf-lint`** | `skills/okf-lint` | 知识库健康巡检（缺失 `type`、死链、短名歧义、孤岛文件、超 200 行、过期时间戳） |
| **`/okf-graph`** | `skills/okf-graph` | 导出 2D/3D 前端标准 Graph JSON（ECharts / D3 / `3d-force-graph`）、Mermaid 预览与 N 跳影响范围分析 |

---

## 快速安装

### 方式一：`npx skills`（推荐，需 Node >= 20）

> 需要 **Node.js >= 20**（若本机为 Node 18 或希望零 Node 依赖，直接使用方式二 `./install.sh`）。

```bash
# 全局安装全部 OKF Skills
npx skills add choococo/okf-skill --global

# 按指定 Agent 安装（例如 Claude Code 或 Codex）
npx skills add choococo/okf-skill --agent claude-code
npx skills add choococo/okf-skill --agent codex
```

### 方式二：使用自带多平台安装脚本（`install.sh`）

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

# 2. 单轮打包加载目标节点 + 1 跳 [[双链]] 依赖（编程 Agent 提速核心命令）
python3 skills/okf/scripts/okf_check.py context ./agent_brain index --hops 1 --max-lines 300

# 3. 毫秒级本地检索（支持 id / title / aliases / code_refs / tags / 正文，以及 --for-path）
python3 skills/okf/scripts/okf_check.py search ./agent_brain "preferences"
python3 skills/okf/scripts/okf_check.py search ./agent_brain --for-path src/auth/jwt.py

# 4. 巡检 OKF 仓库健康度（支持 --json 接入 CI）
python3 skills/okf/scripts/okf_check.py lint ./agent_brain --stale-days 90

# 5. 导出 2D/3D 前端标准 Graph JSON（兼容 ECharts / D3 / 3d-force-graph / Three.js）
python3 skills/okf/scripts/okf_check.py graph ./agent_brain --format json -o graph.json

# 6. 导出 Mermaid 流程图用于文档或聊天快速预览
python3 skills/okf/scripts/okf_check.py graph ./agent_brain --format mermaid

# 7. N 跳反向链接影响范围分析（修改表结构/指标/接口前查下游依赖）
python3 skills/okf/scripts/okf_check.py impact ./agent_brain analytics/tables/customers --hops 2
```

---

## 运行测试

```bash
python3 -m unittest discover -s tests -v
```

## OKF 开源生态

- **`okf-skill`**（本仓库）—— 零依赖、跨平台的 Agent Skills 与 `/斜杠命令`
- **`okf-memory`** —— 自包含 OKF 核心引擎与多 Agent 记忆中间件（`okf` / `okf-memory` CLI、内存 BM25F、`code_refs`、MCP Server、`anydoc` 文档摄入）
- **`okf-graph`** —— 纯前端 2D/3D 交互式知识图谱工作台（Vue 3 + TypeScript + Three.js）
- **`okf-harness`** —— 混合知识与上下文编排引擎（组装 OKF、PageIndex、RAG 与多模态检索）

## 参考链接

- [Open Knowledge Format (OKF) 官方规范](https://github.com/open-knowledge-format/open-knowledge-format) — Google Cloud 推出的供应商中立开放知识格式规范
- [超越 RAG：谷歌 OKF 详解（DeepNoMind）](https://www.deepnomind.com/blog/%E8%B6%85%E8%B6%8A%20RAG%EF%BC%9A%E8%B0%B7%E6%AD%8C%20OKF%20%E8%AF%A6%E8%A7%A3) — 谷歌 OKF 确定性导航与传统 RAG 对比的深度技术解读
- [PageIndex（VectifyAI）](https://github.com/VectifyAI/PageIndex) — 无向量、基于推理的层级树索引 RAG 框架（与 OKF 互补，擅长长篇静态专业文档精读）
- [Agent Skills 开放标准（`agentskills.io`）](https://agentskills.io) — 跨平台 AI Agent Skill 规范

## 开源协议

MIT
