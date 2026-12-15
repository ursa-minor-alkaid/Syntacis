#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
atomize.py —— 阶段二原子化：chunks.jsonl → compiled/<序号>.md

为什么要有这一层
----------------
逐块手写笔记依赖对话上下文，块一多就漂移：术语不统一、概念粒度忽粗忽细。
这里把原子化变成确定性脚本：每块独立请求、并发受控、结果落账本、字段由代码注入。

它做三件事
----------
1. 调 OpenAI 兼容接口，把每个块拆成核心实体（单字段 atom）；system 只放静态规则以命中 Prompt 缓存。
2. 结果写进账本 atomize_cache.jsonl，按块幂等：重跑跳过已完成块，块指纹变了自动重抽。
3. 编译成按讲义序号分组的 compiled/<前缀>.md 核心实体清单，并做本地自检写进报告。

用法
----
    python atomize.py --init-config atomize.toml
    python atomize.py ai/machina/chunks/chunks.jsonl --config atomize.toml
    python atomize.py ai/machina/chunks/chunks.jsonl --config atomize.toml --limit 5

退出码：0 = 全部成功；1 = 有失败块；2 = 输入/配置/依赖问题。
"""

from __future__ import annotations

import argparse
import asyncio
import copy
import hashlib
import json
import os
import re
import sys
import time
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

from pydantic import ConfigDict, Field, ValidationError, create_model

try:
    import tomllib
except ModuleNotFoundError:
    tomllib = None

SKILL_ROOT = Path(__file__).resolve().parents[1]

# 账本指纹里带上 schema 版本：字段改动后旧账本自动失效，避免复用旧格式原子
ATOM_SCHEMA_VERSION = "atom-v2"

DEFAULT_CONFIG: dict = {
    "api": {
        "base_url": "",
        "api_key_env": "OPENAI_API_KEY",
        "timeout": 120.0,
        "max_retries": 3,
        "backoff_base": 1.5,
        "backoff_cap": 30.0,
        "structured_mode": "json_schema",
    },
    "model": {
        "main": "",
        "temperature": 0.2,
        "max_output_tokens": 2000,
    },
    "run": {
        "max_concurrency": 8,
        "min_visible_chars": 25,
        "json_repair_attempts": 2,
        "max_atoms_warn": 12,
        "atom_min_chars": 2,
        "atom_max_chars": 24,
    },
    "course": {
        "course_name": "",
    },
    "prompt": {
        "system": "",
    },
    "cost": {
        "input_per_mtok": 0.0,
        "output_per_mtok": 0.0,
    },
    "output": {
        "dir": "ai/machina/atomize",
        "cache": "atomize_cache.jsonl",
        "report": "atomize-report.txt",
        "compiled_dir": "ai/machina/compiled",
        "jsonl_dir": "",
    },
}

CONFIG_TEMPLATE = '''# atomize 配置模板
# 阶段二原子化。只改 [api]、[model]、[course]，其余默认值可以直接跑。

# ───────────── 接口与密钥 ─────────────
[api]
base_url = ""                    # 空则用 OpenAI 官方地址；中转或本地模型填完整的 /v1 地址
api_key_env = "OPENAI_API_KEY"   # 只读环境变量，配置文件里不写明文密钥
timeout = 120.0                  # 单次请求超时（秒）
max_retries = 3                  # 429 / 5xx / 超时的重试次数
backoff_base = 1.5               # 指数退避基数：第 n 次重试等 backoff_base 的 n 次方秒
backoff_cap = 30.0               # 单次退避上限（秒）
structured_mode = "json_schema"  # json_schema（OpenAI 系）／json_object（DeepSeek 等不支持 strict 的模型）

# ───────────── 模型 ─────────────
[model]
main = "gpt-4o-mini"   # 批量原子化用
temperature = 0.2
max_output_tokens = 2000   # 设为 0 则不传 max_tokens（部分新模型不接受该参数）

# ───────────── 运行参数 ─────────────
[run]
max_concurrency = 8          # 并发请求数，遇到 429 就往下调
min_visible_chars = 25       # 块可见字数低于此值直接记过短跳过，不调接口
json_repair_attempts = 2     # 解析或 Schema 校验失败后，带错误信息重问的次数
max_atoms_warn = 12          # 单块原子数超过此值时在报告里提示，不截断
atom_min_chars = 2           # 单条 atom 的最短字符数，低于此值在自检里提示
atom_max_chars = 24          # 单条 atom 的最长字符数，超过此值在自检里提示

# ───────────── 课程元信息（写进 system，影响 Prompt 缓存命中的稳定性）─────────────
[course]
course_name = ""   # 课程名，例如 免疫学；只作术语语境提示

# ───────────── 提示词外置覆盖 ─────────────
[prompt]
system = ""   # 可选：系统提示词文件路径，填了就整份覆盖内建版本

# ───────────── 费用估算（只用于报告，不参与流程）─────────────
[cost]
input_per_mtok = 0.0    # 每百万输入 Token 的单价，货币单位自定
output_per_mtok = 0.0   # 每百万输出 Token 的单价

# ───────────── 输出 ─────────────
[output]
dir = "ai/machina/atomize"          # 账本、报告所在目录，相对当前工作目录（一般即项目根），不存在会自动新建
cache = "atomize_cache.jsonl"       # 账本，断点续跑靠它
report = "atomize-report.txt"
compiled_dir = "ai/machina/compiled"  # 主产物：每讲一个 <序号>.md 核心实体清单
jsonl_dir = ""                      # 可选：完整原子 JSONL 目录（含 id 与溯源字段）；留空不写
'''

# ══════════════════════════ 文本处理 ══════════════════════════

HTML_CONTAINER_RE = re.compile(r"<(svg|style|script)\b[^>]*>.*?</\1\s*>", re.I | re.S)
HTML_COMMENT_RE = re.compile(r"<!--.*?-->", re.S)
MD_IMAGE_RE = re.compile(r"!\[[^\]]*\]\([^)]+\)")
_TAG_NAMES = (
    "img|mark|b|i|u|s|em|strong|sub|sup|span|a|font|center|kbd|small|del|ins|"
    "figure|figcaption|details|summary|table|thead|tbody|tfoot|tr|td|th|p|div|"
    "video|audio|source|br|hr|li|ul|ol|dl|dt|dd|blockquote|pre|code|h[1-6]"
)
HTML_TAG_RE = re.compile(rf"</?(?:{_TAG_NAMES})\b[^>]*>", re.I)
HTML_BREAK_RE = re.compile(
    r"<br\s*/?>|<hr\s*/?>|</(?:p|div|td|th|li|tr|h[1-6])\s*>", re.I)


def strip_html_visible(text: str) -> str:
    """与另外三个脚本同一套脱壳规则：容器整体丢弃，块级标签换空格，行内标签只脱外壳。"""
    t = HTML_COMMENT_RE.sub("", text or "")
    t = HTML_CONTAINER_RE.sub("", t)
    t = MD_IMAGE_RE.sub("", t)
    t = HTML_BREAK_RE.sub(" ", t)
    return HTML_TAG_RE.sub("", t)


def visible_len(text: str) -> int:
    return len(strip_html_visible(text).strip())


def chunk_visible(chunk: dict) -> int:
    """优先用 chunk_notes 记的 n_visible_chars；老索引没有这个键时本地算一次。"""
    raw = chunk.get("n_visible_chars")
    if raw is not None:
        try:
            return max(0, int(raw))
        except (TypeError, ValueError):
            pass
    return visible_len(chunk.get("text", ""))


def text_sha1(text: str) -> str:
    return hashlib.sha1((text or "").encode("utf-8")).hexdigest()


def chunk_fingerprint(chunk: dict) -> str:
    """块指纹：schema 版本、正文、重叠上下文与表格角色任一变化都重抽，避免旧缓存误导。"""
    payload = "\n".join([
        ATOM_SCHEMA_VERSION,
        str(chunk.get("text") or ""),
        str(chunk.get("prev_context") or ""),
        str(chunk.get("table_role") or "none"),
    ])
    return text_sha1(payload)


# ══════════════════════════ 配置 ══════════════════════════

def deep_merge(base: dict, extra: dict) -> dict:
    out = copy.deepcopy(base)
    for k, v in (extra or {}).items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = deep_merge(out[k], v)
        else:
            out[k] = copy.deepcopy(v)
    return out


def load_config(path: str | None) -> dict:
    cfg = copy.deepcopy(DEFAULT_CONFIG)
    if not path:
        return cfg
    p = Path(path)
    if not p.exists():
        sys.exit(f"配置文件不存在：{path}（先用 --init-config 生成）")
    text = p.read_text(encoding="utf-8")
    if p.suffix.lower() == ".json":
        return deep_merge(cfg, json.loads(text))
    if tomllib is None:
        sys.exit("Python < 3.11 不支持 TOML，请改用 .json 配置或升级 Python")
    return deep_merge(cfg, tomllib.loads(text))


# ══════════════════════════ 响应 Schema ══════════════════════════

def build_atom_model() -> type:
    """每个原子 = 一个核心实体；全部字段必填、禁止多余键。"""
    fields: dict[str, Any] = {
        "atom": (str, Field(description="核心实体名词短语，2 到 24 字，一条只写一个实体")),
    }
    return create_model("AtomItem", __config__=ConfigDict(extra="forbid"), **fields)


def build_extraction_model(atom_model: type) -> type:
    return create_model(
        "ChunkAtoms",
        __config__=ConfigDict(extra="forbid"),
        atoms=(list[atom_model], Field(description="本块拆出的原子列表")),
        no_atom_reason=(str, Field(description="atoms 为空时写明原因，非空时写空串")),
    )


# ══════════════════════════ 提示词 ══════════════════════════

SYSTEM_TEMPLATE = '''你是课程笔记的核心实体抽取器。每次只处理一个文本块，把块里值得回查的概念与对象列成实体清单。

【输出形状】
只输出一个 JSON 对象，结构为 {"atoms": [{"atom": "..."}], "no_atom_reason": "..."}。
atoms 为空时，no_atom_reason 写明这一块为什么抽不出实体；atoms 非空时，no_atom_reason 写空字符串。

【atom 规则】
atom 是核心实体名词短语，2 到 24 字，读者靠它就能判断这块讲了什么。
一条 atom 只写一个实体；并列多个主体时拆成多条，不要用逗号或顿号串在一条里。
只写名词短语：术语、分子名、细胞名、结构名、过程名、方法名、指标名或规律名。
不写断言句与动词短语，不写「X 如何如何」的完整句子，结尾不加句号。
不写「本块介绍」「上述内容」这类指代与空壳表述。
允许概括性概念标签，不必逐字出自原文；但英文术语、分子名、基因名、药物名与数值必须沿用原文写法。
不得凭空造原文没有的专有名词、缩写或数字。

【抽取范围】
只从 <extract_target> 抽，不用外部知识补全，不猜图。
优先抽被定义、被比较、被解释或反复出现的对象；一带而过的举例与修饰语可以略去。
一块通常 1 到 10 条，同一块内不要重复同一个实体。

【跳过】
孤立的图示标签、单独的动作词（如 迁移、增殖）与无信息量的通用词（如 细胞、蛋白质、结果）跳过。
课堂练习规则、作业与展示排期、课程更名、学时说明等教学事务忽略。
整块只有这类内容时返回空 atoms，并在 no_atom_reason 说明。

【表格】
表格块照常抽实体，覆盖表头与行首的主体。
清单型长表（临床试验注册表、文献清单）不逐行抄 NCT 编号、医院名与预计入组数，只抽这类表在讲的对象类别。

【课程】
__COURSE__
'''

FEWSHOT = '''
【正例｜单实体名词短语】
块原文：树突状细胞（dendritic cell, DC）摄取抗原后经淋巴管迁移至引流淋巴结，将抗原肽-MHC 复合物呈递给初始 T 细胞。没有淋巴引流的组织不通过这条路径启动适应性免疫应答。
输出：
{"atoms":[{"atom":"树突状细胞"},{"atom":"抗原肽-MHC 复合物"},{"atom":"初始 T 细胞"},{"atom":"淋巴引流"}],"no_atom_reason":""}

【正例｜多主体拆条】
块原文：TCR-T 识别 MHC-肽复合物，适合胞内抗原；CAR-T 识别表面抗原，适合表面抗原。
输出：
{"atoms":[{"atom":"TCR-T"},{"atom":"CAR-T"},{"atom":"MHC-肽复合物"},{"atom":"表面抗原"}],"no_atom_reason":""}

【反例｜写成断言句】
{"atom":"树突状细胞把抗原带到引流淋巴结"} 是句子而不是实体，应只留「树突状细胞」。

【反例｜一条塞多个实体】
{"atom":"TCR-T,CAR-T"} 并列主体必须拆成两条。

【反例｜造原文没有的术语】
原文只写「剪接」，却输出 {"atom":"剪接体组装调控网络"}，属于脑补。
'''


@dataclass
class Prompts:
    system: str
    extraction_model: type
    atom_model: type
    response_format: dict | None


def load_prompt_override(path: str) -> str:
    p = Path(path)
    if not p.exists():
        sys.exit(f"提示词文件不存在：{path}")
    return p.read_text(encoding="utf-8").strip()


def _course_hint(cfg: dict) -> str:
    course = str(cfg["course"].get("course_name") or "").strip()
    if course:
        return f"本批课程：{course}。术语优先沿用课程原文写法，不要自造同义改写。"
    return "术语优先沿用原文写法，不要自造同义改写。"


def build_system_prompt(cfg: dict, schema: dict) -> str:
    override = str(cfg["prompt"].get("system") or "").strip()
    if override:
        base = load_prompt_override(override)
    else:
        base = SYSTEM_TEMPLATE.replace("__COURSE__", _course_hint(cfg)) + FEWSHOT
    if cfg["api"]["structured_mode"] == "json_object":
        base += ("\n\n【JSON Schema】\n只输出符合下面 Schema 的 JSON 对象，不要输出多余字段，"
                 "不要 Markdown 代码围栏：\n" + json.dumps(schema, ensure_ascii=False))
    return base


def build_prompts(cfg: dict) -> Prompts:
    atom_model = build_atom_model()
    extraction_model = build_extraction_model(atom_model)
    schema = extraction_model.model_json_schema()
    mode = str(cfg["api"].get("structured_mode") or "json_schema").lower()
    if mode not in ("json_schema", "json_object"):
        sys.exit(f"api.structured_mode 只能是 json_schema 或 json_object，当前为「{mode}」")
    if mode == "json_schema":
        response_format: dict | None = {
            "type": "json_schema",
            "json_schema": {"name": "chunk_atoms", "strict": True, "schema": schema},
        }
    else:
        response_format = {"type": "json_object"}
    system = build_system_prompt(cfg, schema)
    return Prompts(system=system,
                   extraction_model=extraction_model,
                   atom_model=atom_model,
                   response_format=response_format)


def build_user_prompt(chunk: dict) -> str:
    order = int(chunk.get("order", 0) or 0)
    lines = [
        "【块元信息】",
        f"doc: {chunk.get('doc', '')}",
        f"section_path: {chunk.get('section_path', '')}",
        f"heading: {chunk.get('heading', '')}",
        f"table_role: {chunk.get('table_role', 'none')}",
        f"块序号: {order + 1}",
        "",
    ]
    lines += ["<extract_target>", chunk.get("text", ""), "</extract_target>"]
    return "\n".join(lines)


# ══════════════════════════ 客户端与调用 ══════════════════════════

def make_client(cfg: dict):
    try:
        from openai import AsyncOpenAI
    except ModuleNotFoundError:
        sys.exit("缺少依赖 openai：先执行 pip install openai")
    env_name = str(cfg["api"].get("api_key_env") or "OPENAI_API_KEY")
    key = os.environ.get(env_name, "").strip()
    if not key:
        sys.exit(f"环境变量 {env_name} 为空：先设置密钥，不要在配置文件里写明文")
    kwargs: dict[str, Any] = {
        "api_key": key,
        "timeout": float(cfg["api"]["timeout"]),
        "max_retries": 0,          # 重试逻辑在本脚本里，交给 SDK 会重复放大请求
    }
    base = str(cfg["api"].get("base_url") or "").strip()
    if base:
        kwargs["base_url"] = base
    return AsyncOpenAI(**kwargs)


def _retryable(exc: Exception) -> bool:
    status = getattr(exc, "status_code", None)
    if status is None:
        status = getattr(exc, "status", None)
    if isinstance(status, int):
        return status in (408, 409, 425, 429, 500, 502, 503, 504)
    name = type(exc).__name__.lower()
    return any(k in name for k in ("timeout", "connection", "ratelimit", "internalserver", "apiconnection"))


def _content_of(resp: Any) -> str:
    choices = getattr(resp, "choices", None) or []
    if not choices:
        return ""
    message = getattr(choices[0], "message", None)
    return getattr(message, "content", "") or ""


def _usage_of(resp: Any) -> tuple[int, int]:
    usage = getattr(resp, "usage", None)
    if usage is None:
        return 0, 0
    try:
        return int(getattr(usage, "prompt_tokens", 0) or 0), int(getattr(usage, "completion_tokens", 0) or 0)
    except (TypeError, ValueError):
        return 0, 0


async def call_model(client: Any, cfg: dict, model: str, messages: list[dict],
                     response_format: dict | None) -> tuple[str, int, int]:
    retries = max(0, int(cfg["api"]["max_retries"]))
    base = max(1.0, float(cfg["api"]["backoff_base"]))
    cap = max(1.0, float(cfg["api"]["backoff_cap"]))
    params: dict[str, Any] = {
        "model": model,
        "messages": messages,
        "temperature": float(cfg["model"]["temperature"]),
    }
    max_out = int(cfg["model"]["max_output_tokens"])
    if max_out > 0:
        params["max_tokens"] = max_out
    if response_format:
        params["response_format"] = response_format

    attempt = 0
    while True:
        try:
            resp = await client.chat.completions.create(**params)
        except Exception as exc:                     # noqa: BLE001 网络与协议异常都要分类
            if attempt >= retries or not _retryable(exc):
                raise
            await asyncio.sleep(min(cap, base ** (attempt + 1)))
            attempt += 1
            continue
        prompt_tokens, completion_tokens = _usage_of(resp)
        return _content_of(resp), prompt_tokens, completion_tokens


def parse_payload(text: str) -> Any:
    t = (text or "").strip()
    if not t:
        raise ValueError("模型返回空内容")
    if t.startswith("```"):
        t = re.sub(r"^```[A-Za-z0-9_-]*\s*", "", t)
        t = re.sub(r"\s*```$", "", t).strip()
    return json.loads(t)


def format_validation_error(exc: Exception) -> str:
    if isinstance(exc, ValidationError):
        lines = []
        for err in exc.errors()[:8]:
            loc = ".".join(str(x) for x in err.get("loc", ()))
            lines.append(f"- {loc}: {err.get('msg', '')}")
        return "\n".join(lines)
    return f"{type(exc).__name__}: {exc}"


# ══════════════════════════ 结果与统计 ══════════════════════════

@dataclass
class ChunkResult:
    chunk_id: str
    status: str
    atoms: list[dict] = field(default_factory=list)
    no_atom_reason: str = ""
    model: str = ""
    prompt_tokens: int = 0
    completion_tokens: int = 0
    latency_ms: int = 0
    attempts: int = 0
    error: str = ""


@dataclass
class SelfCheck:
    shape_bad: list[tuple[str, str]] = field(default_factory=list)
    missing_chunk: list[tuple[str, str]] = field(default_factory=list)
    ungrounded: list[tuple[str, str]] = field(default_factory=list)
    token_checked: int = 0
    zero_chunks: list[tuple[str, str]] = field(default_factory=list)
    overfull: list[tuple[str, int]] = field(default_factory=list)
    max_per_chunk: int = 0


@dataclass
class Stats:
    total: int = 0
    reused: int = 0
    processed: int = 0
    ok: int = 0
    empty: int = 0
    skipped: int = 0
    failed: int = 0
    atoms: int = 0
    run_atoms: int = 0
    deduped: int = 0
    source_visible_chars: int = 0
    compiled_chars: int = 0
    prompt_tokens: int = 0
    completion_tokens: int = 0
    atom_files: list[str] = field(default_factory=list)
    failed_items: list[tuple[str, str]] = field(default_factory=list)
    empty_items: list[tuple[str, str]] = field(default_factory=list)
    self_check: SelfCheck = field(default_factory=SelfCheck)

    def add_tokens(self, prompt_tokens: int, completion_tokens: int) -> None:
        self.prompt_tokens += prompt_tokens
        self.completion_tokens += completion_tokens


# ══════════════════════════ 账本 ══════════════════════════

class Ledger:
    """追加写，读取时同一个 chunk_id 取最后一行；崩溃后重启按最后一行恢复。"""

    def __init__(self, path: Path, cache: dict[str, dict]):
        self.path = path
        self.cache = cache
        self.lock = asyncio.Lock()

    async def add(self, result: ChunkResult, chunk: dict) -> None:
        row = {
            "chunk_id": result.chunk_id,
            "schema": ATOM_SCHEMA_VERSION,
            "status": result.status,
            "atoms": result.atoms,
            "no_atom_reason": result.no_atom_reason,
            "model": result.model,
            "prompt_tokens": result.prompt_tokens,
            "completion_tokens": result.completion_tokens,
            "latency_ms": result.latency_ms,
            "attempts": result.attempts,
            "text_sha1": text_sha1(chunk.get("text", "")),
            "fingerprint": chunk_fingerprint(chunk),
            "error": result.error,
            "updated_at": datetime.now().strftime("%Y-%m-%dT%H:%M:%S"),
        }
        async with self.lock:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with self.path.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(row, ensure_ascii=False) + "\n")
            self.cache[result.chunk_id] = row


def load_cache(path: Path) -> tuple[dict[str, dict], int]:
    cache: dict[str, dict] = {}
    bad = 0
    if not path.exists():
        return cache, bad
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            row = json.loads(line)
        except json.JSONDecodeError:
            bad += 1
            continue
        if not isinstance(row, dict) or not row.get("chunk_id"):
            bad += 1
            continue
        cache[str(row["chunk_id"])] = row
    return cache, bad


def compact_cache(path: Path) -> None:
    cache, _ = load_cache(path)
    if not cache:
        return
    tmp = path.with_suffix(path.suffix + ".tmp")
    with tmp.open("w", encoding="utf-8") as fh:
        for row in cache.values():
            fh.write(json.dumps(row, ensure_ascii=False) + "\n")
    tmp.replace(path)


# ══════════════════════════ 确定性字段注入 ══════════════════════════

def doc_prefix(doc: str) -> str:
    """讲义序号约定：doc 的第一个 '-' 前是用户自定义的文件序号。"""
    s = str(doc or "").strip()
    return s.split("-", 1)[0] if "-" in s else (s or "doc")


def finalize_atoms(atoms: list[dict], chunk: dict) -> list[dict]:
    """把模型输出压成写盘行：其余字段全部由代码写死。"""
    cid = str(chunk.get("chunk_id", ""))
    doc = str(chunk.get("doc", "") or "")
    order = int(chunk.get("order", 0) or 0)
    section_path = str(chunk.get("section_path", "") or "")
    rows: list[dict] = []
    for idx, atom in enumerate(atoms, 1):
        rows.append({
            "id": f"{cid}-a{idx:02d}",
            "atom": str(atom.get("atom", "") or "").strip(),
            "chunk_id": cid,
            "doc": doc,
            "order": order,
            "section_path": section_path,
        })
    return rows


# ══════════════════════════ 进度 ══════════════════════════

class Progress:
    def __init__(self, total: int, label: str = ""):
        self.total = max(0, total)
        self.done = 0
        self.ok = 0
        self.empty = 0
        self.failed = 0
        self.atoms = 0
        self.tokens = 0
        self.label = label
        self.enabled = sys.stdout.isatty() or os.environ.get("ATOMIZE_PROGRESS") == "1"

    def tick(self, result: ChunkResult) -> None:
        self.done += 1
        if result.status == "ok":
            self.ok += 1
            self.atoms += len(result.atoms)
        elif result.status == "empty":
            self.empty += 1
        elif result.status == "failed":
            self.failed += 1
        self.tokens += result.prompt_tokens + result.completion_tokens
        if not self.enabled:
            return
        line = (f"\r{self.label}[{self.done}/{self.total}] ok {self.ok} | 空 {self.empty} | "
                f"失败 {self.failed} | 原子 {self.atoms} | Token {self.tokens}")
        sys.stdout.write(line)
        sys.stdout.flush()

    def close(self) -> None:
        if self.enabled and self.done:
            sys.stdout.write("\n")
            sys.stdout.flush()


# ══════════════════════════ 抽取 ══════════════════════════

class Runner:
    def __init__(self, cfg: dict, prompts: Prompts, client: Any, ledger: Ledger,
                 cache: dict[str, dict], stats: Stats):
        self.cfg = cfg
        self.prompts = prompts
        self.client = client
        self.ledger = ledger
        self.cache = cache
        self.stats = stats

    async def _ask(self, model: str, messages: list[dict]) -> tuple[Any, str, int, int, int]:
        """调用并校验；解析或 Schema 失败时带错误信息重问，返回 (对象, 原文, 输入, 输出, 次数)。"""
        max_repair = max(0, int(self.cfg["run"]["json_repair_attempts"]))
        attempts = 0
        prompt_tokens = completion_tokens = 0
        while True:
            attempts += 1
            text, pt, ct = await call_model(self.client, self.cfg, model, messages,
                                            self.prompts.response_format)
            prompt_tokens += pt
            completion_tokens += ct
            try:
                payload = parse_payload(text)
                obj = self.prompts.extraction_model.model_validate(payload)
                return obj, text, prompt_tokens, completion_tokens, attempts
            except Exception as exc:                 # noqa: BLE001 JSON 与 Schema 都归一处理
                detail = format_validation_error(exc)
                if attempts > max_repair:
                    raise RuntimeError(f"连续 {attempts} 次输出未通过校验：{detail}") from exc
                messages = list(messages) + [
                    {"role": "assistant", "content": text[:4000]},
                    {"role": "user",
                     "content": "上面的输出无法通过校验：\n" + detail +
                                "\n只输出修正后的 JSON 对象，不要解释，不要代码围栏。"},
                ]

    async def _run_one(self, chunk: dict, model: str, messages: list[dict]) -> ChunkResult:
        cid = str(chunk.get("chunk_id", ""))
        started = time.perf_counter()
        try:
            obj, _text, pt, ct, attempts = await self._ask(model, messages)
        except Exception as exc:                     # noqa: BLE001 单块失败不该拖垮整批
            return ChunkResult(chunk_id=cid, status="failed", model=model,
                               latency_ms=int((time.perf_counter() - started) * 1000),
                               error=f"{type(exc).__name__}: {exc}")
        latency = int((time.perf_counter() - started) * 1000)
        atoms = [a.model_dump() for a in obj.atoms]
        if not atoms:
            return ChunkResult(chunk_id=cid, status="empty", model=model,
                               no_atom_reason=(obj.no_atom_reason or "").strip(),
                               prompt_tokens=pt, completion_tokens=ct,
                               latency_ms=latency, attempts=attempts)
        return ChunkResult(chunk_id=cid, status="ok", model=model,
                           atoms=finalize_atoms(atoms, chunk),
                           prompt_tokens=pt, completion_tokens=ct,
                           latency_ms=latency, attempts=attempts)

    async def run_batch(self, chunks: list[dict]) -> None:
        if not chunks:
            return
        sem = asyncio.Semaphore(max(1, int(self.cfg["run"]["max_concurrency"])))
        progress = Progress(len(chunks), "原子化 ")
        model = str(self.cfg["model"]["main"] or "").strip()
        if not model:
            sys.exit("model.main 为空：在配置里填一个模型名")

        async def worker(chunk: dict) -> None:
            async with sem:
                messages = [
                    {"role": "system", "content": self.prompts.system},
                    {"role": "user", "content": build_user_prompt(chunk)},
                ]
                result = await self._run_one(chunk, model, messages)
                await self.ledger.add(result, chunk)
                self._record(result)
                progress.tick(result)

        await asyncio.gather(*(worker(c) for c in chunks))
        progress.close()

    def _record(self, result: ChunkResult) -> None:
        self.stats.processed += 1
        self.stats.add_tokens(result.prompt_tokens, result.completion_tokens)
        if result.status == "ok":
            self.stats.ok += 1
            self.stats.run_atoms += len(result.atoms)
        elif result.status == "empty":
            self.stats.empty += 1
            self.stats.empty_items.append((result.chunk_id, result.no_atom_reason or "未写原因"))
        elif result.status == "skipped_too_short":
            self.stats.skipped += 1
        else:
            self.stats.failed += 1
            self.stats.failed_items.append((result.chunk_id, result.error))


# ══════════════════════════ 编译 ══════════════════════════

def check_doc_prefixes(chunks: list[dict]) -> dict[str, str]:
    """一个讲义序号前缀只能对应一个 doc；冲突时停止，绝不静默合并。"""
    by_prefix: dict[str, set[str]] = {}
    for chunk in chunks:
        doc = str(chunk.get("doc", "") or "").strip()
        if not doc:
            sys.exit(f"块 {chunk.get('chunk_id', '')} 缺 doc 字段，无法按序号分组")
        by_prefix.setdefault(doc_prefix(doc), set()).add(doc)
    conflicts = {k: sorted(v) for k, v in by_prefix.items() if len(v) > 1}
    if conflicts:
        lines = [f"讲义序号前缀「{k}」对应多个 doc：" + "、".join(v) for k, v in sorted(conflicts.items())]
        sys.exit("序号前缀冲突，未写任何原子文件：\n" + "\n".join(lines)
                 + "\n请保证每个序号只对应一个 Markdown 源文件，或调整文件命名。")
    return {prefix: next(iter(docs)) for prefix, docs in by_prefix.items()}


def norm_atom(text: str) -> str:
    """去重与长度自检用的归一化：去掉标点、空白与符号，只留字母数字与汉字。"""
    return re.sub(r"[\W_]+", "", str(text or "")).lower()


def dedup_atoms(atoms: list[dict]) -> tuple[list[dict], int]:
    """小节内去重：同一 section_path 下归一化后完全相同的 atom 只留首条。"""
    seen: set[tuple[str, str]] = set()
    kept: list[dict] = []
    dropped = 0
    for atom in atoms:
        key = (str(atom.get("section_path") or ""),
               norm_atom(atom.get("atom")))
        if key[1] and key in seen:
            dropped += 1
            continue
        seen.add(key)
        kept.append(atom)
    return kept, dropped


def render_compiled_doc(doc_name: str, atoms: list[dict]) -> str:
    """核心实体清单：## 小节 + 每行一条 - atom。"""
    lines = [f"# {doc_name}", ""]
    current: str | None = None
    for atom in atoms:
        section = str(atom.get("section_path") or "").strip() or "未分组"
        if section != current:
            if current is not None:
                lines.append("")
            lines += [f"## {section}", ""]
            current = section
        lines.append(f"- {str(atom.get('atom') or '').strip()}")
    return "\n".join(lines).rstrip() + "\n"


