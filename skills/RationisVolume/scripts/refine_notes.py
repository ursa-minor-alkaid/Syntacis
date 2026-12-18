#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
refine_notes.py —— 顺序精修（RationisVolume-refine 功能）

功能：
    按三级标题（###）把 markdown 笔记切成小文件，批量调用 OpenAI 兼容文本接口，
    调整每个分块内部的内容顺序，使行文更易读、流畅、清晰；允许少量补充衔接，
    不得添加过多内容。处理结果直接写回对应分块小文件，最后按原有一、二级标题
    与固定段顺序拼回完整笔记，覆盖原笔记前按共享 backup.md 规范备份。

    - 系统提示词在 TOML 配置 [prompt] system 中，可直接修改
    - 一级、二级标题、frontmatter 与无三级标题的正文保存在清单固定段中，不交给模型
    - jsonl 账本断点续跑：已处理块跳过，上次调用成功后用账本结果补写
    - 分块与完整笔记均用临时文件 + 原子替换写回，保留原文件 BOM 与换行风格
    - 覆盖原笔记前备份到 [output] backup_dir，校验失败时从备份还原

用法：
    <project_root> 指当前 IDE 打开的文件夹（项目根目录），优先取 IDE 提供的工作区环境变量，缺省用当前工作目录。
    python refine_notes.py --init-config
        # 默认生成 <project_root>/ai/RationisVolume/refine.toml
    python refine_notes.py <笔记.md 或目录> [...] --config "<project_root>/ai/RationisVolume/refine.toml"
    python refine_notes.py <笔记.md> --config "<project_root>/ai/RationisVolume/refine.toml" --dry-run
    python refine_notes.py <笔记.md> --config "<project_root>/ai/RationisVolume/refine.toml" --limit 5
    python refine_notes.py <笔记.md> --config "<project_root>/ai/RationisVolume/refine.toml" --force

选项：
    --config <路径>       TOML 配置路径（省略时读取 <project_root>/ai/RationisVolume/refine.toml，不存在则用内建默认值）
    --init-config [路径]  生成或覆盖配置模板后退出（默认 <project_root>/ai/RationisVolume/refine.toml）
    --dry-run             只解析、切分与分类，输出预览报告；不调 API、不写任何文件
    --limit <N>           本次最多调用 API 的分块数（0 为不限），其余留待下次运行
    --force               忽略账本跳过逻辑，全部分块重新处理
    --no-auto-install     缺少依赖库时不自动安装
    --install-deps        只安装依赖后退出

密钥配置（只读环境变量，不落盘；环境变量名可在 [api] api_key_env 中修改，默认 DEEPSEEK_API_KEY）：
    [Environment]::SetEnvironmentVariable("DEEPSEEK_API_KEY", "你的密钥", "User")
    重开终端 / Trae 后生效；临时用可写 $env:DEEPSEEK_API_KEY = "你的密钥"

输出：
    - {output.dir}/notes/<笔记标识>/chunks/chunk_NNNN.md   分块小文件（处理结果直接覆盖）
    - {output.dir}/notes/<笔记标识>/manifest.json          固定段与分块顺序清单
    - {output.dir}/refine_cache.jsonl                      账本（断点续跑与防重复处理）
    - {output.dir}/refine-report.txt                       运行报告
    - {output.backup_dir}/{原文件名}-{时间戳}.md           覆盖原笔记前的备份

退出码：
    0  全部成功（含 --dry-run / --init-config）
    1  用法错误 / 输入文件不存在
    2  存在未处理、延后、校验失败或 API 失败
    3  缺少依赖 / 未配置密钥 / Python 低于 3.11
    4  配置文件读取或解析失败
