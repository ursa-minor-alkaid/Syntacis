<p align="center">
  <img alt="Agent Plugins 1.0" src="https://img.shields.io/badge/Agent%20Plugins-1.0-2f6feb">
  <img alt="version 0.0.1" src="https://img.shields.io/badge/version-0.0.1-3fb950">
  <img alt="1 skill" src="https://img.shields.io/badge/skills-1-8957e5">
</p>

<h1 align="center">Syntacis</h1>

<p align="center"><a href="README.md">English</a> | 简体中文</p>

按 Agent Plugins 1.0 布局组织的笔记整理插件。当前包含一个技能 OrdiNotarum，以 Git 子模块方式纳入，保留独立仓库与完整历史。

## 组件

### 技能

| 技能 | 用途 | 入口 |
|---|---|---|
| OrdiNotarum | 通用笔记整理：提取、去噪、规范化、合并、补充、导出 | `skills/ordinotarum/SKILL.md` |

## 目录

```text
Syntacis/
├── plugin.json
├── .gitmodules
├── skills/
│   └── ordinotarum/          # Git 子模块
│       ├── SKILL.md
│       ├── references/
│       ├── scripts/
│       └── local/            # 已忽略
├── README.md
├── README.zh-CN.md
├── CHANGELOG.md
└── .gitignore
```

## 使用

- 克隆父仓库：`git clone --recurse-submodules https://github.com/ursa-minor-alkaid/Syntacis.git`
- 已克隆的父仓库：`git submodule update --init --recursive`
- 客户端加载：读取根目录的 `plugin.json`，扫描 `skills/` 的直接子目录，把含 `SKILL.md` 的目录视为技能。
- 更新子模块：在 `skills/ordinotarum` 内提交并推送后，回到本仓库执行 `git add skills/ordinotarum` 并提交，更新 gitlink。
- 分发：GitHub 自动生成的源码归档不含子模块内容，发布包需在已初始化子模块的工作区中打包。

## 依赖

- `extract_pdf_pptx.py`：PyMuPDF、python-pptx
- `extract_docx.py`：python-docx
- `md2pdf.py`：markdown-it-py、Markdown Preview Enhanced 扩展、Chrome 或 Edge
- `md2docx.py`：python-docx、markdown-it-py
- `mineru_api.py`：仅标准库；需要环境变量 `MINERU_API_TOKEN`

文件夹结构与文件归类的整理由 Notewright 插件中的 TexturaNexus（`textura-nexus`）承担，本插件不包含。
