<h1 align="center">Syntacis</h1>

<p align="center">
  <img alt="Agent Plugins 1.0" src="https://img.shields.io/badge/Agent%20Plugins-1.0-2f6feb">
  <img alt="version 0.2.0" src="https://img.shields.io/badge/version-0.2.0-3fb950">
  <img alt="4 skills" src="https://img.shields.io/badge/skills-4-8957e5">
</p>

<p align="center"><a href="../README.md">English</a> | <a href="README.zh-CN.md">简体中文</a> | Français</p>

Extension de notes et d'organisation de structure de projet, construite autour de la disposition Agent Plugins 1.0. Elle réunit quatre compétences : OrdiNotarum en tant que sous-module Git, conservant son propre dépôt et son historique complet, tandis que NovumVolume, TexturaNexus et MachinaNotarum sont suivies directement dans ce dépôt.

<p align="center"><img src="assets/syntacis-overview-en.svg" alt="Syntacis at a Glance: Skills, Modules, Commands and Data Flow" width="960"></p>

## Composants

### Compétences

| Compétence | Rôle | Point d'entrée |
|---|---|---|
| OrdiNotarum | Organisation générale des notes : extraction, débruitage, normalisation, export | `skills/ordinotarum/SKILL.md` |
| NovumVolume | Enrichissement de notes existantes : fusion de notes enfants dans une note mère, génération de descriptions d'images, complétion des contenus abrégés par recherche web | `skills/novumvolume/SKILL.md` |
| TexturaNexus | Structure de projet : vérification de la structure PARA, regroupement par similarité, mise en forme des références d'images, suivi de fichiers | `skills/texturanexus/SKILL.md` |
| MachinaNotarum | Atomisation de notes de cours : découpage sensible à la structure, extraction concurrente de propositions à forte densité avec preuves textuelles, compilation Markdown ancrée, validation mécanique face au texte source et ré-extraction ciblée | `skills/machinanotarum/SKILL.md` |

### Commandes

| Commande | Rôle | Définition |
|---|---|---|
| `/NoteTrans` | Traduire une note sur place et annoter les noms propres | `commands/NoteTrans.md` |
| `/NoteWritten` | Réécrire une note dans une langue écrite et concise, sans modifier le contenu | `commands/NoteWritten.md` |
| `/NotePress` | Compression sémantique d'un Markdown volumineux produit par IA vers une version plus courte et vérifiable | `commands/NotePress.md` |

## Arborescence

```text
Syntacis/
├── plugin.json
├── .gitmodules
├── commands/                # commandes slash
├── skills/
│   ├── ordinotarum/          # sous-module Git
│   │   ├── SKILL.md
│   │   ├── references/
│   │   ├── scripts/
│   │   └── local/            # ignoré
│   ├── novumvolume/          # suivi directement
│   │   ├── SKILL.md
│   │   ├── references/
│   │   ├── scripts/
│   │   └── assets/
│   ├── texturanexus/         # suivi directement
│   │   ├── SKILL.md
│   │   ├── references/
│   │   ├── scripts/
│   │   └── local/            # ignoré
│   └── machinanotarum/       # suivi directement
│       ├── SKILL.md
│       ├── scripts/
│       ├── references/
│       └── assets/
├── docs/                    # documentation : traductions, journal, feuille de route, figures
│   ├── README.zh-CN.md
│   ├── README.fr.md
│   ├── CHANGELOG.md
│   ├── ROADMAP.md
│   └── assets/              # figures du README
├── README.md
└── .gitignore
```

## Utilisation

- Clonage avec les sous-modules : `git clone --recurse-submodules https://github.com/ursa-minor-alkaid/Syntacis.git`
- Dépôt déjà cloné : `git submodule update --init --recursive`
- Chargement par le client : lire `plugin.json` à la racine, parcourir les sous-répertoires directs de `skills/` et traiter tout répertoire contenant `SKILL.md` comme une compétence.
- Mise à jour du sous-module : valider et pousser dans `skills/ordinotarum`, puis exécuter `git add skills/ordinotarum` dans ce dépôt et valider le gitlink mis à jour ; `skills/novumvolume`, `skills/texturanexus` et `skills/machinanotarum` sont modifiées et validées directement dans ce dépôt.
- Distribution : les archives source générées par GitHub n'incluent pas le contenu des sous-modules. Les paquets de version doivent être construits depuis une copie de travail dont les sous-modules sont initialisés.

## Dépendances

- `extract_pdf_pptx.py` : PyMuPDF, python-pptx
- `extract_docx.py` : python-docx
- `md2pdf.py` : markdown-it-py, extension Markdown Preview Enhanced, Chrome ou Edge
- `md2docx.py` : python-docx, markdown-it-py
- `mineru_api.py` : bibliothèque standard uniquement ; nécessite la variable d'environnement `MINERU_API_TOKEN`
- TexturaNexus : aucune dépendance d'exécution supplémentaire.
- NovumVolume : Python 3.11+, `openai` ; nécessite une variable d'environnement pour la clé d'API (par défaut `OPENAI_API_KEY`, définie par `api_key_env` dans `depict.toml`).
- MachinaNotarum : Python 3.11+, `pydantic`, `openai` ; nécessite une variable d'environnement pour la clé d'API (par défaut `OPENAI_API_KEY`, définie par `api_key_env` dans `atomize.toml`).