def _write_jsonl(target: Path, groups: dict[str, list[dict]]) -> None:
    target.mkdir(parents=True, exist_ok=True)
    expected = set()
    for prefix in sorted(groups):
        filename = f"{prefix}.jsonl"
        expected.add(filename)
        with (target / filename).open("w", encoding="utf-8") as fh:
            for atom in groups[prefix]:
                fh.write(json.dumps(atom, ensure_ascii=False) + "\n")
    for path in sorted(target.glob("*.jsonl")):
        if path.is_file() and path.name not in expected:
            path.unlink()


def compile_outputs(chunks: list[dict], cache: dict[str, dict], cfg: dict,
                    compiled_dir: Path, stats: Stats | None = None,
                    dedup: bool = True) -> list[dict]:
    """按讲义序号编译核心实体清单；完整 JSONL 仅在配置 jsonl_dir 时写出。"""
    prefix_docs = check_doc_prefixes(chunks)
    raw: dict[str, list[dict]] = {prefix: [] for prefix in prefix_docs}
    seen: set[str] = set()

    for chunk in chunks:
        cid = str(chunk.get("chunk_id", ""))
        row = cache.get(cid)
        if not row or row.get("status") != "ok":
            continue
        atoms = row.get("atoms") or []
        if not atoms:
            continue
        prefix = doc_prefix(str(chunk.get("doc", "")))
        for atom in atoms:
            atom_id = str(atom.get("id", ""))
            if not atom_id:
                sys.exit(f"块 {cid} 有原子缺 id，账本可能损坏")
            if atom_id in seen:
                sys.exit(f"原子 id 重复：{atom_id}")
            seen.add(atom_id)
            raw[prefix].append(atom)

    groups: dict[str, list[dict]] = {}
    total_deduped = 0
    for prefix in prefix_docs:
        # 同一块内保持模型返回顺序，跨块按 order 排序（稳定排序不改变组内次序）
        atoms = sorted(raw[prefix], key=lambda a: int(a.get("order", 0) or 0))
        if dedup:
            atoms, dropped = dedup_atoms(atoms)
            total_deduped += dropped
        groups[prefix] = atoms

    compiled_dir.mkdir(parents=True, exist_ok=True)
    expected: set[str] = set()
    compiled_chars = 0
    for prefix in sorted(groups):
        filename = f"{prefix}.md"
        expected.add(filename)
        body = render_compiled_doc(prefix_docs[prefix], groups[prefix])
        (compiled_dir / filename).write_text(body, encoding="utf-8")
        compiled_chars += len(body)
    for path in sorted(compiled_dir.glob("*.md")):
        if path.is_file() and path.name not in expected:
            path.unlink()

    jsonl_dir = str(cfg["output"].get("jsonl_dir") or "").strip()
    if jsonl_dir:
        _write_jsonl(Path(jsonl_dir), groups)

    rows = [atom for prefix in sorted(groups) for atom in groups[prefix]]
    if stats is not None:
        stats.atoms = len(rows)
        stats.deduped = total_deduped
        stats.atom_files = sorted(expected)
        stats.compiled_chars = compiled_chars
        stats.source_visible_chars = sum(
            int(chunk.get("n_visible_chars") or 0) for chunk in chunks)
    return rows


