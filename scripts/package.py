#!/usr/bin/env python3
"""Build the unified Syntacis plugin package into local/exports/.

The archive root keeps the Agent Plugins 1.0 layout (plugin.json, skills/,
commands/) and adds client manifests for Z Code, Kimi Code, TRAE, Qoder,
Cursor, Codex/ChatGPT, Antigravity and CodeBuddy in one directory. The plugin
does not adapt to Claude and generates no .claude-plugin manifest. All
manifests share the same name, version, description, author and keywords.
Required shared files, including shared/overview/overview.md and
syntacis-workflow.svg, are added from the working tree even before Git tracks
them.

Commands in commands/ are loaded by Z Code, Kimi Code, Qoder, Cursor and
CodeBuddy; Codex/ChatGPT, Antigravity and TRAE CLI load skills/ only.

Run from the repository root (or any directory):
    python scripts/package.py
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parent.parent  # <root>/scripts -> <root>
OUT_DIR = ROOT / "local" / "exports"
SUBMODULES = ("skills/OrdiNotarum",)
DISPLAY_NAME = "Syntacis"
ANTIGRAVITY_SCHEMA = "https://antigravity.google/schemas/v1/plugin.json"

REQUIRED = {
    "plugin.json",
    "README.md",
    "commands/NoteTrans.md",
    "commands/NoteWritten.md",
    "shared/overview/overview.md",
    "shared/overview/syntacis-workflow.svg",
    "shared/fileops/fileops.md",
    "shared/fileops/backup.md",
    "shared/fileops/divide&conquer.md",
    "shared/twophase/twophase.md",
    "skills/OrdiNotarum/SKILL.md",
    "skills/NovumVolume/SKILL.md",
    "skills/TexturaNexus/SKILL.md",
    "skills/MachinaNotarum/SKILL.md",
    "skills/RationisVolume/SKILL.md",
}


def tracked_files(repo: Path) -> list[str]:
    """Return NUL-safe tracked paths from a Git repository."""
    if not repo.is_dir():
        raise SystemExit(
            f"缺少目录：{repo}。请先运行 git submodule update --init --recursive"
        )
    raw = subprocess.check_output(
        ["git", "-C", str(repo), "-c", "core.quotePath=false", "ls-files", "-z"],
        cwd=ROOT,
    )
    return [item for item in raw.decode("utf-8").split("\0") if item]


def common_manifest(meta: dict) -> dict:
    """Return the metadata shared by every generated client manifest."""
    return {
        "name": meta["name"],
        "version": meta["version"],
        "description": meta.get("description", "Syntacis plugin"),
        "author": meta.get("author", {"name": "Errui"}),
        "keywords": meta.get("keywords", []),
    }


def build_manifests(meta: dict) -> dict[str, dict]:
    """Return generated manifests keyed by their archive path.

    The root plugin.json is tracked in the repository and is not regenerated.
    """
    base = common_manifest(meta)
    return {
        ".zcode-plugin/plugin.json": {
            **base,
            "skills": "skills",
            "commands": "commands",
        },
        ".kimi-plugin/plugin.json": {
            **base,
            "skills": "./skills",
            "commands": "./commands",
        },
        ".qoder-plugin/plugin.json": {
            **base,
            "displayName": DISPLAY_NAME,
            "descriptionZh": base["description"],
        },
        ".cursor-plugin/plugin.json": dict(base),
        ".codebuddy-plugin/plugin.json": dict(base),
        ".codex-plugin/plugin.json": {
            **base,
            "skills": "./skills/",
        },
        ".antigravity-plugin/plugin.json": {
            "$schema": ANTIGRAVITY_SCHEMA,
            **base,
            "displayName": DISPLAY_NAME,
        },
        ".agents/plugins/marketplace.json": {
            "name": base["name"],
            "interface": {"displayName": DISPLAY_NAME},
            "plugins": [
                {
                    "name": base["name"],
                    "source": {"source": "local", "path": "./"},
                    "policy": {
                        "installation": "AVAILABLE",
                        "authentication": "ON_INSTALL",
                    },
                    "category": "Developer Tools",
                }
            ],
        },
    }


def main() -> None:
    meta = json.loads((ROOT / "plugin.json").read_text(encoding="utf-8"))
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    output = OUT_DIR / f"syntacis-{meta['version']}.zip"

    entries: list[tuple[str, Path]] = []
    for rel in tracked_files(ROOT):
        entries.append((rel, ROOT / rel))
    for sub in SUBMODULES:
        base = ROOT / sub
        for rel in tracked_files(base):
            entries.append((f"{sub}/{rel}", base / rel))

    present = {arc for arc, _ in entries}
    for rel in sorted(REQUIRED):
        if rel not in present and (ROOT / rel).is_file():
            entries.append((rel, ROOT / rel))
            present.add(rel)

    missing = REQUIRED - present
    if missing:
        raise SystemExit("缺少必需文件：" + ", ".join(sorted(missing)))

    generated = build_manifests(meta)
    conflicts = sorted(set(generated) & {arc for arc, _ in entries})
    if conflicts:
        raise SystemExit("生成清单与已跟踪文件冲突：" + ", ".join(conflicts))

    def dumps(data: object) -> str:
        return json.dumps(data, ensure_ascii=False, indent=2) + "\n"

    with ZipFile(output, "w", ZIP_DEFLATED) as zf:
        for arcname, data in generated.items():
            zf.writestr(arcname, dumps(data))
        for arcname, source in entries:
            if source.is_file():  # skips parent-repo gitlinks
                zf.write(source, arcname)

    written = sum(1 for _, source in entries if source.is_file()) + len(generated)
    print(f"已生成：{output}")
    print(f"文件数：{written}")
    print("清单：" + "、".join(["plugin.json", *generated]))


if __name__ == "__main__":
    main()
