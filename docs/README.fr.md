<h1 align="center">Syntacis</h1>

<p align="center">
  <img alt="Agent Plugins 1.0" src="https://img.shields.io/badge/Agent%20Plugins-1.0-2f6feb">
  <img alt="version 2.7.0" src="https://img.shields.io/badge/version-2.7.0-3fb950">
  <img alt="5 skills" src="https://img.shields.io/badge/skills-5-8957e5">
  <a href="https://github.com/the-shop/mitnc/blob/main/LICENSE"><img alt="License: MITNC-1.0" src="https://img.shields.io/badge/License-MITNC--1.0-red.svg"></a>
</p>

<p align="center"><a href="../README.md">English</a> | <a href="README.zh-CN.md">简体中文</a> | Français</p>

Extension de notes et d'organisation de structure de projet, construite autour de la disposition Agent Plugins 1.0. Elle réunit cinq compétences : OrdiNotarum en tant que sous-module Git, conservant son propre dépôt et son historique complet, tandis que NovumVolume, TexturaNexus, MachinaNotarum et RationisVolume sont suivies directement dans ce dépôt.

<p align="center"><img src="assets/syntacis-overview-en.svg" alt="Syntacis at a Glance: Skills, Modules and Commands" width="960"></p>

Intention du projet et notes de maintenance (en chinois) : [项目思想](项目思想.md) · [接口配置](接口配置.md)

## Composants

### Compétences

| Compétence | Rôle | Point d'entrée |
|---|---|---|
| OrdiNotarum | Organisation générale des notes : extraction, débruitage, normalisation, export, téléchargement audio/vidéo depuis Bilibili et YouTube, transcription avec Tongyi Tingwu | `skills/OrdiNotarum/SKILL.md` |
| NovumVolume | Enrichissement de notes existantes : fusion de notes enfants dans une note mère, génération de descriptions d'images, recherche et insertion automatiques d'illustrations selon le contenu, complétion des contenus abrégés par recherche web | `skills/NovumVolume/SKILL.md` |
| TexturaNexus | Structure de projet : vérification de la structure PARA, regroupement par similarité, mise en forme des références d'images, suivi de fichiers | `skills/TexturaNexus/SKILL.md` |
| MachinaNotarum | Atomisation et regroupement de notes de cours : découpage sensible à la structure, extraction concurrente d'entités clés, une liste Markdown d'entités par séance, fusion des synonymes entre séances, regroupement thématique, autocontrôles locaux | `skills/MachinaNotarum/SKILL.md` |
| RationisVolume | Travail axé sur la lisibilité et la compréhension : réécriture structurelle, élagage des détails et suppression des formules creuses pour les notes humaines, compression sémantique par paliers pour les longs Markdown générés par IA, restructuration de mise en page sans perte, affinage de l'ordre par blocs de titre de niveau 3 qui réordonne le contenu dans chaque section `###` avec de légères transitions tout en conservant la structure des titres de niveau 1 et 2, et lecture logique autonome d'une note qui repère les lacunes logiques, vérifie l'ordre de l'ensemble et des titres de niveaux 2 à 4, propose un nouvel ordre avec correspondance des anciens et nouveaux numéros, puis présente la note réordonnée en un récit clair, accessible et détaillé | `skills/RationisVolume/SKILL.md` |

### Commandes

| Commande | Rôle | Définition |
|---|---|---|
| `/NoteTrans` | Traduire une note sur place et annoter les noms propres | `commands/NoteTrans.md` |
| `/NoteWritten` | Réécrire une note dans une langue écrite et concise, sans modifier le contenu | `commands/NoteWritten.md` |
| `/NoteExplain` | Expliquer une note en langage clair et détaillé, adapté aux lecteurs ayant des difficultés d’attention et de lecture | `commands/NoteExplain.md` |

## Flux de travail

<p align="center"><img src="assets/syntacis-workflow-en.svg" alt="Schéma du flux de travail Syntacis en trois phases : compétences, modules, commandes slash et relecture humaine" width="960"></p>

Cinq compétences, trois commandes slash et la relecture humaine coopèrent sur trois phases : la phase 1 prétraite les dossiers, les images, les médias et le pipeline de texte, puis après la suppression manuelle des images le nœud facultatif `illustrate` recherche et insère des illustrations selon le contenu (deux par point), avant que `imgformat` n'uniformise leur format ; la phase 2 enrichit le contenu, fusionne et élague, améliore la lisibilité et affine l’ordre à l’intérieur des blocs `###` ; la phase 3 agrège `compiled` et `clusters` dans `machina` et lance une lecture logique autonome par `logic`, qui repère les lacunes, vérifie l'ordre des titres, associe les anciens et nouveaux numéros et narre la note ; `logic` lit la note par défaut et ne consulte les productions de `machina` que si l'utilisateur le demande ; son résultat et celui de la lisibilité alimentent la relecture humaine, après quoi `/NoteExplain` peut expliquer la note relue en langage simple. `media`, `written`, `squeeze` et `enrich` sont des nœuds facultatifs en pointillés, à inclure ou à omettre ; `illustrate` est un nœud facultatif indépendant.

## Arborescence