def self_check(chunks: list[dict], cache: dict[str, dict], rows: list[dict],
               cfg: dict) -> SelfCheck:
    """编译后本地自检：形状、chunk 归属、专有名词出处、零产出块、单块原子数。"""
    report = SelfCheck()
    chunk_by_id = {str(c.get("chunk_id", "")): c for c in chunks}
    min_chars = int(cfg["run"].get("atom_min_chars", 2) or 0)
    max_chars = int(cfg["run"].get("atom_max_chars", 24) or 0)
    warn_at = int(cfg["run"].get("max_atoms_warn", 12) or 0)
    bad_chars = re.compile(r"[\n、|\[\]。；！？]")
    token_re = re.compile(r"[A-Za-z][A-Za-z0-9\-\.']*|\d+(?:\.\d+)?%?")

    for atom in rows:
        aid = str(atom.get("id", ""))
        cid = str(atom.get("chunk_id", ""))
        text = str(atom.get("atom") or "").strip()
        norm_len = len(norm_atom(text))
        if not text:
            report.shape_bad.append((aid, "atom 为空"))
        elif norm_len < min_chars or (max_chars and norm_len > max_chars):
            report.shape_bad.append((aid, f"长度 {norm_len} 不在 {min_chars} 到 {max_chars}"))
        elif bad_chars.search(text):
            report.shape_bad.append((aid, f"含分隔符或句末标点：{text[:30]}"))

        chunk = chunk_by_id.get(cid)
        if chunk is None:
            report.missing_chunk.append((aid, cid))
            continue
        tokens = token_re.findall(text)
        if not tokens:
            continue
        report.token_checked += 1
        body = str(chunk.get("text") or "").lower()
        missing = [t for t in tokens if t.lower() not in body]
        if missing:
            report.ungrounded.append((aid, "、".join(missing[:6])))

    counts: dict[str, int] = {}
    for chunk in chunks:
        cid = str(chunk.get("chunk_id", ""))
        row = cache.get(cid)
        status = str((row or {}).get("status") or "")
        n = len((row or {}).get("atoms") or []) if status == "ok" else 0
        counts[cid] = n
        if n:
            continue
        if status == "empty":
            report.zero_chunks.append((cid, str((row or {}).get("no_atom_reason") or "零产出")))
        elif status == "skipped_too_short":
            report.zero_chunks.append((cid, "可见字数过短，未调接口"))
        elif status == "failed":
            report.zero_chunks.append((cid, str((row or {}).get("error") or "调用失败")[:120]))
        else:
            report.zero_chunks.append((cid, "账本里没有该块记录"))

    if counts:
        report.max_per_chunk = max(counts.values())
    if warn_at:
        report.overfull = [(cid, n) for cid, n in counts.items() if n > warn_at]
    return report


