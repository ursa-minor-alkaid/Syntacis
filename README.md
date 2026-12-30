<h1 align="center">Syntacis</h1>

<p align="center">
  <img alt="Agent Plugins 1.0" src="https://img.shields.io/badge/Agent%20Plugins-1.0-2f6feb">
  <img alt="version 2.7.0" src="https://img.shields.io/badge/version-2.7.0-3fb950">
  <img alt="5 skills" src="https://img.shields.io/badge/skills-5-8957e5">
  <a href="https://github.com/the-shop/mitnc/blob/main/LICENSE"><img alt="License: MITNC-1.0" src="https://img.shields.io/badge/License-MITNC--1.0-red.svg"></a>
</p>

<p align="center">English | <a href="docs/README.zh-CN.md">简体中文</a> | <a href="docs/README.fr.md">Français</a></p>

A note and project-structure plugin organized around the Agent Plugins 1.0 layout. Five skills are included: OrdiNotarum as a Git submodule (keeping its own repository and full history), and TexturaNexus, MachinaNotarum, NovumVolume and RationisVolume tracked directly in this repository.

<p align="center"><img src="docs/assets/syntacis-overview-en.svg" alt="Syntacis at a Glance: Skills, Modules and Commands" width="960"></p>

Project rationale and maintenance notes (Chinese): [项目思想](docs/项目思想.md) · [接口配置](docs/接口配置.md)

## Components

### Skills

| Skill | Purpose | Entry point |
|---|---|---|
| OrdiNotarum | General note organization: extraction, denoising, standardization, export, Bilibili and YouTube audio/video download, and Tongyi Tingwu transcription | `skills/OrdiNotarum/SKILL.md` |
| NovumVolume | Existing-note augmentation: merge child notes into established notes, generate image descriptions, automatically search and insert illustrations by content, and fill in abbreviated or under-explained content by web search | `skills/NovumVolume/SKILL.md` |
| TexturaNexus | Project structure: PARA-based structure checks, clustering, image reference formatting, file tracking | `skills/TexturaNexus/SKILL.md` |
| MachinaNotarum | Course-note atomization and clustering: structure-aware chunking, concurrent core-entity extraction, per-lecture Markdown entity lists, cross-lecture synonym merging, topic clustering, and local self-checks | `skills/MachinaNotarum/SKILL.md` |
| RationisVolume | Readability and comprehension work: structural rewrite, detail pruning and filler removal for human notes, tiered semantic compression for large AI-generated Markdown, lossless layout restructuring, H3-chunked order refinement that reorders content inside each `###` section with light transitions while keeping the H1/H2 structure, and standalone logic review of one note that finds logical gaps, checks whole-note and H2-H4 heading order, proposes a new order with old/new numbering, and presents the reordered note as a clear, easy-to-follow, detailed narrative | `skills/RationisVolume/SKILL.md` |

### Commands

| Command | Purpose | Definition |
|---|---|---|
| `/NoteTrans` | Translate a note in place and annotate proper nouns | `commands/NoteTrans.md` |
| `/NoteWritten` | Rewrite a note in written, concise language without changing content | `commands/NoteWritten.md` |
| `/NoteExplain` | Explain a note in plain, detailed language for readers who struggle with attention and reading | `commands/NoteExplain.md` |

## Workflow

<p align="center"><img src="docs/assets/syntacis-workflow-en.svg" alt="Syntacis three-phase workflow overview: skills, modules, slash commands and human review" width="960"></p>

Five skills, three slash commands and human review cooperate across three phases: Phase 1 preprocesses folders, images, media and the text pipeline, and after manual image deletion runs the optional `illustrate` node to search and insert illustrations by content (two per point), after which `imgformat` unifies their format; Phase 2 enriches content, merges and prunes, improves readability and refines order inside `###` blocks; Phase 3 builds `compiled` and `clusters` in `machina` and runs a standalone `logic` review that finds gaps, checks heading order, maps old and new numbering, and narrates the note; `logic` reads the note by default and references `machina` outputs only when the user asks, and its result together with the readability result feeds human logic review, after which `/NoteExplain` can explain the reviewed note in plain language. `media`, `written`, `squeeze` and `enrich` are optional dashed nodes that can be included or skipped, and `illustrate` is a standalone optional node.

## Layout

