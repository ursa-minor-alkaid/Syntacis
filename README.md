<p align="center">
  <img alt="Agent Plugins 1.0" src="https://img.shields.io/badge/Agent%20Plugins-1.0-2f6feb">
  <img alt="version 0.0.1" src="https://img.shields.io/badge/version-0.0.1-3fb950">
  <img alt="1 skill" src="https://img.shields.io/badge/skills-1-8957e5">
</p>

<h1 align="center">Syntacis</h1>

<p align="center">English | <a href="README.zh-CN.md">简体中文</a></p>

A note-organization plugin organized around the Agent Plugins 1.0 layout. One skill, OrdiNotarum, is included as a Git submodule so it keeps its own repository and full history.

## Components

### Skills

| Skill | Purpose | Entry point |
|---|---|---|
| OrdiNotarum | General note organization: extraction, denoising, standardization, merging, enrichment, export | `skills/ordinotarum/SKILL.md` |

## Layout

```text
Syntacis/
├── plugin.json
├── .gitmodules
├── skills/
│   └── ordinotarum/          # Git submodule
│       ├── SKILL.md
│       ├── references/
│       ├── scripts/
│       └── local/            # ignored
├── README.md
├── README.zh-CN.md
├── CHANGELOG.md
└── .gitignore
```

## Usage

- Clone with submodules: `git clone --recurse-submodules https://github.com/ursa-minor-alkaid/Syntacis.git`
- Existing clone: `git submodule update --init --recursive`
- Client loading: read `plugin.json` at the root, scan direct subdirectories of `skills/`, and treat every directory containing `SKILL.md` as a skill.
- Updating the submodule: commit and push inside `skills/ordinotarum`, then run `git add skills/ordinotarum` in this repository and commit the updated gitlink.
- Distribution: GitHub source archives do not include submodule contents. Build release packages from a worktree with initialized submodules.

## Dependencies

- `extract_pdf_pptx.py`: PyMuPDF, python-pptx
- `extract_docx.py`: python-docx
- `md2pdf.py`: markdown-it-py, Markdown Preview Enhanced extension, Chrome or Edge
- `md2docx.py`: python-docx, markdown-it-py
- `mineru_api.py`: standard library only; requires the `MINERU_API_TOKEN` environment variable

TexturaNexus (`textura-nexus`) and other note skills belong to the Notewright plugin and are not included here.