# ══════════════════════════ 编排 ══════════════════════════

def needs_run(cache: dict[str, dict], chunk: dict, force: bool) -> bool:
    if force:
        return True
    row = cache.get(str(chunk.get("chunk_id", "")))
    if not row:
        return True
    if row.get("status") not in ("ok", "empty", "skipped_too_short"):
        return True
    return row.get("fingerprint") != chunk_fingerprint(chunk)


async def extract_all(chunks: list[dict], cfg: dict, client: Any, out_dir: Path,
                      compiled_dir: Path, force: bool = False, limit: int = 0,
                      only: set[str] | None = None, dedup: bool = True) -> Stats:
    prompts = build_prompts(cfg)
    cache_path = out_dir / cfg["output"]["cache"]
    cache, bad = load_cache(cache_path)
    stats = Stats(total=len(chunks))
    if bad:
        print(f"⚠ 账本里有 {bad} 行无法解析，已跳过")

    pending = [c for c in chunks if needs_run(cache, c, force)]
    stats.reused = len(chunks) - len(pending)
    if only:
        pending = [c for c in pending if str(c.get("chunk_id", "")) in only]
    if limit and limit > 0:
        pending = pending[:limit]

    short: list[dict] = []
    runnable: list[dict] = []
    min_chars = int(cfg["run"]["min_visible_chars"])
    for chunk in pending:
        if chunk_visible(chunk) < min_chars:
            short.append(chunk)
        else:
            runnable.append(chunk)

    ledger = Ledger(cache_path, cache)
    for chunk in short:
        result = ChunkResult(chunk_id=str(chunk.get("chunk_id", "")), status="skipped_too_short",
                             error=f"可见字数 {chunk_visible(chunk)} < {min_chars}")
        await ledger.add(result, chunk)
        stats.skipped += 1

    if runnable:
        runner = Runner(cfg, prompts, client, ledger, cache, stats)
        await runner.run_batch(runnable)

    rows = compile_outputs(chunks, cache, cfg, compiled_dir, stats, dedup=dedup)
    stats.self_check = self_check(chunks, cache, rows, cfg)
    return stats


