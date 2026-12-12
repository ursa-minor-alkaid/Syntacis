#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Syntacis 仓库发版前一致性校验。

只读，只用标准库，不写任何文件。存在 ERROR 时退出码为 1。

用法：python scripts/check_release.py
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

READMES = ("README.md", "docs/README.zh-CN.md", "docs/README.fr.md")
CHANGELOG = "docs/CHANGELOG.md"
SVGS = ("docs/assets/syntacis-overview.svg", "docs/assets/syntacis-overview-en.svg")

VERSION_RE = re.compile(r"\d+\.\d+\.\d+")
BADGE_RE = re.compile(r"version-(\d+\.\d+\.\d+)")
CHANGELOG_HEAD_RE = re.compile(r"^##\s*\[([^\]]+)\]", re.MULTILINE)
FRONTMATTER_NAME_RE = re.compile(r"^name:\s*[\"']?([^\"'\n]+?)[\"']?\s*$", re.MULTILINE)
REF_LINK_RE = re.compile(r"references/([A-Za-z0-9._\-]+\.md)")
MODULE_ID_RE = re.compile(r"[a-z0-9]+")
ABS_PATH_RE = re.compile(r"(?<![A-Za-z])[A-Za-z]:[\\/]")
GROUP_RE = re.compile(r'<g id="skill-([A-Za-z0-9._\-]+)">(.*?)</g>', re.DOTALL)
MODS_RE = re.compile(r'<text class="mods"[^>]*>(.*?)</text>', re.DOTALL)


class Report:
    def __init__(self) -> None:
        self.items: list[tuple[str, str]] = []

    def error(self, message: str) -> None:
        self.items.append(("ERROR", message))

    def warn(self, message: str) -> None:
        self.items.append(("WARN", message))


def read_text(path: Path) -> str | None:
    if not path.is_file():
        return None
    return path.read_text(encoding="utf-8")


def check_plugin_json(report: Report) -> str | None:
    text = read_text(ROOT / "plugin.json")
    if text is None:
        report.error("plugin.json 不存在")
        return None
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        report.error(f"plugin.json 无法解析：{exc}")
        return None
    if not data.get("name"):
        report.error("plugin.json 缺少 name")
    version = data.get("version")
    if not isinstance(version, str) or not VERSION_RE.fullmatch(version):
        report.error(f"plugin.json 的 version 不是 X.Y.Z 形式：{version!r}")
        return None
    return version


def check_readme_badges(report: Report, version: str) -> None:
    for rel in READMES:
        text = read_text(ROOT / rel)
        if text is None:
            report.error(f"{rel} 不存在")
            continue
        found = BADGE_RE.findall(text)
        if not found:
            report.error(f"{rel} 未找到版本徽章 version-X.Y.Z")
            continue
        for value in sorted(set(found)):
            if value != version:
                report.error(f"{rel} 的版本徽章为 {value}，与 plugin.json 的 {version} 不一致")


def check_changelog(report: Report, version: str) -> None:
    text = read_text(ROOT / CHANGELOG)
    if text is None:
        report.error(f"{CHANGELOG} 不存在")
        return
    heads = CHANGELOG_HEAD_RE.findall(text)
    latest = next((head for head in heads if VERSION_RE.fullmatch(head)), None)
    if latest is None:
        report.error(f"{CHANGELOG} 未找到数字版本段")
        return
    if latest != version:
        report.error(f"{CHANGELOG} 首个数字版本段为 {latest}，与 plugin.json 的 {version} 不一致")


def frontmatter_name(text: str) -> str | None:
    if not text.startswith("---"):
        return None
    end = text.find("\n---", 3)
    block = text[3:end] if end != -1 else text[3:]
    match = FRONTMATTER_NAME_RE.search(block)
    return match.group(1).strip() if match else None


