<p align="center">
  <img alt="Agent Plugins 1.0" src="https://img.shields.io/badge/Agent%20Plugins-1.0-2f6feb">
  <img alt="version 0.0.5" src="https://img.shields.io/badge/version-0.0.5-3fb950">
  <img alt="3 skills" src="https://img.shields.io/badge/skills-3-8957e5">
</p>

<h1 align="center">Syntacis</h1>

<p align="center">English | <a href="README.zh-CN.md">简体中文</a></p>

A note and project-structure plugin organized around the Agent Plugins 1.0 layout. Three skills are included: OrdiNotarum and TexturaNexus as Git submodules so each keeps its own repository and full history, and NovaCodium directly in this repository's `skills/` directory.

## Components

### Skills

| Skill | Purpose | Entry point |
|---|---|---|
| OrdiNotarum | General note organization: extraction, denoising, standardization, merging, export | `skills/ordinotarum/SKILL.md` |
| TexturaNexus | Project structure: PARA-based structure checks, clustering, AI long-text compression, image reference formatting, file tracking | `skills/texturanexus/SKILL.md` |
| NovaCodium | Note content processing: abbreviation and elision enrichment, note logic adjustment | `skills/novacodium/SKILL.md` |

## Layout

```text
Syntacis/
├── plugin.json
├── .gitmodules
├── skills/
│   ├── ordinotarum/          # Git submodule
│   │   ├── SKILL.md
│   │   ├── references/
│   │   ├── scripts/
│   │   └── local/            # ignored
│   ├── texturanexus/         # Git submodule
│   │   ├── SKILL.md
│   │   ├── references/
│   │   └── local/            # ignored
│   └── novacodium/           # in-repo directory
│       ├── SKILL.md
│       └── references/
├── README.md
├── README.zh-CN.md
├── CHANGELOG.md
└── .gitignore
```

## Usage

- Clone with submodules: `git clone --recurse-submodules https://github.com/ursa-minor-alkaid/Syntacis.git`
- Existing clone: `git submodule update --init --recursive`
- Client loading: read `plugin.json` at the root, scan direct subdirectories of `skills/`, and treat every directory containing `SKILL.md` as a skill.
- Updating a submodule: commit and push inside `skills/<skill>`, then run `git add skills/<skill>` in this repository and commit the updated gitlink.
- Distribution: GitHub source archives do not include submodule contents. Build release packages from a worktree with initialized submodules.

## Dependencies

- `extract_pdf_pptx.py`: PyMuPDF, python-pptx
- `extract_docx.py`: python-docx
- `md2pdf.py`: markdown-it-py, Markdown Preview Enhanced extension, Chrome or Edge
- `md2docx.py`: python-docx, markdown-it-py
- `mineru_api.py`: standard library only; requires the `MINERU_API_TOKEN` environment variable
- TexturaNexus: no additional runtime dependencies.
- NovaCodium: no additional runtime dependencies.
