<p align="center">
  <img alt="Agent Plugins 1.0" src="https://img.shields.io/badge/Agent%20Plugins-1.0-2f6feb">
  <img alt="version 0.0.5" src="https://img.shields.io/badge/version-0.0.5-3fb950">
  <img alt="3 skills" src="https://img.shields.io/badge/skills-3-8957e5">
</p>

<h1 align="center">Syntacis</h1>

<p align="center"><a href="README.md">English</a> | 简体中文</p>

按 Agent Plugins 1.0 布局组织的笔记与项目结构整理插件。当前包含 OrdiNotarum、TexturaNexus 与 NovaCodium 三个技能：前两者以 Git 子模块方式纳入，保留独立仓库与完整历史；NovaCodium 直接置于本仓库的 `skills/` 目录。

## 组件

### 技能

| 技能 | 用途 | 入口 |
|---|---|---|
| OrdiNotarum | 通用笔记整理：提取、去噪、规范化、合并、导出 | `skills/ordinotarum/SKILL.md` |
| TexturaNexus | 项目结构整理：PARA 结构检查、聚类分类、AI 长文本压缩、图片引用格式化、文件追踪 | `skills/texturanexus/SKILL.md` |
| NovaCodium | 笔记内容加工：略写与缩写补充完善、笔记逻辑调整 | `skills/novacodium/SKILL.md` |

## 目录

```text
Syntacis/
├── plugin.json
├── .gitmodules
├── skills/
│   ├── ordinotarum/          # Git 子模块
│   │   ├── SKILL.md
│   │   ├── references/
│   │   ├── scripts/
│   │   └── local/            # 已忽略
│   ├── texturanexus/         # Git 子模块
│   │   ├── SKILL.md
│   │   ├── references/
│   │   └── local/            # 已忽略
│   └── novacodium/           # 本仓库目录
│       ├── SKILL.md
│       └── references/
├── README.md
├── README.zh-CN.md
├── CHANGELOG.md
└── .gitignore
```

## 使用

- 克隆父仓库：`git clone --recurse-submodules https://github.com/ursa-minor-alkaid/Syntacis.git`
- 已克隆的父仓库：`git submodule update --init --recursive`
- 客户端加载：读取根目录的 `plugin.json`，扫描 `skills/` 的直接子目录，把含 `SKILL.md` 的目录视为技能。
- 更新子模块：在 `skills/<skill>` 内提交并推送后，回到本仓库执行 `git add skills/<skill>` 并提交，更新 gitlink。
- 分发：GitHub 自动生成的源码归档不含子模块内容，发布包需在已初始化子模块的工作区中打包。

## 依赖

- `extract_pdf_pptx.py`：PyMuPDF、python-pptx
- `extract_docx.py`：python-docx
- `md2pdf.py`：markdown-it-py、Markdown Preview Enhanced 扩展、Chrome 或 Edge
- `md2docx.py`：python-docx、markdown-it-py
- `mineru_api.py`：仅标准库；需要环境变量 `MINERU_API_TOKEN`
- TexturaNexus：无额外运行时依赖。
- NovaCodium：无额外运行时依赖。
