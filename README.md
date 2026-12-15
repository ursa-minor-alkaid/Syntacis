<h1 align="center">Syntacis</h1>

<p align="center">
  <img alt="Agent Plugins 1.0" src="https://img.shields.io/badge/Agent%20Plugins-1.0-2f6feb">
  <img alt="version 2.0.0" src="https://img.shields.io/badge/version-2.0.0-3fb950">
  <img alt="5 skills" src="https://img.shields.io/badge/skills-5-8957e5">
</p>

<p align="center">English | <a href="docs/README.zh-CN.md">简体中文</a> | <a href="docs/README.fr.md">Français</a></p>

A note and project-structure plugin organized around the Agent Plugins 1.0 layout. Five skills are included: OrdiNotarum as a Git submodule (keeping its own repository and full history), and TexturaNexus, MachinaNotarum, NovumVolume and RationisVolume tracked directly in this repository.

<p align="center"><img src="docs/assets/syntacis-overview-en.svg" alt="Syntacis at a Glance: Skills, Modules, Commands and Data Flow" width="960"></p>

Project rationale and maintenance notes (Chinese): [项目思想](docs/项目思想.md) · [开发指南](docs/开发指南.md) · [接口配置](docs/接口配置.md) · [决策记录](docs/决策记录.md)

## Components

### Skills

| Skill | Purpose | Entry point |
|---|---|---|
| OrdiNotarum | General note organization: extraction, denoising, standardization, export | `skills/ordinotarum/SKILL.md` |
| NovumVolume | Existing-note augmentation: merge child notes into established notes, generate image descriptions, and fill in abbreviated or under-explained content by web search | `skills/novumvolume/SKILL.md` |
| TexturaNexus | Project structure: PARA-based structure checks, clustering, image reference formatting, file tracking | `skills/texturanexus/SKILL.md` |
| MachinaNotarum | Course-note atomization and clustering: structure-aware chunking, concurrent core-entity extraction, per-lecture Markdown entity lists, cross-lecture synonym merging, topic clustering, and local self-checks | `skills/machinanotarum/SKILL.md` |
| RationisVolume | Readability and comprehension work: structural rewrite, detail pruning and filler removal for human notes, tiered semantic compression for large AI-generated Markdown, lossless layout restructuring, and evidence-based logic threads that locate logical gaps, suggest an explanation order, and optionally draw a node diagram | `skills/rationisvolume/SKILL.md` |

### Commands

| Command | Purpose | Definition |
|---|---|---|
| `/NoteTrans` | Translate a note in place and annotate proper nouns | `commands/NoteTrans.md` |
| `/NoteWritten` | Rewrite a note in written, concise language without changing content | `commands/NoteWritten.md` |

## Layout

```text
Syntacis/
├── plugin.json
├── .gitmodules
├── AGENTS.md                # collaboration constraints
├── commands/                # slash commands
├── skills/
│   ├── ordinotarum/          # Git submodule
│   │   ├── SKILL.md
│   │   ├── references/
│   │   ├── scripts/
│   │   └── local/            # ignored
│   ├── novumvolume/          # tracked directly
│   │   ├── SKILL.md
│   │   ├── references/
│   │   ├── scripts/
│   │   └── assets/
│   ├── texturanexus/         # tracked directly
│   │   ├── SKILL.md
│   │   ├── references/
│   │   ├── scripts/
│   │   └── local/            # ignored
│   ├── machinanotarum/       # tracked directly
│   │   ├── SKILL.md
│   │   ├── scripts/          # chunk_notes.py · atomize.py · cluster_atoms.py
│   │   ├── references/       # machinanotarum-atomize.md · machinanotarum-cluster.md
│   │   └── assets/           # chunk.example.toml · atomize.example.toml · cluster.example.toml
│   └── rationisvolume/       # tracked directly
│       ├── SKILL.md
│       └── references/
│           ├── down/         # rationisvolume-compress.md · rationisvolume-squeeze.md
│           └── flat/         # rationisvolume-readable.md · rationisvolume-logic.md
├── shared/                   # internal shared specs (not skills, not user-invocable)
│   ├── fileops/
│   │   ├── fileops.md        # new/overwrite rules
│   │   ├── backup.md         # backup/restore (only squeeze, compress)
│   │   └── divide&conquer.md # divide&conquer chunking (wash, standardize, enrich, readable)
│   └── twophase/
│       └── twophase.md       # report-then-execute flow (compress, squeeze, readable, dedupe add, structure, organize)
├── docs/                     # docs: translations, changelog, roadmap, guides, figures
│   ├── README.zh-CN.md
│   ├── README.fr.md
│   ├── CHANGELOG.md
│   ├── ROADMAP.md
│   ├── 项目思想.md
│   ├── 接口配置.md
│   ├── 开发指南.md
│   ├── 决策记录.md
│   └── assets/               # README figures
├── README.md
└── .gitignore
```

## Usage

- Clone with submodules: `git clone --recurse-submodules https://github.com/ursa-minor-alkaid/Syntacis.git`
- Existing clone: `git submodule update --init --recursive`
- Client loading: read `plugin.json` at the root, scan direct subdirectories of `skills/`, and treat every directory containing `SKILL.md` as a skill.
- Updating the submodule: commit and push inside `skills/ordinotarum`, then run `git add skills/ordinotarum` in this repository and commit the updated gitlink. `skills/texturanexus`, `skills/novumvolume`, `skills/machinanotarum` and `skills/rationisvolume` are edited and committed directly in this repository.
- Distribution: GitHub source archives do not include submodule contents. Build release packages from a worktree with initialized submodules; the archive keeps the Agent Plugins 1.0 layout at its root and adds client manifests for Claude Code, Qoder, Cursor, Codex/ChatGPT, Antigravity and CodeBuddy.

## Dependencies

- `extract_pdf_pptx.py`: PyMuPDF, python-pptx
- `extract_docx.py`: python-docx
- `md2pdf.py`: markdown-it-py, Markdown Preview Enhanced extension, Chrome or Edge
- `md2docx.py`: python-docx, markdown-it-py
- `mineru_api.py`: standard library only; requires the `MINERU_API_TOKEN` environment variable
- TexturaNexus: no additional runtime dependencies.
- NovumVolume: Python 3.11+, `openai`; requires an API-key environment variable (default `OPENAI_API_KEY`, per `api_key_env` in `depict.toml`).
- MachinaNotarum: Python 3.11+, `pydantic`, `openai`; requires an API-key environment variable (default `OPENAI_API_KEY`, per `api_key_env` in `atomize.toml` and `cluster.toml`).
- RationisVolume: no additional runtime dependencies.