def collect_skills(report: Report) -> dict[str, dict[str, object]]:
    skills: dict[str, dict[str, object]] = {}
    skills_dir = ROOT / "skills"
    if not skills_dir.is_dir():
        report.error("skills/ 目录不存在")
        return skills
    skill_dirs = sorted(p for p in skills_dir.iterdir() if (p / "SKILL.md").is_file())

    def list_references(skill_dir: Path) -> list[str]:
        refs_dir = skill_dir / "references"
        return sorted(f.name for f in refs_dir.glob("*.md")) if refs_dir.is_dir() else []

    known_references: set[str] = set()
    for skill_dir in skill_dirs:
        known_references.update(list_references(skill_dir))

    for skill_dir in skill_dirs:
        text = read_text(skill_dir / "SKILL.md")
        if text is None:
            continue
        skill = skill_dir.name
        name = frontmatter_name(text)
        if name is None:
            report.warn(f"{skill}: SKILL.md 的 frontmatter 未找到 name")
        elif name != skill:
            report.warn(f"{skill}: SKILL.md 的 name 为 {name}，与目录名不一致")

        existing = list_references(skill_dir)

        for linked in sorted(set(REF_LINK_RE.findall(text))):
            if linked in existing:
                continue
            if linked in known_references:
                # 跨技能指引，例如指向 texturanexus 的 reference
                continue
            report.error(f"{skill}: SKILL.md 引用了不存在的 references/{linked}")

        modules: list[str] = []
        for filename in existing:
            if filename not in text:
                report.error(f"{skill}: references/{filename} 未被 SKILL.md 引用")
            prefix = f"{skill}-"
            if not filename.startswith(prefix) or not MODULE_ID_RE.fullmatch(filename[len(prefix):-3]):
                report.error(f"{skill}: references/{filename} 不符合 <技能名>-<模块id>.md 命名")
                continue
            modules.append(filename[len(prefix):-3])

        skills[skill] = {"text": text, "modules": modules}
    if not skills:
        report.error("skills/ 下没有含 SKILL.md 的技能目录")
    return skills


def check_svgs(report: Report, skills: dict[str, dict[str, object]]) -> None:
    for rel in SVGS:
        text = read_text(ROOT / rel)
        if text is None:
            report.error(f"{rel} 不存在")
            continue
        groups = dict(GROUP_RE.findall(text))
        for skill in skills:
            if skill not in groups:
                report.error(f"{rel}: 缺少技能 {skill} 的卡片")
        for skill, inner in groups.items():
            if skill not in skills:
                report.error(f"{rel}: 卡片 skill-{skill} 没有对应的技能目录")
                continue
            skill_text = str(skills[skill]["text"])
            modules = list(skills[skill]["modules"])  # type: ignore[arg-type]
            match = MODS_RE.search(inner)
            if match is None:
                report.error(f"{rel}: 技能 {skill} 的卡片缺少 mods 行")
                continue
            tokens = [token.strip() for token in match.group(1).split("·")]
            tokens = [token for token in tokens if token]
            tokens = [re.sub(r"^(模块|Modules)\s+", "", token) for token in tokens]
            tokens = [token for token in tokens if token]
            for token in tokens:
                pattern = rf"(?<![A-Za-z0-9]){re.escape(token)}(?![A-Za-z0-9])"
                if not re.search(pattern, skill_text):
                    report.error(f"{rel}: 技能 {skill} 的模块 {token} 未出现在 SKILL.md 中")
            for module in modules:
                if module not in tokens:
                    report.error(
                        f"{rel}: 技能 {skill} 的模块 {module}"
                        f"（references/{skill}-{module}.md）未登记在 mods 行"
                    )


def check_absolute_paths(report: Report) -> None:
    targets = {ROOT / rel for rel in READMES}
    docs = ROOT / "docs"
    if docs.is_dir():
        targets.update(docs.glob("*.md"))
    for path in sorted(targets):
        text = read_text(path)
        if text is None:
            continue
        rel = path.relative_to(ROOT).as_posix()
        for number, line in enumerate(text.splitlines(), 1):
            if ABS_PATH_RE.search(line):
                report.error(f"{rel}:{number}: 出现本机绝对路径")


def main() -> int:
    report = Report()
    version = check_plugin_json(report)
    if version is not None:
        check_readme_badges(report, version)
        check_changelog(report, version)
    skills = collect_skills(report)
    check_svgs(report, skills)
    check_absolute_paths(report)

    for level, message in report.items:
        print(f"[{level}] {message}")

    errors = sum(1 for level, _ in report.items if level == "ERROR")
    warnings = sum(1 for level, _ in report.items if level == "WARN")
    print(f"检查完成：{errors} 项 ERROR，{warnings} 项 WARN")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
