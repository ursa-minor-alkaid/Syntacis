<h1 align="center">Syntacis</h1>

<p align="center">
  <img alt="Agent Plugins 1.0" src="https://img.shields.io/badge/Agent%20Plugins-1.0-2f6feb">
  <img alt="version 2.0.0" src="https://img.shields.io/badge/version-2.0.0-3fb950">
  <img alt="5 skills" src="https://img.shields.io/badge/skills-5-8957e5">
</p>

<p align="center"><a href="../README.md">English</a> | 简体中文 | <a href="README.fr.md">Français</a></p>

按 Agent Plugins 1.0 布局组织的笔记与项目结构整理插件。当前包含 OrdiNotarum、NovumVolume、TexturaNexus、MachinaNotarum 与 RationisVolume 五个技能：OrdiNotarum 以 Git 子模块方式纳入，保留独立仓库与完整历史；NovumVolume、TexturaNexus、MachinaNotarum 与 RationisVolume 直接置于本仓库。

<p align="center"><img src="assets/syntacis-overview.svg" alt="Syntacis 插件总览：技能、模块、命令与数据流" width="960"></p>

项目主旨与维护说明：[项目思想](项目思想.md) · [开发指南](开发指南.md) · [接口配置](接口配置.md) · [决策记录](决策记录.md)

## 组件

### 技能

| 技能 | 用途 | 入口 |
|---|---|---|
| OrdiNotarum | 通用笔记整理：提取、去噪、规范化、导出 | `skills/ordinotarum/SKILL.md` |
| NovumVolume | 已有笔记增补：把子笔记合并进母笔记，为图片批量生成描述，联网补充完善略写内容 | `skills/novumvolume/SKILL.md` |
| TexturaNexus | 项目结构整理：PARA 结构检查、聚类分类、图片引用格式化、文件追踪 | `skills/texturanexus/SKILL.md` |
| MachinaNotarum | 课程笔记原子化与聚类：结构感知切块、并发抽取核心实体、每讲一份 Markdown 实体清单、跨讲同义归并、主题分簇、本地自检 | `skills/machinanotarum/SKILL.md` |
| RationisVolume | 笔记可读性整理与理解：重构人工笔记的标题骨架，按判据剪枝并清理无信息量空话，对 AI 生成的大量 Markdown 按档位做机械语义压缩，无损重构版面形态，从单篇或多篇笔记整理有依据的逻辑线、定位逻辑断裂与待补内容、给出讲解顺序建议，并可选生成逻辑节点图 | `skills/rationisvolume/SKILL.md` |

### 命令

| 命令 | 用途 | 定义 |
|---|---|---|
| `/NoteTrans` | 就地翻译笔记并标注专有名词 | `commands/NoteTrans.md` |
| `/NoteWritten` | 把笔记书面化，表述清晰简洁，不改内容 | `commands/NoteWritten.md` |

## 目录

```text
Syntacis/
├── plugin.json
├── .gitmodules
├── AGENTS.md                # 协作约束
├── commands/                # 斜杠命令
├── skills/
│   ├── ordinotarum/          # Git 子模块
│   │   ├── SKILL.md
│   │   ├── references/
│   │   ├── scripts/
│   │   └── local/            # 已忽略
│   ├── novumvolume/          # 直接跟踪
│   │   ├── SKILL.md
│   │   ├── references/
│   │   ├── scripts/
│   │   └── assets/
│   ├── texturanexus/         # 直接跟踪
│   │   ├── SKILL.md
│   │   ├── references/
│   │   ├── scripts/
│   │   └── local/            # 已忽略
│   ├── machinanotarum/       # 直接跟踪
│   │   ├── SKILL.md
│   │   ├── scripts/          # chunk_notes.py · atomize.py · cluster_atoms.py
│   │   ├── references/       # machinanotarum-atomize.md · machinanotarum-cluster.md
│   │   └── assets/           # chunk.example.toml · atomize.example.toml · cluster.example.toml
│   └── rationisvolume/       # 直接跟踪
│       ├── SKILL.md
│       └── references/
│           ├── down/         # rationisvolume-compress.md · rationisvolume-squeeze.md
│           └── flat/         # rationisvolume-readable.md · rationisvolume-logic.md
├── shared/                   # 内部共享规范（非技能，不可单独调用）
│   ├── fileops/
│   │   ├── fileops.md        # 新建与覆盖写入规则
│   │   ├── backup.md         # 备份与还原（仅 squeeze、compress）
│   │   └── divide&conquer.md # divide&conquer 分块处理（wash、standardize、enrich、readable）
│   └── twophase/
│       └── twophase.md       # 两阶段流程（compress、squeeze、readable、去重add、structure、organize）
├── docs/                    # 文档：翻译版说明、更新日志、路线图、指南、配图
│   ├── README.zh-CN.md
│   ├── README.fr.md
│   ├── CHANGELOG.md
│   ├── ROADMAP.md
│   ├── 项目思想.md
│   ├── 接口配置.md
│   ├── 开发指南.md
│   ├── 决策记录.md
│   └── assets/              # README 配图
├── README.md
└── .gitignore
```

## 使用

- 克隆父仓库：`git clone --recurse-submodules https://github.com/ursa-minor-alkaid/Syntacis.git`
- 已克隆的父仓库：`git submodule update --init --recursive`
- 客户端加载：读取根目录的 `plugin.json`，扫描 `skills/` 的直接子目录，把含 `SKILL.md` 的目录视为技能。
- 更新子模块：在 `skills/ordinotarum` 内提交并推送后，回到本仓库执行 `git add skills/ordinotarum` 并提交，更新 gitlink；`skills/novumvolume`、`skills/texturanexus`、`skills/machinanotarum` 与 `skills/rationisvolume` 直接在本仓库内修改并提交。
- 分发：GitHub 自动生成的源码归档不含子模块内容，发布包需在已初始化子模块的工作区中打包；归档顶层保留 Agent Plugins 1.0 布局，并附带 Claude Code、Qoder、Cursor、Codex/ChatGPT、Antigravity 与 CodeBuddy 的客户端清单。

## 依赖

- `extract_pdf_pptx.py`：PyMuPDF、python-pptx
- `extract_docx.py`：python-docx
- `md2pdf.py`：markdown-it-py、Markdown Preview Enhanced 扩展、Chrome 或 Edge
- `md2docx.py`：python-docx、markdown-it-py
- `mineru_api.py`：仅标准库；需要环境变量 `MINERU_API_TOKEN`
- TexturaNexus：无额外运行时依赖。
- NovumVolume：Python 3.11+、`openai`；需要密钥环境变量（默认 `OPENAI_API_KEY`，以 `depict.toml` 的 `api_key_env` 为准）
- MachinaNotarum：Python 3.11+、`pydantic`、`openai`；需要密钥环境变量（默认 `OPENAI_API_KEY`，以 `atomize.toml` 与 `cluster.toml` 的 `api_key_env` 为准）
- RationisVolume：无额外运行时依赖。