"""

from __future__ import annotations

import argparse
import asyncio
import codecs
import copy
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path


# ------------------------------------------------------------
# 常量与默认配置
# ------------------------------------------------------------

PROJECT_ROOT_ENV_VARS = (
    "AI_PROJECT_ROOT",           # 通用手动覆盖，适配未列出的 Agent/IDE
    "CODEBUDDY_PROJECT_DIR",     # CodeBuddy
    "CLAUDE_PROJECT_DIR",        # Claude Code
    "CURSOR_CWD",                # Cursor
    "GEMINI_PROJECT_DIR",        # Gemini CLI
    "VSCODE_CWD",                # VS Code / Copilot / Windsurf 等 VS Code 系
    "IDEA_INITIAL_DIRECTORY",    # JetBrains / JetBrains Copilot
    "OPENCODE_PROJECT_DIR",      # OpenCode
    "QWEN_PROJECT_DIR",          # Qwen Code
    "TRAE_PROJECT_DIR",          # Trae
    "TRAESOLO_WORKSPACE",        # Trae Solo
    "PI_WORKSPACE_DIR",          # Pi
    "PI_PROJECT_DIR",            # Pi
    "WORKSPACE_FOLDER_PATHS",    # Cursor / VS Code MCP，多工作区取第一个
)


def detect_project_root() -> Path:
    for name in PROJECT_ROOT_ENV_VARS:
        raw = str(os.environ.get(name) or "").strip().strip("\"'")
        if not raw:
            continue
        if name == "WORKSPACE_FOLDER_PATHS":
            raw = raw.split(",", 1)[0].strip().strip("\"'")
        if not raw:
            continue
        candidate = Path(raw).expanduser()
        if candidate.is_dir():
            return candidate.resolve()
    return Path.cwd().resolve()


PROJECT_ROOT = detect_project_root()
RUN_DIR = PROJECT_ROOT / "ai" / "RationisVolume"
DEFAULT_CONFIG_PATH = RUN_DIR / "refine.toml"

DEFAULT_SYSTEM_PROMPT = (
    "整理给出的 Markdown 分块，让读者能按顺序抓住本块的核心内容：同一主题的段落或列表项放在一起，"
    "核心内容在前，说明、例子与限制条件在后；步骤、时间线及与编号对应的列表保持原顺序。\n"
    "以段落和列表项为整体调序，不拆散、不合并；段落内只在各句独立、互换后指代与衔接仍清楚时调整句序。"
    "只在主题切换处补少量过渡，不逐句加连接词或无信息量的引导句；原顺序已清楚时保留原顺序。\n"
    "只在当前三级标题块内整理，开头保留原三级标题行，不新增、删除或改写一级至三级标题。"
    "可以改写句子、新增衔接，不得增加过多的事实、数据、引用或例子，不得删去原有信息。\n"
    "保留代码块、公式、表格、数字与单位、专有名词与术语、引用、链接、图片、警告与限制条件；不翻译，不改变原意。\n"
    "原样输出处理后的 Markdown 分块，不要添加前缀、说明、署名或生成来源说明，不要用整体代码围栏包裹。"
)

DEFAULT_CONFIG: dict = {
    "api": {
        "base_url": "https://api.deepseek.com/v1",
        "api_key_env": "DEEPSEEK_API_KEY",
        "timeout": 240.0,
        "max_retries": 3,
        "backoff_base": 1.5,
        "backoff_cap": 30.0,
    },
    "model": {
        "name": "deepseek-flash",
        "temperature": 1.0,
        "max_output_tokens": 32768,
    },
    "prompt": {
        "system": DEFAULT_SYSTEM_PROMPT,
        "system_file": "",
    },
    "run": {
        "max_concurrency": 4,
        "context_chars": 300,
        "max_growth_ratio": 1.25,
    },
    "output": {
        "dir": "ai/RationisVolume/refine",
        "cache": "refine_cache.jsonl",
        "report": "refine-report.txt",
        "backup_dir": "ai/RationisVolume/backup",
    },
}

CONFIG_TEMPLATE = f'''# refine 配置模板
# 顺序精修。只改 [api]、[model]、[prompt]，其余默认值可以直接跑。

# ───────────── 接口与密钥 ─────────────
[api]
base_url = "https://api.deepseek.com/v1"  # DeepSeek 接口；空则用 OpenAI 官方地址，中转或本地模型填完整的 /v1 地址
api_key_env = "DEEPSEEK_API_KEY"          # 只读环境变量，配置文件里不写明文密钥
timeout = 240.0                  # 单次请求超时（秒）；默认开启思考模式，单块耗时较长
max_retries = 3                  # 429 / 5xx / 超时的重试次数
backoff_base = 1.5               # 指数退避基数：第 n 次重试等 backoff_base 的 n 次方秒
backoff_cap = 30.0               # 单次退避上限（秒）

# ───────────── 模型 ─────────────
[model]
name = "deepseek-flash"    # DeepSeek V4.1 Flash（旧名 deepseek-v4-flash 同样指向该模型）；可换成其他 OpenAI 兼容模型
temperature = 1.0          # 思考模式下不生效；非思考模式或其他模型可按需调低
max_output_tokens = 32768  # 思考类模型的推理 token 也计入该预算，勿设太小；0 为不传该参数

# ───────────── 系统提示词（可直接修改）─────────────
[prompt]
system = """
{DEFAULT_SYSTEM_PROMPT}
"""
system_file = ""   # 可选：系统提示词文件路径，填了就整份覆盖上面的内联版本

# ───────────── 运行参数 ─────────────
[run]
max_concurrency = 4       # 并发请求数，遇到 429 就往下调
context_chars = 300       # 随分块发送的相邻片段长度（字符），0 为只发标题路径与分块
max_growth_ratio = 1.25   # 输出相对原文非空白字符数的增幅上限，超过判为不合格

# ───────────── 输出 ─────────────
[output]
dir = "ai/RationisVolume/refine"          # 分块、清单、账本、报告所在目录，相对当前工作目录
cache = "refine_cache.jsonl"              # 账本，断点续跑与防重复处理靠它
report = "refine-report.txt"
backup_dir = "ai/RationisVolume/backup"   # 覆盖原笔记前按共享 backup.md 备份到此目录
'''

FENCE_OPEN_RE = re.compile(r"^ {0,3}(`{3,}|~{3,})(.*)$")
FENCE_CLOSE_RE = re.compile(r"^ {0,3}(`{3,}|~{3,})[ \t]*$")
HEADING_RE = re.compile(r"^( {0,3})(#{1,6})(?:[ \t]+.*|[ \t]*)$")
HEADING_PREFIX_RE = re.compile(r"^ {0,3}#{1,6}[ \t]*")
HEADING_SUFFIX_RE = re.compile(r"[ \t]+#+[ \t]*$")
THEMATIC_BREAK_RE = re.compile(r"^ {0,3}([-*_])(?:[ \t]*\1){2,}[ \t]*$")


class RefineError(Exception):
    """用法 / 配置 / 依赖类错误，携带退出码与给用户看的说明。"""

    def __init__(self, code, message):
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass
class Chunk:
    """一个以三级标题开头的待处理分块。"""

    note: "NoteState"
    cid: int
    line_start: int
    line_end: int
    heading_line: str
    heading_path: str
    source_text: str
    source_sha: str
    context_before: str
    context_after: str
    file_rel: str
    file_path: Path | None = None
    fp: str = ""
    action: str = "api"           # api / cache / skip / deferred / failed / empty
    output_text: str = ""
    output_sha: str = ""
    error: str = ""
    written: bool = False
    changed: bool = False


@dataclass
class NoteState:
    """一篇输入笔记及其切分结果。"""

    path: Path
    raw: bytes = b""
    raw_sha: str = ""
    bom: bool = False
    eol: str = "\n"
    text: str = ""
    lines: list[str] = field(default_factory=list)
    headings123: list[tuple[int, str]] = field(default_factory=list)
    chunks: list[Chunk] = field(default_factory=list)
    segments: list[dict] = field(default_factory=list)
    workdir: Path | None = None
    manifest_path: Path | None = None
    read_error: str = ""
    no_h3: bool = False
    write_error: str = ""
    backup_path: str = ""
    restored: bool = False
    merged_written: bool = False
    before_chars: int = 0
    after_chars: int = 0


# ------------------------------------------------------------
# 依赖自动安装
# ------------------------------------------------------------

AUTO_INSTALL = True


def _confirm(prompt):
    """交互确认，直接回车默认为"是"；非交互终端自动选"是"。"""
    if not sys.stdin or not sys.stdin.isatty():
        print(prompt + "（非交互终端，自动选择 Y）")
        return True
    try:
        return input(prompt).strip().lower() not in ("n", "no")
    except (EOFError, KeyboardInterrupt):
        print()
        return False


def ensure_openai():
    """导入 openai；未安装时（经确认后）自动 pip 安装再重试。"""
    import importlib
    try:
        return importlib.import_module("openai")
    except ImportError:
        pass
    if not AUTO_INSTALL:
        raise RefineError(3, "缺少依赖库 openai，请先安装：pip install openai")
    print("[依赖] 未检测到 openai（用于调用文本接口）。")
    if not _confirm("       是否现在自动安装？[Y/n] "):
        raise RefineError(3, "已取消安装 openai，需要时请手动执行：pip install openai")
    cmd = [sys.executable, "-m", "pip", "install", "openai"]
    print(f"[安装] 执行：{' '.join(cmd)}")
    try:
        result = subprocess.run(cmd)
    except OSError as e:
        raise RefineError(3, f"调用 pip 失败：{e}；请手动执行：pip install openai")
    if result.returncode != 0:
        raise RefineError(3, f"openai 安装失败（pip 退出码 {result.returncode}），"
                              f"请检查网络/权限后手动执行：pip install openai")
    importlib.invalidate_caches()
    mod = importlib.import_module("openai")
    print("[安装] openai 安装成功。")
    return mod


# ------------------------------------------------------------
# 配置
# ------------------------------------------------------------

def deep_merge(base: dict, extra: dict) -> dict:
    out = copy.deepcopy(base)
    for k, v in extra.items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = deep_merge(out[k], v)
        else:
            out[k] = copy.deepcopy(v)
    return out


def load_config(path: str | None) -> dict:
    explicit = bool(path)
    p = Path(path) if explicit else DEFAULT_CONFIG_PATH
    if not p.is_file():
        if explicit:
            raise RefineError(4, f"配置文件不存在：{p}（可用 --init-config 生成模板）")
        return copy.deepcopy(DEFAULT_CONFIG)
    try:
        import tomllib
    except ModuleNotFoundError:
        raise RefineError(3, "读取 TOML 配置需要 Python 3.11+（tomllib），"
                              f"当前解释器：{sys.executable}")
    try:
        user_cfg = tomllib.loads(p.read_text(encoding="utf-8"))
    except Exception as e:
        raise RefineError(4, f"配置文件解析失败：{p}\n{e}")
    return deep_merge(DEFAULT_CONFIG, user_cfg)


def resolve_system_prompt(cfg: dict) -> str:
    override = str(cfg["prompt"].get("system_file") or "").strip()
    if override:
        p = Path(override)
        if not p.is_file():
            raise RefineError(4, f"系统提示词文件不存在：{p}")
        text = p.read_text(encoding="utf-8").strip()
    else:
        text = str(cfg["prompt"].get("system") or "").strip()
    if not text:
        raise RefineError(4, "系统提示词为空：请在配置 [prompt] system 中填写，"
                              "或用 system_file 指定提示词文件")
    return text


def resolve_api_key(cfg: dict) -> str:
    env_name = str(cfg["api"].get("api_key_env") or "OPENAI_API_KEY")
    key = os.environ.get(env_name, "").strip()
    if not key:
        raise RefineError(
            3, f"环境变量 {env_name} 为空。请用 PowerShell 永久写入密钥："
               f'[Environment]::SetEnvironmentVariable("{env_name}", "你的密钥", "User")，'
               f"重开终端后生效；密钥不要写进配置文件。")
    return key


def validate_config(cfg: dict) -> None:
    def number(section: str, key: str, kind: float, minimum: float, message: str):
        try:
            value = kind(cfg[section][key])
        except (KeyError, TypeError, ValueError):
            raise RefineError(4, f"配置 [{section}] {key} 无效：{message}")
        if value < minimum:
            raise RefineError(4, f"配置 [{section}] {key} 无效：{message}")
        return value

    number("api", "timeout", float, 0.001, "必须大于 0")
    number("api", "max_retries", int, 0, "必须大于等于 0")
    number("api", "backoff_base", float, 1.0, "必须大于等于 1.0")
    number("api", "backoff_cap", float, 1.0, "必须大于等于 1.0")
    number("model", "max_output_tokens", int, 0, "必须大于等于 0")
    number("run", "max_concurrency", int, 1, "必须大于等于 1")
    number("run", "context_chars", int, 0, "必须大于等于 0")
    number("run", "max_growth_ratio", float, 1.0, "必须大于等于 1.0")
    if not str(cfg["model"].get("name") or "").strip():
        raise RefineError(4, "未配置模型名：请在 [model] name 中填写文本对话模型")
    for key in ("dir", "cache", "report", "backup_dir"):
        if not str(cfg["output"].get(key) or "").strip():
            raise RefineError(4, f"配置 [output] {key} 不能为空")
    if not str(cfg["api"].get("base_url") or "").strip():
        # base_url 允许为空（OpenAI 官方地址），这里只做占位检查
        pass


# ------------------------------------------------------------
# 基础工具
# ------------------------------------------------------------

def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_text(text: str) -> str:
    return sha256_bytes(text.encode("utf-8"))


def normalize_newlines(text: str) -> str:
    return text.replace("\r\n", "\n").replace("\r", "\n")


def atomic_write_bytes(path: Path, data: bytes, suffix: str = ".refine-tmp") -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), suffix=suffix)
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def atomic_write_text(path: Path, text: str) -> None:
    atomic_write_bytes(path, text.encode("utf-8"))


def non_ws_len(text: str) -> int:
    return len(re.sub(r"\s+", "", text))


# ------------------------------------------------------------
# 读取、切分与拼装
# ------------------------------------------------------------

def frontmatter_end(lines: list[str]) -> int:
    if not lines or lines[0].strip() != "---":
        return 0
    for j in range(1, len(lines)):
        if lines[j].strip() in ("---", "..."):
            return j + 1
    return 0


def _fence_open(line: str) -> tuple[str, int] | None:
    m = FENCE_OPEN_RE.match(line)
    if not m:
        return None
    marker = m.group(1)
    return marker[0], len(marker)


def _fence_close(line: str, char: str, length: int) -> bool:
    m = FENCE_CLOSE_RE.match(line)
    if not m:
        return False
    marker = m.group(1)
    return marker[0] == char and len(marker) >= length


def top_level_headings(lines: list[str], start: int = 0) -> list[tuple[int, int, str]]:
    """返回围栏代码块之外的 ATX 标题 (行号, 级别, 原行)。"""
    out: list[tuple[int, int, str]] = []
    in_fence = False
    fence_char = ""
    fence_len = 0
    for idx in range(start, len(lines)):
        line = lines[idx]
        if in_fence:
            if _fence_close(line, fence_char, fence_len):
                in_fence = False
            continue
        opened = _fence_open(line)
        if opened:
            in_fence = True
            fence_char, fence_len = opened
            continue
        m = HEADING_RE.match(line)
        if m:
            out.append((idx, len(m.group(2)), line))
    return out


def fences_balanced(text: str) -> bool:
    lines = text.split("\n")
    in_fence = False
    fence_char = ""
    fence_len = 0
    for line in lines:
        if in_fence:
            if _fence_close(line, fence_char, fence_len):
                in_fence = False
            continue
        opened = _fence_open(line)
        if opened:
            in_fence = True
            fence_char, fence_len = opened
    return not in_fence


def heading_title(line: str) -> str:
    text = HEADING_PREFIX_RE.sub("", line.rstrip("\n"))
    return HEADING_SUFFIX_RE.sub("", text).strip()


def read_note(path: Path) -> NoteState:
    """读取笔记，保留 BOM / 换行风格，并将正文规范为 LF 行列表。"""
    raw = path.read_bytes()
    bom = raw.startswith(codecs.BOM_UTF8)
    try:
        decoded = raw.decode("utf-8-sig" if bom else "utf-8")
    except UnicodeDecodeError as e:
        raise RefineError(2, f"读取笔记失败（非 UTF-8）：{path}：{e}")
    eol = "\r\n" if "\r\n" in decoded else "\n"
    text = normalize_newlines(decoded)
    return NoteState(
        path=path,
        raw=raw,
        raw_sha=sha256_bytes(raw),
        bom=bom,
        eol=eol,
        text=text,
        lines=text.split("\n"),
    )


def split_note(note: NoteState, context_chars: int, workdir: Path | None) -> None:
    """按三级标题切分笔记，生成固定段与分块段的有序清单。"""
    lines = note.lines
    fm_end = frontmatter_end(lines)
    headings = top_level_headings(lines, fm_end)
    note.headings123 = [(lvl, line) for _, lvl, line in headings if lvl <= 3]

    chunk_ranges: list[tuple[int, int, int, str]] = []
    for pos, (idx, lvl, line) in enumerate(headings):
        if lvl != 3:
            continue
        end = len(lines)
        for next_idx, next_lvl, _ in headings[pos + 1:]:
            if next_lvl <= 3:
                end = next_idx
                break
        chunk_ranges.append((idx, end, lvl, line))

    chunks: list[Chunk] = []
    for cid, (idx, end, _lvl, line) in enumerate(chunk_ranges, 1):
        source_text = "\n".join(lines[idx:end])
        h1 = ""
        h2 = ""
        for prev_idx, prev_lvl, prev_line in headings:
            if prev_idx >= idx:
                break
            if prev_lvl == 1:
                h1 = heading_title(prev_line)
                h2 = ""
            elif prev_lvl == 2:
                h2 = heading_title(prev_line)
        title = heading_title(line)
        heading_path = " > ".join(part for part in (h1, h2, title) if part)
        before_text = "\n".join(lines[:idx])
        after_text = "\n".join(lines[end:])
        if context_chars > 0:
            context_before = before_text[-context_chars:]
            context_after = after_text[:context_chars]
        else:
            context_before = ""
            context_after = ""
        file_rel = f"chunks/chunk_{cid:04d}.md"
        chunks.append(Chunk(
            note=note,
            cid=cid,
            line_start=idx,
            line_end=end,
            heading_line=line,
            heading_path=heading_path,
            source_text=source_text,
            source_sha=sha256_text(source_text),
            context_before=context_before,
            context_after=context_after,
            file_rel=file_rel,
            file_path=(workdir / file_rel) if workdir is not None else None,
        ))

    note.chunks = chunks
    note.no_h3 = not chunks
    note.before_chars = len(note.text)
    if not chunks:
        note.segments = []
        return

    segments: list[dict] = []
    cursor = 0
    for chunk in chunks:
        if cursor < chunk.line_start:
            segments.append({"type": "fixed", "text": "\n".join(lines[cursor:chunk.line_start])})
        segments.append({"type": "chunk", "chunk": chunk})
        cursor = chunk.line_end
    if cursor < len(lines):
        segments.append({"type": "fixed", "text": "\n".join(lines[cursor:])})
    note.segments = segments


def manifest_payload(note: NoteState) -> dict:
    segments = []
    for seg in note.segments:
        if seg["type"] == "fixed":
            segments.append({"type": "fixed", "text": seg["text"]})
        else:
            c: Chunk = seg["chunk"]
            segments.append({
                "type": "chunk",
                "id": c.cid,
                "file": c.file_rel,
                "heading": c.heading_line,
                "heading_path": c.heading_path,
                "source_sha256": c.source_sha,
            })
    return {
        "version": 1,
        "note": str(note.path),
        "source_sha256": note.raw_sha,
        "bom": note.bom,
        "eol": note.eol,
        "headings": [{"level": lvl, "line": line} for lvl, line in note.headings123],
        "segments": segments,
    }


def write_manifest(note: NoteState) -> None:
    if note.manifest_path is None:
        return
    payload = manifest_payload(note)
    atomic_write_text(note.manifest_path,
                      json.dumps(payload, ensure_ascii=False, indent=2) + "\n")


def prepare_artifacts(note: NoteState) -> None:
    """非 dry-run：清理旧分块目录，写出本次原始分块与 manifest。"""
    if note.no_h3 or note.workdir is None:
        return
    note.workdir.mkdir(parents=True, exist_ok=True)
    chunks_dir = note.workdir / "chunks"
    chunks_dir.mkdir(parents=True, exist_ok=True)
    for stale in chunks_dir.glob("chunk_*.md"):
        try:
            stale.unlink()
        except OSError as e:
            raise OSError(f"清理旧分块失败：{stale}：{e}") from e
    note.manifest_path = note.workdir / "manifest.json"
    for c in note.chunks:
        assert c.file_path is not None
        atomic_write_text(c.file_path, c.source_text)
    write_manifest(note)


def normalize_merged_layout(lines: list[str]) -> list[str]:
    """统一拼装后的版式：二至四级标题前恰好一个空行，相邻二级标题块间用 --- 分隔。"""
    fm_end = frontmatter_end(lines)
    headings = top_level_headings(lines, fm_end)
    heading_levels = {idx: lvl for idx, lvl, _ in headings}
    separator_before: set[int] = set()
    prev_top_lvl = None
    for idx, lvl, _ in headings:
        if lvl <= 2:
            if lvl == 2 and prev_top_lvl == 2:
                separator_before.add(idx)
            prev_top_lvl = lvl

    out: list[str] = []
    for i, line in enumerate(lines):
        lvl = heading_levels.get(i)
        if lvl is None or lvl not in (2, 3, 4):
            out.append(line)
            continue
        while out and not out[-1].strip():
            out.pop()
        if i in separator_before:
            if out and THEMATIC_BREAK_RE.match(out[-1]):
                out.pop()
                while out and not out[-1].strip():
                    out.pop()
            if out:
                out.extend(("", "---", ""))
        elif out:
            out.append("")
        out.append(line)
    return out


def merge_note(note: NoteState) -> tuple[bytes | None, str | None]:
    """按清单顺序拼装固定段与分块，返回 (完整字节, 错误说明)。"""
    seg_texts: list[str] = []
    for seg in note.segments:
        if seg["type"] == "fixed":
            seg_texts.append(seg["text"])
            continue
        chunk: Chunk = seg["chunk"]
        if chunk.file_path is None or not chunk.file_path.is_file():
            return None, f"分块文件缺失：{chunk.file_rel}"
        try:
            chunk_text = normalize_newlines(chunk.file_path.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError) as e:
            return None, f"读取分块文件失败：{chunk.file_rel}：{e}"
        if not chunk_text.strip():
            return None, f"分块 {chunk.cid} 内容为空"
        first_line = chunk_text.split("\n", 1)[0]
        if first_line.rstrip() != chunk.heading_line.rstrip():
            return None, f"分块 {chunk.cid} 的三级标题行与原文不一致"
        seg_texts.append(chunk_text)
    merged_lines = normalize_merged_layout("\n".join(seg_texts).split("\n"))
    merged_text = "\n".join(merged_lines)
    merged_headings = [(lvl, line) for _, lvl, line in
                       top_level_headings(merged_lines, frontmatter_end(merged_lines))
                       if lvl <= 3]
    if merged_headings != note.headings123:
        return None, "拼装后的一至三级标题序列与原文不一致"
    note.after_chars = len(merged_text)
    data = merged_text.replace("\n", note.eol).encode("utf-8")
    if note.bom:
        data = codecs.BOM_UTF8 + data
    return data, None


# ------------------------------------------------------------
# 备份与还原（按 shared/fileops/backup.md）
# ------------------------------------------------------------

def make_backup(backup_dir: Path, note_path: Path, raw: bytes) -> Path:
    backup_dir.mkdir(parents=True, exist_ok=True)
    now = datetime.now()
    for offset in range(0, 3601):
        stamp = (now + timedelta(seconds=offset)).strftime("%Y%m%d-%H%M%S")
        target = backup_dir / f"{note_path.name}-{stamp}.md"
        if target.exists():
            continue
        try:
            fd = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        except FileExistsError:
            continue
        try:
            with os.fdopen(fd, "wb") as f:
                f.write(raw)
        except BaseException:
            try:
                target.unlink()
            except OSError:
                pass
            raise
        if target.read_bytes() != raw:
            try:
                target.unlink()
            except OSError:
                pass
            raise OSError(f"备份校验失败：{target}")
        return target
    raise OSError(f"无法在备份目录生成不重名文件：{backup_dir}")


def restore_backup(note: NoteState, backup_path: Path) -> None:
    backup_bytes = backup_path.read_bytes()
    atomic_write_bytes(note.path, backup_bytes)
    if note.path.read_bytes() != backup_bytes:
        raise OSError(f"从备份还原后校验失败：{backup_path}")


def write_note_with_backup(note: NoteState, merged: bytes, backup_dir: Path) -> None:
    """核对原文件未变化 → 备份 → 原子覆盖 → 写后校验，失败时从备份还原。"""
    try:
        current_raw = note.path.read_bytes()
    except OSError as e:
        raise RefineError(2, f"覆盖前读取原笔记失败：{note.path}：{e}")
    if sha256_bytes(current_raw) != note.raw_sha:
        raise RefineError(2, f"原笔记在处理期间已发生变化，停止写入：{note.path}")
    try:
        backup_path = make_backup(backup_dir, note.path, current_raw)
    except OSError as e:
        raise RefineError(2, f"创建备份失败，未覆盖原笔记：{note.path}：{e}")
    note.backup_path = str(backup_path)
    try:
        atomic_write_bytes(note.path, merged)
        if note.path.read_bytes() != merged:
            raise OSError("写后校验：文件内容与拼装结果不一致")
    except BaseException as exc:
        try:
            restore_backup(note, backup_path)
            note.restored = True
            raise RefineError(2, f"原笔记写入失败，已从备份还原：{backup_path}；原因：{exc}")
        except RefineError:
            raise
        except OSError as restore_exc:
            note.restored = False
            raise RefineError(2, f"原笔记写入失败且从备份还原失败：{backup_path}；"
                                  f"写入错误：{exc}；还原错误：{restore_exc}")
    note.merged_written = True


# ------------------------------------------------------------
# 账本
# ------------------------------------------------------------

def load_ledger(path: Path) -> list[dict]:
    rows: list[dict] = []
    if not path.is_file():
        return rows
    try:
        with open(path, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    row = json.loads(line)
                except ValueError:
                    print(f"[提醒] 账本存在无法解析的行，已忽略：{line[:80]}")
                    continue
                if isinstance(row, dict):
                    rows.append(row)
    except OSError as e:
        print(f"[提醒] 账本读取失败，本次按空账本处理：{path}：{e}")
    return rows


def append_ledger(path: Path, rows: list[dict]) -> None:
    if not rows:
        return
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "a", encoding="utf-8") as f:
            for row in rows:
                f.write(json.dumps(row, ensure_ascii=False) + "\n")
    except OSError as e:
        print(f"[提醒] 账本写入失败：{path}：{e}")


def make_row(chunk: Chunk, model: str, written: bool, error: str | None = None) -> dict:
    row = {
        "note": str(chunk.note.path),
        "chunk_id": chunk.cid,
        "heading_path": chunk.heading_path,
        "fp": chunk.fp,
        "source_sha256": chunk.source_sha,
        "output_sha256": chunk.output_sha,
        "result": chunk.output_text if chunk.output_text else "",
        "written": bool(written),
        "model": model,
        "time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    }
    if error:
        row["error"] = error
    return row


# ------------------------------------------------------------
# 分块校验与分类
# ------------------------------------------------------------

def compute_fp(system_prompt: str, model: str, heading_path: str) -> str:
    return sha256_text(system_prompt + "\x00" + model + "\x00" + heading_path)


def clean_model_output(text: str) -> str:
    text = normalize_newlines(text or "")
    lines = text.split("\n")
    while lines and not lines[0].strip():
        lines.pop(0)
    while lines and not lines[-1].strip():
        lines.pop()
    return "\n".join(lines)


def validate_chunk_output(original: str, output: str, heading_line: str,
                          max_growth_ratio: float) -> str | None:
    if not output or not output.strip():
        return "模型返回空内容"
    if output.split("\n", 1)[0].rstrip() != heading_line.rstrip():
        return "输出首行与原三级标题不一致"
    if not fences_balanced(output):
        return "输出中存在未闭合的代码围栏"
    lines = output.split("\n")
    headings = [(idx, lvl, line) for idx, lvl, line in top_level_headings(lines)
                if lvl <= 3]
    if len(headings) != 1 or headings[0][0] != 0:
        return "输出新增、删除或改动了三级及以上标题"
    if headings[0][2].rstrip() != heading_line.rstrip():
        return "输出中的三级标题与原标题不一致"
    base = non_ws_len(original)
    now = non_ws_len(output)
    if base > 0 and now / base > max_growth_ratio + 1e-9:
        return (f"新增内容超出上限（非空白字符增幅 {now / base:.2f}，"
                f"上限 {max_growth_ratio:.2f}）")
    return None


def find_ledger_match(rows: list[dict], note_path: str, heading_path: str,
                      fp: str, current_sha: str,
                      original_text: str, heading_line: str,
                      max_growth_ratio: float) -> tuple[str | None, str | None]:
    """返回 (动作, 结果文本)：skip 表示已是上次输出，cache 表示可用账本补写。"""
    matches = [
        r for r in rows
        if r.get("note") == note_path
        and r.get("heading_path") == heading_path
        and r.get("fp") == fp
        and isinstance(r.get("result"), str) and r.get("result")
    ]
    for row in reversed(matches):
        result = row["result"]
        if row.get("output_sha256") != sha256_text(result):
            continue
        if row.get("output_sha256") == current_sha:
            if validate_chunk_output(original_text, result, heading_line,
                                     max_growth_ratio) is None:
                return "skip", result
    for row in reversed(matches):
        result = row["result"]
        if row.get("output_sha256") != sha256_text(result):
            continue
        if row.get("source_sha256") == current_sha:
            if validate_chunk_output(original_text, result, heading_line,
                                     max_growth_ratio) is None:
                return "cache", result
    return None, None


def classify_chunk(chunk: Chunk, rows: list[dict], force: bool,
                   system_prompt: str, model: str,
                   max_growth_ratio: float) -> None:
    body = "\n".join(chunk.source_text.split("\n")[1:])
    if not body.strip():
        chunk.action = "empty"
        chunk.output_text = chunk.source_text
        chunk.output_sha = chunk.source_sha
        return
    chunk.fp = compute_fp(system_prompt, model, chunk.heading_path)
    if not force:
        action, result = find_ledger_match(
            rows, str(chunk.note.path), chunk.heading_path, chunk.fp,
            chunk.source_sha, chunk.source_text, chunk.heading_line,
            max_growth_ratio)
        if action and result is not None:
            chunk.action = action
            chunk.output_text = result
            chunk.output_sha = sha256_text(result)
            return
    chunk.action = "api"


# ------------------------------------------------------------
# 请求构造与 API 调用
# ------------------------------------------------------------

def make_client(openai_mod, cfg: dict, api_key: str):
    kwargs = {
        "api_key": api_key,
        "timeout": float(cfg["api"]["timeout"]),
        "max_retries": 0,  # 重试逻辑在本脚本里，交给 SDK 会重复放大请求
    }
    base = str(cfg["api"].get("base_url") or "").strip()
    if base:
        kwargs["base_url"] = base
    return openai_mod.AsyncOpenAI(**kwargs)


def _retryable(exc: Exception) -> bool:
    status = getattr(exc, "status_code", None)
    if status is None:
        status = getattr(exc, "status", None)
    if isinstance(status, int):
        return status in (408, 409, 425, 429, 500, 502, 503, 504)
    name = type(exc).__name__.lower()
    return any(k in name for k in ("timeout", "connection", "ratelimit",
                                   "internalserver", "apiconnection"))


def build_messages(chunk: Chunk, system_prompt: str, cfg: dict) -> list[dict]:
    parts: list[str] = []
    if chunk.heading_path:
        parts.append(f"【所在标题路径】\n{chunk.heading_path}")
    chars = int(cfg["run"]["context_chars"])
    if chars > 0:
        if chunk.context_before.strip():
            parts.append("【前文片段（只作上下文参考，不要输出）】\n" + chunk.context_before)
        if chunk.context_after.strip():
            parts.append("【后文片段（只作上下文参考，不要输出）】\n" + chunk.context_after)
    parts.append("【待整理分块】\n" + chunk.source_text)
    parts.append("请输出整理后的完整分块，开头保留原三级标题行；"
                 "不要输出解释、上下文或整体代码围栏。")
    return [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": "\n\n".join(parts)},
    ]


async def call_model(client, cfg: dict, model: str,
                     messages: list[dict]) -> tuple[str, int, int, str]:
    retries = max(0, int(cfg["api"]["max_retries"]))
    base = max(1.0, float(cfg["api"]["backoff_base"]))
    cap = max(1.0, float(cfg["api"]["backoff_cap"]))
    params = {
        "model": model,
        "messages": messages,
        "temperature": float(cfg["model"]["temperature"]),
    }
    max_out = int(cfg["model"]["max_output_tokens"])
    if max_out > 0:
        params["max_tokens"] = max_out
    attempt = 0
    while True:
        try:
            resp = await client.chat.completions.create(**params)
        except Exception as exc:
            if attempt >= retries or not _retryable(exc):
                raise
            await asyncio.sleep(min(cap, base ** (attempt + 1)))
            attempt += 1
            continue
        choices = getattr(resp, "choices", None) or []
        content = ""
        finish = ""
        if choices:
            message = getattr(choices[0], "message", None)
            content = getattr(message, "content", "") or ""
            if isinstance(content, list):
                text_parts = []
                for part in content:
                    if isinstance(part, dict):
                        text_parts.append(str(part.get("text") or ""))
                    else:
                        text_parts.append(str(getattr(part, "text", "") or ""))
                content = "".join(text_parts)
            finish = getattr(choices[0], "finish_reason", "") or ""
        usage = getattr(resp, "usage", None)
        pt = int(getattr(usage, "prompt_tokens", 0) or 0) if usage else 0
        ct = int(getattr(usage, "completion_tokens", 0) or 0) if usage else 0
        return content, pt, ct, finish


async def fetch_chunks(chunks: list[Chunk], cfg: dict, client, system_prompt: str,
                       model: str, stats: dict, ledger_path: Path) -> None:
    """并发处理选中的分块；成功后立即覆盖分块小文件并写入账本。"""
    sem = asyncio.Semaphore(max(1, int(cfg["run"]["max_concurrency"])))
    ratio = float(cfg["run"]["max_growth_ratio"])
    total = len(chunks)
    done = 0

    async def worker(chunk: Chunk):
        nonlocal done
        async with sem:
            try:
                content, pt, ct, finish = await call_model(
                    client, cfg, model, build_messages(chunk, system_prompt, cfg))
                stats["prompt_tokens"] += pt
                stats["completion_tokens"] += ct
                if finish == "length":
                    raise ValueError("输出被截断（finish_reason=length，"
                                     "请调大 max_output_tokens）")
                output = clean_model_output(content)
                err = validate_chunk_output(chunk.source_text, output,
                                            chunk.heading_line, ratio)
                if err:
                    raise ValueError(err)
                first = output.split("\n", 1)[0]
                if first != chunk.heading_line:
                    output = chunk.heading_line + output[len(first):]
                chunk.output_text = output
                chunk.output_sha = sha256_text(output)
                chunk.fp = compute_fp(system_prompt, model, chunk.heading_path)
                # 先记录结果（written=False），中断后下次可用账本结果补写
                append_ledger(ledger_path, [make_row(chunk, model, written=False)])
                assert chunk.file_path is not None
                atomic_write_text(chunk.file_path, output)
                chunk.written = True
                chunk.changed = output != chunk.source_text
                append_ledger(ledger_path, [make_row(chunk, model, written=True)])
                done += 1
                print(f"[进度] {done}/{total} {chunk.note.path.name} · "
                      f"chunk_{chunk.cid:04d} 完成")
            except Exception as exc:
                chunk.action = "failed"
                chunk.error = f"{type(exc).__name__}: {exc}"
                stats["failed"] += 1
                done += 1
                try:
                    append_ledger(ledger_path, [make_row(chunk, model, written=False,
                                                         error=chunk.error)])
                except Exception:
                    pass
                print(f"[失败] {done}/{total} {chunk.note.path.name} · "
                      f"chunk_{chunk.cid:04d}：{chunk.error}")

    await asyncio.gather(*(worker(c) for c in chunks))


# ------------------------------------------------------------
# 报告
# ------------------------------------------------------------

def chunk_counts(note: NoteState) -> dict:
    counts = {"total": len(note.chunks), "api": 0, "cache": 0, "skip": 0,
              "empty": 0, "failed": 0, "deferred": 0}
    for c in note.chunks:
        if c.action == "api":
            counts["api"] += 1
        elif c.action == "cache":
            counts["cache"] += 1
        elif c.action in counts:
            counts[c.action] += 1
    return counts


def build_report(notes: list[NoteState], cfg: dict, system_prompt: str, model: str,
                 stats: dict, dry_run: bool, elapsed: float,
                 ledger_path: Path) -> str:
    lines: list[str] = []
    lines.append("笔记顺序精修运行报告")
    lines.append(f"时间：{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    lines.append(f"模式：{'dry-run 预览（未调 API、未写任何文件）' if dry_run else '正式运行'}")
    lines.append(f"模型：{model}")
    lines.append(f"接口：{cfg['api'].get('base_url') or 'OpenAI 官方默认地址'}")
    lines.append(f"账本：{ledger_path}")
    lines.append("")
    lines.append("系统提示词：")
    lines.append(system_prompt)
    lines.append("")

    grand = {"notes": len(notes), "chunks": 0, "api": 0, "cache": 0, "skip": 0,
             "empty": 0, "failed": 0, "deferred": 0, "written": 0, "backups": 0}
    for note in notes:
        lines.append(f"◆ {note.path}")
        if note.read_error:
            lines.append(f"  [读取失败] {note.read_error}")
            lines.append("")
            continue
        if note.no_h3:
            lines.append("  [未处理] 未发现三级标题（###），未切分、未修改")
            lines.append("")
            continue
        counts = chunk_counts(note)
        grand["chunks"] += counts["total"]
        grand["written"] += 1 if note.merged_written else 0
        grand["backups"] += 1 if note.backup_path else 0
        for k in ("api", "cache", "skip", "empty", "failed", "deferred"):
            grand[k] += counts[k]
        lines.append(f"  分块 {counts['total']} 个 | "
                     f"{'将调用 API' if dry_run else 'API 成功'} {counts['api']} | "
                     f"{'缓存可用' if dry_run else '缓存复用'} {counts['cache']} | "
                     f"已处理跳过 {counts['skip']} | "
                     f"空分块 {counts['empty']} | 失败 {counts['failed']} | "
                     f"延后 {counts['deferred']}")
        if note.manifest_path is not None:
            lines.append(f"  清单：{note.manifest_path}")
            lines.append(f"  分块目录：{note.manifest_path.parent / 'chunks'}")
        if note.merged_written:
            lines.append(f"  已覆盖写回原笔记（字符 {note.before_chars} → {note.after_chars}）")
            if note.backup_path:
                lines.append(f"  备份：{note.backup_path}")
        else:
            if note.write_error:
                lines.append(f"  [写回失败] {note.write_error}")
                if note.restored and note.backup_path:
                    lines.append(f"  [已还原] {note.backup_path}")
            elif counts["api"] or counts["cache"] or counts["skip"] or counts["empty"]:
                lines.append("  拼装结果与原文一致或无有效修改，未覆盖原笔记、未创建备份")
            else:
                lines.append("  无有效修改，未覆盖原笔记、未创建备份")
        for c in note.chunks:
            if c.action == "failed":
                lines.append(f"  [失败] chunk_{c.cid:04d} {c.heading_path}：{c.error}")
            elif c.action == "deferred":
                lines.append(f"  [延后] chunk_{c.cid:04d} {c.heading_path}（受 --limit 限制）")
        lines.append("")

    lines.append("汇总：")
    lines.append(f"  笔记 {grand['notes']} 篇 | 分块 {grand['chunks']} 个 | "
                 f"{'将调用 API' if dry_run else 'API 成功'} {grand['api']} | "
                 f"{'缓存可用' if dry_run else '缓存复用'} {grand['cache']} | "
                 f"已处理跳过 {grand['skip']} | 空分块 {grand['empty']} | "
                 f"失败 {grand['failed']} | 延后 {grand['deferred']} | "
                 f"覆盖写回 {grand['written']} 篇 | 备份 {grand['backups']} 份")
    if dry_run:
        lines.append(f"  将调用 API {stats['calls']} 次 | 缓存可用 {stats['cache_hits']} 块 | "
                     f"耗时 {elapsed:.1f} 秒")
    else:
        lines.append(f"  API 调用 {stats['calls']} 次 | 输入 tokens {stats['prompt_tokens']} | "
                     f"输出 tokens {stats['completion_tokens']} | 耗时 {elapsed:.1f} 秒")
    lines.append("")
    return "\n".join(lines)


# ------------------------------------------------------------
# 主流程
# ------------------------------------------------------------

def collect_inputs(args: list[str]) -> list[Path]:
    files: list[Path] = []
    seen: set[str] = set()
    for arg in args:
        p = Path(arg)
        if p.is_dir():
            found = sorted(p.glob("*.md"))
            if not found:
                print(f"[提醒] 目录下没有 .md 文件：{p}")
            targets = found
        elif p.is_file():
            if p.suffix.lower() != ".md":
                raise RefineError(1, f"只支持 .md 笔记文件：{p}")
            targets = [p]
        else:
            raise RefineError(1, f"输入不存在：{p}")
        for t in targets:
            key = str(t.resolve())
            if key not in seen:
                seen.add(key)
                files.append(t.resolve())
    if not files:
        raise RefineError(1, "没有可处理的笔记文件")
    return files


def note_workdir(out_dir: Path, note_path: Path) -> Path:
    stem = re.sub(r"[^0-9A-Za-z._-]+", "_", note_path.stem)[:48] or "note"
    key = f"{stem}-{sha256_text(str(note_path.resolve()))[:8]}"
    return out_dir / "notes" / key


def run(args) -> int:
    if sys.version_info < (3, 11):
        raise RefineError(3, "需要 Python 3.11+（tomllib）；"
                              f"当前解释器：{sys.executable}")
    start = time.monotonic()
    cfg = load_config(args.config)
    validate_config(cfg)
    system_prompt = resolve_system_prompt(cfg)
    model = str(cfg["model"].get("name") or "").strip()

    out_dir = Path(str(cfg["output"]["dir"]))
    ledger_path = out_dir / str(cfg["output"]["cache"])
    report_path = out_dir / str(cfg["output"]["report"])
    backup_dir = Path(str(cfg["output"]["backup_dir"]))

    files = collect_inputs(args.inputs)
    notes: list[NoteState] = []
    for p in files:
        try:
            note = read_note(p)
        except (OSError, UnicodeDecodeError) as e:
            print(f"[失败] 读取笔记失败：{p}：{e}")
            notes.append(NoteState(path=p, read_error=str(e)))
            continue
        except RefineError as e:
            print(f"[失败] {e.message}")
            notes.append(NoteState(path=p, read_error=e.message))
            continue
        workdir = None if args.dry_run else note_workdir(out_dir, p)
        note.workdir = workdir
        split_note(note, int(cfg["run"]["context_chars"]), workdir)
        notes.append(note)

    ledger_rows = load_ledger(ledger_path)
    for note in notes:
        if note.read_error or note.no_h3:
            continue
        if not args.dry_run:
            try:
                prepare_artifacts(note)
            except OSError as e:
                note.write_error = f"准备分块文件失败：{e}"
                for c in note.chunks:
                    c.action = "failed"
                    c.error = note.write_error
                print(f"[失败] 准备分块文件失败：{note.path}：{e}")
                continue
        for chunk in note.chunks:
            classify_chunk(chunk, ledger_rows, args.force, system_prompt, model,
                           float(cfg["run"]["max_growth_ratio"]))

    # 需要调用 API 的分块按输入与分块顺序截取 --limit
    pending = [c for note in notes for c in note.chunks if c.action == "api"]
    if args.limit and args.limit > 0 and len(pending) > args.limit:
        for c in pending[args.limit:]:
            c.action = "deferred"
        pending = pending[:args.limit]

    stats = {"calls": len(pending), "failed": 0, "prompt_tokens": 0,
             "completion_tokens": 0, "cache_hits": 0}
    for note in notes:
        for c in note.chunks:
            if c.action == "cache":
                stats["cache_hits"] += 1

    if args.dry_run:
        print(f"[预览] 共 {len(files)} 篇笔记，"
              f"{sum(len(n.chunks) for n in notes)} 个分块，"
              f"将调用 API {len(pending)} 次，缓存可用 {stats['cache_hits']} 块")
    else:
        # 非 dry-run：账本命中的块直接写回分块小文件
        for note in notes:
            if note.read_error or note.no_h3:
                continue
            for chunk in note.chunks:
                if chunk.action != "cache":
                    continue
                try:
                    assert chunk.file_path is not None
                    atomic_write_text(chunk.file_path, chunk.output_text)
                    chunk.written = True
                    chunk.changed = chunk.output_text != chunk.source_text
                    append_ledger(ledger_path, [make_row(chunk, model, written=True)])
                except OSError as e:
                    chunk.action = "failed"
                    chunk.error = f"写入分块失败：{e}"
                    chunk.written = False
                    print(f"[失败] 写入分块失败：{chunk.note.path} · "
                          f"chunk_{chunk.cid:04d}：{e}")
        if pending:
            openai_mod = ensure_openai()
            api_key = resolve_api_key(cfg)
            client = make_client(openai_mod, cfg, api_key)
            print(f"[任务] 需调用 API {len(pending)} 次，"
                  f"并发 {cfg['run']['max_concurrency']}，模型 {model}")
            interrupted = False
            try:
                asyncio.run(fetch_chunks(pending, cfg, client, system_prompt,
                                         model, stats, ledger_path))
            except KeyboardInterrupt:
                interrupted = True
                stats["failed"] += 1
                print("\n[中断] 已处理的分块已写入并记入账本，下次可续跑。")
            except Exception as e:
                interrupted = True
                stats["failed"] += 1
                print(f"[失败] 批量调用中断：{type(e).__name__}: {e}")
            if interrupted:
                for c in pending:
                    if c.action == "api" and not c.written:
                        c.action = "failed"
                        c.error = c.error or "批量调用中断，未完成"
        for note in notes:
            if note.read_error or note.no_h3:
                continue
            if note.write_error:
                continue
            changed = any(c.changed for c in note.chunks)
            if not changed:
                continue
            merged, merge_err = merge_note(note)
            if merge_err is not None or merged is None:
                note.write_error = f"拼装校验失败：{merge_err}"
                print(f"[失败] 拼装校验失败：{note.path}：{merge_err}")
                continue
            if merged == note.raw:
                continue
            try:
                write_note_with_backup(note, merged, backup_dir)
                print(f"[写回] {note.path.name}：已覆盖原笔记；"
                      f"备份 {note.backup_path}")
            except RefineError as e:
                note.write_error = e.message
                print(f"[失败] {e.message}")
            except OSError as e:
                note.write_error = f"写回失败：{e}"
                print(f"[失败] 写回原笔记失败：{note.path}：{e}")

    elapsed = time.monotonic() - start
    report = build_report(notes, cfg, system_prompt, model, stats,
                          args.dry_run, elapsed, ledger_path)
    if args.dry_run:
        print("")
        print(report.rstrip())
        print("[提示] dry-run 未调用 API、未写任何文件。")
        return 0

    try:
        out_dir.mkdir(parents=True, exist_ok=True)
        report_path.write_text(report, encoding="utf-8")
        print("")
        print(report[report.index("汇总："):].rstrip())
        print(f"[报告] {report_path}")
    except OSError as e:
        print(f"[失败] 报告写入失败：{report_path}：{e}")

    bad = any(n.read_error or n.no_h3 or n.write_error for n in notes)
    bad = bad or any(c.action in ("failed", "deferred")
                     for n in notes for c in n.chunks)
    return 2 if bad else 0


def main() -> int:
    global AUTO_INSTALL
    for stream in (sys.stdout, sys.stderr):
        if stream and hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")

    parser = argparse.ArgumentParser(
        description="按三级标题切分 markdown 笔记，批量调用 OpenAI 兼容文本接口精修顺序并拼回原结构")
    parser.add_argument("inputs", nargs="*",
                        help="笔记 .md 文件或目录（目录处理其下全部 .md，不递归）")
    parser.add_argument("--config",
                        help="TOML 配置路径（省略时读取 <project_root>/ai/RationisVolume/refine.toml，不存在则用内建默认值）")
    parser.add_argument("--init-config", nargs="?", const=str(DEFAULT_CONFIG_PATH), metavar="路径",
                        help=f"生成或覆盖配置模板后退出（默认 {DEFAULT_CONFIG_PATH}）")
    parser.add_argument("--dry-run", action="store_true",
                        help="只解析、切分与分类，输出预览报告；不调 API、不写任何文件")
    parser.add_argument("--limit", type=int, default=0,
                        help="本次最多调用 API 的分块数（0 为不限）")
    parser.add_argument("--force", action="store_true",
                        help="忽略账本跳过逻辑，全部分块重新处理")
    parser.add_argument("--no-auto-install", action="store_true",
                        help="缺少依赖库时不自动安装")
    parser.add_argument("--install-deps", action="store_true",
                        help="只安装依赖后退出")
    args = parser.parse_args()

    if args.no_auto_install:
        AUTO_INSTALL = False

    if args.limit < 0:
        print("[失败] --limit 不能为负数")
        return 1

    if args.init_config is not None:
        target = Path(args.init_config)
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(CONFIG_TEMPLATE, encoding="utf-8")
        except OSError as e:
            print(f"[失败] 无法写入配置模板：{target}：{e}")
            return 1
        print(f"[完成] 配置模板已生成或覆盖：{target}")
        print("       请修改 [api] base_url / api_key_env、[model] name 与 [prompt] system，"
              "并配置密钥环境变量后运行。")
        return 0

    if args.install_deps:
        try:
            ensure_openai()
        except RefineError as e:
            print(f"[失败] {e.message}")
            return e.code
        print("[完成] 依赖已就绪。")
        return 0

    if not args.inputs:
        parser.print_help()
        print("\n[失败] 请提供至少一个笔记文件或目录")
        return 1

    try:
        return run(args)
    except RefineError as e:
        print(f"[失败] {e.message}")
        return e.code
    except KeyboardInterrupt:
        print("\n[中断] 已取消；账本支持下次续跑。")
        return 2


if __name__ == "__main__":
    sys.exit(main())