# ══════════════════════════ 报告 ══════════════════════════

def render_report(stats: Stats, cfg: dict, paths: dict) -> str:
    L = ["═" * 74, "atomize —— 原子化报告", "═" * 74]
    L.append(f"块 {stats.total} 个　复用账本 {stats.reused}　本轮处理 {stats.processed}"
             f"　原子 {stats.atoms} 条（小节内去重 {stats.deduped} 条）")
    L.append(f"ok {stats.ok}　零产出 {stats.empty}　失败 {stats.failed}　过短跳过 {stats.skipped}")
    if stats.ok:
        L.append(f"块均 {stats.run_atoms / max(1, stats.ok):.1f} 条（按本轮成功块计）")
    if stats.source_visible_chars:
        density = stats.atoms / (stats.source_visible_chars / 1000)
        L.append(f"密度：原文可见 {stats.source_visible_chars} 字符 → 原子 {stats.atoms} 条"
                 f"（每千字 {density:.1f} 条）")
    L.append("")
    L.append(f"Token：输入 {stats.prompt_tokens}　输出 {stats.completion_tokens}")
    price_in = float(cfg["cost"].get("input_per_mtok") or 0)
    price_out = float(cfg["cost"].get("output_per_mtok") or 0)
    if price_in or price_out:
        money = stats.prompt_tokens / 1e6 * price_in + stats.completion_tokens / 1e6 * price_out
        L.append(f"费用估算：{money:.4f}（按配置单价）")
    else:
        L.append("费用估算：未配置单价，跳过")

    sc = stats.self_check
    L += ["", "自检："
          f"形状异常 {len(sc.shape_bad)}　chunk 归属异常 {len(sc.missing_chunk)}"
          f"　专有名词无出处 {len(sc.ungrounded)}（含英文或数字的 {sc.token_checked} 条）"
          f"　单块原子最多 {sc.max_per_chunk} 条（提示阈值 {cfg['run']['max_atoms_warn']}）"]
    for label, items in (("形状异常", sc.shape_bad),
                         ("chunk 归属异常", sc.missing_chunk),
                         ("专有名词无出处", sc.ungrounded)):
        if not items:
            continue
        L.append(f"  【{label} {len(items)} 个】")
        for aid, detail in items[:20]:
            L.append(f"    · {aid}：{detail}")
        if len(items) > 20:
            L.append(f"    … 另 {len(items) - 20} 条")

    if stats.failed_items:
        L += ["", f"【失败块 {len(stats.failed_items)} 个】"]
        for cid, err in stats.failed_items[:30]:
            L.append(f"  ✗ {cid}：{err.splitlines()[0][:160] if err else '未知错误'}")
        if len(stats.failed_items) > 30:
            L.append(f"  … 另 {len(stats.failed_items) - 30} 条")
    if stats.empty_items:
        L += ["", f"【零产出块 {len(stats.empty_items)} 个】"]
        for cid, reason in stats.empty_items[:20]:
            L.append(f"  · {cid}：{reason[:120]}")
        if len(stats.empty_items) > 20:
            L.append(f"  … 另 {len(stats.empty_items) - 20} 条")
    if sc.overfull:
        L += ["", f"【单块原子偏多 {len(sc.overfull)} 个（阈值 {cfg['run']['max_atoms_warn']}）】"]
        for cid, n in sc.overfull[:20]:
            L.append(f"  · {cid}：{n} 条")

    L += ["", "产物：",
          f"  {paths.get('compiled', '')}（{len(stats.atom_files)} 个序号 Markdown，主产物）",
          f"  {paths.get('cache', '')}"]
    if paths.get("jsonl"):
        L.append(f"  {paths['jsonl']}（完整 JSONL，含 id 与溯源字段）")
    if stats.atom_files:
        L.append("  " + "、".join(stats.atom_files[:12])
                 + ("…" if len(stats.atom_files) > 12 else ""))
    return "\n".join(L) + "\n"