```text
Syntacis/
├── plugin.json
├── .gitmodules
├── LICENSE                  # MIT + NO CLAUDE License (MITNC-1.0)
├── commands/                # slash commands
├── scripts/                 # repo-level tools: package.py (build release zip)
├── .github/workflows/       # GitHub Actions: release.yml (build and publish on push)
├── skills/
│   ├── OrdiNotarum/          # Git submodule
│   │   ├── SKILL.md
│   │   ├── references/
│   │   ├── scripts/          # fetch_media.py · tingwu_transcribe.js
│   │   └── local/            # ignored
│   ├── NovumVolume/          # tracked directly
│   │   ├── SKILL.md
│   │   ├── references/
│   │   ├── scripts/          # depict_images.py · illustrate_images.py
│   │   └── assets/
│   ├── TexturaNexus/         # tracked directly
│   │   ├── SKILL.md
│   │   ├── references/
│   │   ├── scripts/
│   │   └── local/            # ignored
│   ├── MachinaNotarum/       # tracked directly
│   │   ├── SKILL.md
│   │   ├── scripts/          # chunk_notes.py · atomize.py · cluster_atoms.py
│   │   ├── references/       # MachinaNotarum-atomize.md · MachinaNotarum-cluster.md
│   │   └── assets/           # chunk.example.toml · atomize.example.toml · cluster.example.toml
│   └── RationisVolume/       # tracked directly
│       ├── SKILL.md
│       ├── scripts/          # refine_notes.py
│       ├── references/
│       │   ├── down/         # RationisVolume-compress.md · RationisVolume-squeeze.md
│       │   └── flat/         # RationisVolume-readable.md · RationisVolume-logic.md · RationisVolume-refine.md
│       └── assets/           # refine.example.toml
├── shared/                   # internal shared specs (not skills, not user-invocable)
│   ├── overview/
│   │   ├── overview.md       # core idea, workflow and quick intro for AI
│   │   └── syntacis-workflow.svg # three-phase workflow overview figure
│   ├── fileops/
│   │   ├── fileops.md        # new/overwrite rules
│   │   ├── backup.md         # backup/restore (only compress, squeeze, refine)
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
│   └── assets/               # README figures
├── README.md
└── .gitignore
```

## Usage

- Clone with submodules: `git clone --recurse-submodules https://github.com/ursa-minor-alkaid/Syntacis.git`
- Existing clone: `git submodule update --init --recursive`
- Client loading: read `plugin.json` at the root, scan direct subdirectories of `skills/`, and treat every directory containing `SKILL.md` as a skill.
- Updating the submodule: commit and push inside `skills/OrdiNotarum`, then run `git add skills/OrdiNotarum` in this repository and commit the updated gitlink. `skills/TexturaNexus`, `skills/NovumVolume`, `skills/MachinaNotarum` and `skills/RationisVolume` are edited and committed directly in this repository.
- Distribution: GitHub source archives do not include submodule contents, so build release packages from a worktree with initialized submodules; the archive keeps the Agent Plugins 1.0 layout at its root and is adapted for Z Code, Kimi Code, TRAE, Qoder, Cursor, Codex/ChatGPT, Antigravity and CodeBuddy. The plugin does not support Claude and ships no Claude Code manifest. Pushing a commit that changes `plugin.json` runs `.github/workflows/release.yml`, which builds `syntacis-<version>.zip` and uploads it to the GitHub Release tagged `v<version>` (an existing asset is replaced).

## Dependencies

- `extract_pdf_pptx.py`: PyMuPDF, python-pptx
- `extract_docx.py`: python-docx
- `md2pdf.py`: markdown-it-py, Markdown Preview Enhanced extension, Chrome or Edge
- `md2docx.py`: python-docx, markdown-it-py
- `mineru_api.py`: standard library only; requires the `MINERU_API_TOKEN` environment variable
- `fetch_media.py`: yt-dlp, ffmpeg
- `tingwu_transcribe.js`: Node.js, playwright
- TexturaNexus: no additional runtime dependencies.
- NovumVolume: Python 3.11+, `openai`; requires an API-key environment variable (default `OPENAI_API_KEY`, per `api_key_env` in `depict.toml`); `illustrate_images.py` uses the standard library only and needs no API key.
- MachinaNotarum: Python 3.11+, `pydantic`, `openai`; requires an API-key environment variable (default `OPENAI_API_KEY`, per `api_key_env` in `atomize.toml` and `cluster.toml`).
- RationisVolume: Python 3.11+, `openai`; requires an API-key environment variable (default `DEEPSEEK_API_KEY`, per `api_key_env` in `refine.toml`).

## License

This repository is licensed under [MIT + NO CLAUDE License (MITNC-1.0)](https://github.com/the-shop/mitnc/blob/main/LICENSE). It is a source-available license derived from MIT: it grants MIT-style permissions to everyone except Anthropic, PBC and the excluded parties defined in `LICENSE`. See [LICENSE](LICENSE) for the full text.
