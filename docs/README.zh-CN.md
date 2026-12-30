<h1 align="center">Syntacis</h1>

<p align="center">
  <img alt="Agent Plugins 1.0" src="https://img.shields.io/badge/Agent%20Plugins-1.0-2f6feb">
  <img alt="version 2.7.0" src="https://img.shields.io/badge/version-2.7.0-3fb950">
  <img alt="5 skills" src="https://img.shields.io/badge/skills-5-8957e5">
  <a href="https://github.com/the-shop/mitnc/blob/main/LICENSE"><img alt="License: MITNC-1.0" src="https://img.shields.io/badge/License-MITNC--1.0-red.svg"></a>
</p>

<p align="center"><a href="../README.md">English</a> | 简体中文 | <a href="README.fr.md">Français</a></p>

按 Agent Plugins 1.0 布局组织的笔记与项目结构整理插件。当前包含 OrdiNotarum、NovumVolume、TexturaNexus、MachinaNotarum 与 RationisVolume 五个技能：OrdiNotarum 以 Git 子模块方式纳入，保留独立仓库与完整历史；NovumVolume、TexturaNexus、MachinaNotarum 与 RationisVolume 直接置于本仓库。

<p align="center"><img src="assets/syntacis-overview.svg" alt="Syntacis 插件总览：技能、模块与命令" width="960"></p>

项目主旨与维护说明：[项目思想](项目思想.md) · [接口配置](接口配置.md)

## 组件

### 技能

| 技能 | 用途 | 入口 |
|---|---|---|
| OrdiNotarum | 通用笔记整理：提取、去噪、规范化、导出、B 站与 YouTube 音视频下载、通义听悟转写 | `skills/OrdiNotarum/SKILL.md` |
| NovumVolume | 已有笔记增补：把子笔记合并进母笔记，为图片批量生成描述，按内容自动检索并插入配图，联网补充完善略写内容 | `skills/NovumVolume/SKILL.md` |
| TexturaNexus | 项目结构整理：PARA 结构检查、聚类分类、图片引用格式化、文件追踪 | `skills/TexturaNexus/SKILL.md` |
| MachinaNotarum | 课程笔记原子化与聚类：结构感知切块、并发抽取核心实体、每讲一份 Markdown 实体清单、跨讲同义归并、主题分簇、本地自检 | `skills/MachinaNotarum/SKILL.md` |
| RationisVolume | 笔记可读性整理与理解：重构人工笔记的标题骨架，按判据剪枝并清理无信息量空话，对 AI 生成的大量 Markdown 按档位做机械语义压缩，无损重构版面形态，按三级标题分块调整块内内容顺序并少量补充衔接且保留一、二级标题与章节结构，对单篇笔记做逻辑审读：指出逻辑缺口，检查全文与二至四级标题及点内顺序，按标题编号规则给出新顺序与新旧编号对应，并把调整后的全文讲成清晰、易懂、细致的叙事 | `skills/RationisVolume/SKILL.md` |

### 命令

| 命令 | 用途 | 定义 |
|---|---|---|
| `/NoteTrans` | 就地翻译笔记并标注专有名词 | `commands/NoteTrans.md` |
| `/NoteWritten` | 把笔记书面化，表述清晰简洁，不改内容 | `commands/NoteWritten.md` |
| `/NoteExplain` | 用通俗、细致的语言讲解笔记内容，照顾注意力与阅读困难 | `commands/NoteExplain.md` |

## 工作流

<p align="center"><img src="assets/syntacis-workflow.svg" alt="Syntacis 三阶段工作流总览：技能模块、斜杠命令与人工节点的协作关系" width="960"></p>

五个技能、三个斜杠命令与人工判断沿三个 phase 协作：Phase 1 完成目录、图片、音视频与文本管线预处理，人工删图后可由 `illustrate` 按内容检索并插入配图（每点两张），再经 `imgformat` 统一格式；Phase 2 做内容增补、合并剪枝、可读性提升与三级标题块内顺序精修；Phase 3 中，`machina` 汇聚 `compiled` 与 `clusters`，`logic` 默认读取笔记并给出逻辑缺口、顺序调整与叙事讲解，仅在用户指定时参考 `machina` 产物，其结果与可读性提升的结果一起汇入人工梳理逻辑，随后可按需用 `/NoteExplain` 通俗讲解。`media`、`written`、`squeeze`、`enrich` 是虚线可选小节点，可放入工作流或省略；`illustrate` 是独立可选节点，可按需调用。

## 目录