# ══════════════════════════ CLI ══════════════════════════

def load_chunks(path: Path) -> list[dict]:
    if not path.exists():
        sys.exit(f"块索引不存在：{path}")
    text = path.read_text(encoding="utf-8", errors="replace")
    rows: list[dict] = []
    seen: set[str] = set()
    if path.suffix.lower() == ".jsonl":
        lines = text.splitlines()
        for ln, line in enumerate(lines, 1):
            line = line.strip()
            if not line:
                continue
            try:
                d = json.loads(line)
            except json.JSONDecodeError as e:
                sys.exit(f"块索引第 {ln} 行不是合法 JSON：{e}")
            if not isinstance(d, dict) or not d.get("chunk_id"):
                sys.exit(f"块索引第 {ln} 行缺 chunk_id")
            rows.append(d)
    else:
        data = json.loads(text)
        rows = data if isinstance(data, list) else data.get("chunks", [])
    for d in rows:
        cid = str(d.get("chunk_id"))
        if cid in seen:
            sys.exit(f"chunk_id 重复：{cid}，先重跑 chunk_notes.py")
        seen.add(cid)
    return rows


def _resolve(args: argparse.Namespace, cfg: dict) -> tuple[Path, Path, Path]:
    out_dir = Path(args.out_dir or cfg["output"]["dir"])
    compiled_dir = Path(args.compiled_dir or cfg["output"]["compiled_dir"])
    report = Path(args.report) if args.report else out_dir / cfg["output"]["report"]
    return out_dir, compiled_dir, report