```text
Syntacis/
├── plugin.json
├── .gitmodules
├── LICENSE                  # MIT + NO CLAUDE License (MITNC-1.0)
├── commands/                # commandes slash
├── scripts/                 # outils du dépôt : package.py (construire l'archive de version)
├── .github/workflows/       # GitHub Actions : release.yml (construire et publier sur push)
├── skills/
│   ├── OrdiNotarum/          # sous-module Git
│   │   ├── SKILL.md
│   │   ├── references/
│   │   ├── scripts/          # fetch_media.py · tingwu_transcribe.js
│   │   └── local/            # ignoré
│   ├── NovumVolume/          # suivi directement
│   │   ├── SKILL.md
│   │   ├── references/
│   │   ├── scripts/          # depict_images.py · illustrate_images.py
│   │   └── assets/
│   ├── TexturaNexus/         # suivi directement
│   │   ├── SKILL.md
│   │   ├── references/
│   │   ├── scripts/
│   │   └── local/            # ignoré
│   ├── MachinaNotarum/       # suivi directement
│   │   ├── SKILL.md
│   │   ├── scripts/          # chunk_notes.py · atomize.py · cluster_atoms.py
│   │   ├── references/       # MachinaNotarum-atomize.md · MachinaNotarum-cluster.md
│   │   └── assets/           # chunk.example.toml · atomize.example.toml · cluster.example.toml
│   └── RationisVolume/       # suivi directement
│       ├── SKILL.md
│       ├── scripts/          # refine_notes.py
│       ├── references/
│       │   ├── down/         # RationisVolume-compress.md · RationisVolume-squeeze.md
│       │   └── flat/         # RationisVolume-readable.md · RationisVolume-logic.md · RationisVolume-refine.md
│       └── assets/           # refine.example.toml
├── shared/                   # spécifications internes partagées (non-skill, non appelable seul)
│   ├── overview/
│   │   ├── overview.md       # idée directrice, flux de travail et présentation rapide pour l'IA
│   │   └── syntacis-workflow.svg # schéma de synthèse du flux de travail en trois phases
│   ├── fileops/
│   │   ├── fileops.md        # règles de création et d'écrasement
│   │   ├── backup.md         # sauvegarde/restauration (compress, squeeze, refine uniquement)
│   │   └── divide&conquer.md # découpage divide&conquer (wash, standardize, enrich, readable)
│   └── twophase/
│       └── twophase.md       # flux en deux phases : rapport puis exécution (compress, squeeze, readable, add dédupliqué, structure, organize)
├── docs/                    # documentation : traductions, journal, feuille de route, guides, figures
│   ├── README.zh-CN.md
│   ├── README.fr.md
│   ├── CHANGELOG.md
│   ├── ROADMAP.md
│   ├── 项目思想.md
│   ├── 接口配置.md
│   └── assets/              # figures du README
├── README.md
└── .gitignore
```

## Utilisation

- Clonage avec les sous-modules : `git clone --recurse-submodules https://github.com/ursa-minor-alkaid/Syntacis.git`
- Dépôt déjà cloné : `git submodule update --init --recursive`
- Chargement par le client : lire `plugin.json` à la racine, parcourir les sous-répertoires directs de `skills/` et traiter tout répertoire contenant `SKILL.md` comme une compétence.
- Mise à jour du sous-module : valider et pousser dans `skills/OrdiNotarum`, puis exécuter `git add skills/OrdiNotarum` dans ce dépôt et valider le gitlink mis à jour ; `skills/NovumVolume`, `skills/TexturaNexus`, `skills/MachinaNotarum` et `skills/RationisVolume` sont modifiées et validées directement dans ce dépôt.
- Distribution : les archives source générées par GitHub n'incluent pas le contenu des sous-modules ; les paquets de version doivent être construits depuis une copie de travail dont les sous-modules sont initialisés, et le paquet conserve la disposition Agent Plugins 1.0 à la racine de l'archive avec une adaptation pour Z Code, Kimi Code, TRAE, Qoder, Cursor, Codex/ChatGPT, Antigravity et CodeBuddy. L'extension n'est pas adaptée à Claude et ne fournit aucun manifeste Claude Code. Un push modifiant `plugin.json` déclenche `.github/workflows/release.yml`, qui construit `syntacis-<version>.zip` et le dépose dans la GitHub Release taguée `v<version>` (l'actif existant est remplacé).

## Dépendances

- `extract_pdf_pptx.py` : PyMuPDF, python-pptx
- `extract_docx.py` : python-docx
- `md2pdf.py` : markdown-it-py, extension Markdown Preview Enhanced, Chrome ou Edge
- `md2docx.py` : python-docx, markdown-it-py
- `mineru_api.py` : bibliothèque standard uniquement ; nécessite la variable d'environnement `MINERU_API_TOKEN`
- `fetch_media.py` : yt-dlp, ffmpeg
- `tingwu_transcribe.js` : Node.js, playwright
- TexturaNexus : aucune dépendance d'exécution supplémentaire.
- NovumVolume : Python 3.11+, `openai` ; nécessite une variable d'environnement pour la clé d'API (par défaut `OPENAI_API_KEY`, définie par `api_key_env` dans `depict.toml`) ; `illustrate_images.py` n'utilise que la bibliothèque standard et ne nécessite aucune clé.
- MachinaNotarum : Python 3.11+, `pydantic`, `openai` ; nécessite une variable d'environnement pour la clé d'API (par défaut `OPENAI_API_KEY`, définie par `api_key_env` dans `atomize.toml` et `cluster.toml`).
- RationisVolume : Python 3.11+, `openai` ; nécessite une variable d'environnement pour la clé d'API (par défaut `DEEPSEEK_API_KEY`, définie par `api_key_env` dans `refine.toml`).

## Licence

Ce dépôt est sous [MIT + NO CLAUDE License (MITNC-1.0)](https://github.com/the-shop/mitnc/blob/main/LICENSE). Cette licence source-available reprend les termes MIT en excluant Anthropic, PBC et les parties définies dans `LICENSE`. Le texte complet se trouve dans [LICENSE](../LICENSE).