```text
Syntacis/
├── plugin.json
├── .gitmodules
├── LICENSE                  # MIT + NO CLAUDE License（MITNC-1.0）
├── commands/                # 斜杠命令
├── scripts/                 # 仓库级工具：package.py（构建发布包）
├── .github/workflows/       # GitHub Actions：release.yml（推送后打包并发布到 Release）
├── skills/
│   ├── OrdiNotarum/          # Git 子模块
│   │   ├── SKILL.md
│   │   ├── references/
│   │   ├── scripts/          # fetch_media.py · tingwu_transcribe.js
│   │   └── local/            # 已忽略
│   ├── NovumVolume/          # 直接跟踪
│   │   ├── SKILL.md
│   │   ├── references/
│   │   ├── scripts/          # depict_images.py · illustrate_images.py
│   │   └── assets/
│   ├── TexturaNexus/         # 直接跟踪
│   │   ├── SKILL.md
│   │   ├── references/
│   │   ├── scripts/
│   │   └── local/            # 已忽略
│   ├── MachinaNotarum/       # 直接跟踪
│   │   ├── SKILL.md
│   │   ├── scripts/          # chunk_notes.py · atomize.py · cluster_atoms.py
│   │   ├── references/       # MachinaNotarum-atomize.md · MachinaNotarum-cluster.md
│   │   └── assets/           # chunk.example.toml · atomize.example.toml · cluster.example.toml
│   └── RationisVolume/       # 直接跟踪
│       ├── SKILL.md
│       ├── scripts/          # refine_notes.py
│       ├── references/
│       │   ├── down/         # RationisVolume-compress.md · RationisVolume-squeeze.md
│       │   └── flat/         # RationisVolume-readable.md · RationisVolume-logic.md · RationisVolume-refine.md
│       └── assets/           # refine.example.toml
├── shared/                   # 内部共享规范（非技能，不可单独调用）
│   ├── overview/
│   │   ├── overview.md       # 核心思想与整体工作流（供 AI 快速了解与介绍）
│   │   └── syntacis-workflow.svg # 三阶段工作流总览图
│   ├── fileops/
│   │   ├── fileops.md        # 新建与覆盖写入规则
│   │   ├── backup.md         # 备份与还原（仅 compress、squeeze、refine）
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
│   └── assets/              # README 配图
├── README.md
└── .gitignore
```

## 使用

- 克隆父仓库：`git clone --recurse-submodules https://github.com/ursa-minor-alkaid/Syntacis.git`
- 已克隆的父仓库：`git submodule update --init --recursive`
- 客户端加载：读取根目录的 `plugin.json`，扫描 `skills/` 的直接子目录，把含 `SKILL.md` 的目录视为技能。
- 更新子模块：在 `skills/OrdiNotarum` 内提交并推送后，回到本仓库执行 `git add skills/OrdiNotarum` 并提交，更新 gitlink；`skills/NovumVolume`、`skills/TexturaNexus`、`skills/MachinaNotarum` 与 `skills/RationisVolume` 直接在本仓库内修改并提交。
- 分发：GitHub 自动生成的源码归档不含子模块内容，发布包需在已初始化子模块的工作区中打包；归档顶层保留 Agent Plugins 1.0 布局，适配 Z Code、Kimi Code、TRAE、Qoder、Cursor、Codex/ChatGPT、Antigravity 与 CodeBuddy。本插件不对 Claude 适配，也不提供 Claude Code 清单。推送改动 `plugin.json` 的提交会触发 `.github/workflows/release.yml`，构建 `syntacis-<version>.zip` 并上传到标签为 `v<version>` 的 GitHub Release（同名资产会覆盖）。

## 依赖

- `extract_pdf_pptx.py`：PyMuPDF、python-pptx
- `extract_docx.py`：python-docx
- `md2pdf.py`：markdown-it-py、Markdown Preview Enhanced 扩展、Chrome 或 Edge
- `md2docx.py`：python-docx、markdown-it-py
- `mineru_api.py`：仅标准库；需要环境变量 `MINERU_API_TOKEN`
- `fetch_media.py`：yt-dlp、ffmpeg
- `tingwu_transcribe.js`：Node.js、playwright
- TexturaNexus：无额外运行时依赖。
- NovumVolume：Python 3.11+、`openai`；需要密钥环境变量（默认 `OPENAI_API_KEY`，以 `depict.toml` 的 `api_key_env` 为准）；`illustrate_images.py` 仅标准库、无需密钥
- MachinaNotarum：Python 3.11+、`pydantic`、`openai`；需要密钥环境变量（默认 `OPENAI_API_KEY`，以 `atomize.toml` 与 `cluster.toml` 的 `api_key_env` 为准）
- RationisVolume：Python 3.11+、`openai`；需要密钥环境变量（默认 `DEEPSEEK_API_KEY`，以 `refine.toml` 的 `api_key_env` 为准）

## 协议

本仓库采用 [MIT + NO CLAUDE License（MITNC-1.0）](https://github.com/the-shop/mitnc/blob/main/LICENSE)。该协议为源码可用（source-available）协议，在 MIT 条款基础上排除 Anthropic, PBC 及 `LICENSE` 中定义的排除方，并非 OSI 开源协议。完整文本见 [LICENSE](../LICENSE)。