async def _pipeline(args: argparse.Namespace, cfg: dict, chunks: list[dict], client: Any,
                    out_dir: Path, compiled_dir: Path) -> Stats:
    try:
        return await _run_phases(args, cfg, chunks, client, out_dir, compiled_dir)
    finally:
        closer = getattr(client, "close", None)
        if callable(closer):
            try:
                await closer()
            except Exception:                    # noqa: BLE001 关闭失败不影响已产出结果
                pass


async def _run_phases(args: argparse.Namespace, cfg: dict, chunks: list[dict], client: Any,
                      out_dir: Path, compiled_dir: Path) -> Stats:
    dedup = not bool(getattr(args, "no_dedup", False))
    return await extract_all(chunks, cfg, client, out_dir, compiled_dir,
                             force=bool(args.force), limit=int(args.limit or 0),
                             only=set(args.only or []), dedup=dedup)


def main() -> int:
    ap = argparse.ArgumentParser(
        prog="atomize",
        description="阶段二原子化：chunks.jsonl → compiled/<序号>.md 核心实体清单",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="例：python atomize.py chunks/chunks.jsonl --config atomize.toml "
               "--compiled-dir compiled --limit 5")
    ap.add_argument("chunks", nargs="?", help="chunks.jsonl 路径")
    ap.add_argument("--config", help="TOML/JSON 配置")
    ap.add_argument("--init-config", metavar="PATH", help="生成配置模板后退出")
    ap.add_argument("--out-dir", help="账本、报告所在目录")
    ap.add_argument("--compiled-dir", help="核心实体清单主产物目录（每讲一个 <序号>.md）")
    ap.add_argument("--jsonl-dir", help="可选：完整原子 JSONL 输出目录（含 id 与溯源字段）")
    ap.add_argument("--no-dedup", action="store_true", help="关闭小节内去重（调试用）")
    ap.add_argument("--report", help="报告路径")
    ap.add_argument("--limit", type=int, default=0, help="本次只处理前 N 个未完成块")
    ap.add_argument("--only", action="append", metavar="CHUNK_ID",
                    help="只处理指定 chunk_id，可重复；配合 --force 做定点重抽")
    ap.add_argument("--force", action="store_true", help="忽略账本，全部重跑")
    ap.add_argument("--concurrency", type=int, help="覆盖配置里的并发数")
    ap.add_argument("--dry-run", action="store_true", help="只打印计划，不调接口、不写账本")
    args = ap.parse_args()

    if args.init_config:
        Path(args.init_config).write_text(CONFIG_TEMPLATE, encoding="utf-8")
        print(f"已生成配置模板：{args.init_config}")
        return 0

    if not args.chunks:
        ap.error("缺少 chunks.jsonl 路径")

    cfg = load_config(args.config)
    if args.concurrency:
        cfg["run"]["max_concurrency"] = max(1, int(args.concurrency))
    if args.jsonl_dir:
        cfg["output"]["jsonl_dir"] = args.jsonl_dir

    chunks = load_chunks(Path(args.chunks))
    out_dir, compiled_dir, report_path = _resolve(args, cfg)
    prefix_docs = check_doc_prefixes(chunks)

    cache, bad = load_cache(out_dir / cfg["output"]["cache"])
    pending = [c for c in chunks if needs_run(cache, c, args.force)]
    if args.only:
        pending = [c for c in pending if str(c.get("chunk_id", "")) in set(args.only)]
    if args.limit and args.limit > 0:
        pending = pending[:args.limit]

    if args.dry_run:
        print(f"块 {len(chunks)} 个　已缓存 {len(chunks) - len([c for c in chunks if needs_run(cache, c, args.force)])}"
              f"　本次待处理 {len(pending)}")
        print(f"模型 main={cfg['model']['main'] or '未设置'}"
              f"　并发 {cfg['run']['max_concurrency']}"
              f"　结构化 {cfg['api']['structured_mode']}"
              f"　schema {ATOM_SCHEMA_VERSION}")
        if bad:
            print(f"账本有 {bad} 行无法解析")
        files = "、".join(f"{p}.md" for p in sorted(prefix_docs))
        print(f"编译产物 → {compiled_dir}（{len(prefix_docs)} 个序号文件：{files}）")
        print(f"账本 → {out_dir / cfg['output']['cache']}")
        print("产物格式 → 核心实体清单（## 小节 + 每行一条 atom）")
        jsonl_dir = str(cfg["output"].get("jsonl_dir") or "").strip()
        if jsonl_dir:
            print(f"完整 JSONL → {jsonl_dir}")
        return 0

    out_dir.mkdir(parents=True, exist_ok=True)
    try:
        client = make_client(cfg)
    except SystemExit as exc:
        print(str(exc), file=sys.stderr)
        return 2

    stats = asyncio.run(_pipeline(args, cfg, chunks, client, out_dir, compiled_dir))

    compact_cache(out_dir / cfg["output"]["cache"])
    report_path.parent.mkdir(parents=True, exist_ok=True)
    paths = {
        "compiled": compiled_dir,
        "cache": out_dir / cfg["output"]["cache"],
    }
    jsonl_dir = str(cfg["output"].get("jsonl_dir") or "").strip()
    if jsonl_dir:
        paths["jsonl"] = Path(jsonl_dir)
    text = render_report(stats, cfg, paths)
    report_path.write_text(text, encoding="utf-8")
    print("\n" + text)

    if stats.failed:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
