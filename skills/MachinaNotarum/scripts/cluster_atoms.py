#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
cluster_atoms.py —— 阶段三聚类：atomize 账本 + chunks.jsonl → clusters/

为什么要有这一层
----------------
原子化按块独立抽取，同一个概念在不同讲次、不同小节会写出多种写法：全称、缩写、译名、
带不带限定词。跨讲去重与主题归纳靠人工对齐既慢又容易漏，这里把它拆成两段：
确定性部分（精确归并、候选对生成、并查集合并、产物编译、自检）由脚本完成，
语义判定（同义归并、主题分簇）交给模型。

它做三件事
----------
1. 读 atomize 账本与块索引，做精确归并并生成候选对，调用接口判定是否同一概念。
2. 用并查集合并同义写法，再调用接口把全部术语分进主题簇并命名。
3. 编译 terms.md、clusters.md、cluster_map.jsonl，并做本地自检写进报告。

只读消费 atomize 账本与 chunks.jsonl，不回写、不改 compiled/。

用法
----
    python cluster_atoms.py --init-config cluster.toml
    python cluster_atoms.py ai/machina/atomize/atomize_cache.jsonl \
        --chunks ai/machina/chunks/chunks.jsonl --config cluster.toml \
        --out-dir ai/machina/cluster --clusters-dir ai/machina/clusters

退出码：0 = 全部成功；1 = 有失败批次；2 = 输入/配置/依赖问题。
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

# 账本指纹里带上 schema 版本：字段或判定口径改动后旧账本自动失效
CLUSTER_SCHEMA_VERSION = "cluster-v1"

# 短串被长串包含时在 Jaccard 之上加的分数：让「T 细胞」与「初始 T 细胞」这类上下位写法进候选，
# 是否同一概念仍由模型判定
CONTAIN_BONUS = 0.15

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
        "max_output_tokens": 4000,
    },
    "run": {
        "max_concurrency": 6,
        "json_repair_attempts": 2,
        "pair_batch_size": 20,
        "cluster_batch_size": 60,
        "max_pairs_per_term": 5,
        "context_chars": 300,
    },
    "merge": {
        "sim_threshold": 0.55,
        "ngram_n": 2,
    },
    "cluster": {
        "term_max_chars": 48,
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
        "dir": "ai/machina/cluster",
        "cache": "cluster_cache.jsonl",
        "report": "cluster-report.txt",
        "clusters_dir": "ai/machina/clusters",
    },
}

CONFIG_TEMPLATE = '''# cluster 配置模板
# 阶段三聚类。只改 [api]、[model]、[course]，其余默认值可以直接跑。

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
main = "gpt-4o-mini"   # 归并判定与主题分簇用
temperature = 0.2
max_output_tokens = 4000   # 设为 0 则不传 max_tokens（部分新模型不接受该参数）

# ───────────── 运行参数 ─────────────
[run]
max_concurrency = 6          # 并发请求数，遇到 429 就往下调
json_repair_attempts = 2     # 解析、Schema 或覆盖校验失败后，带错误信息重问的次数
pair_batch_size = 20         # 每批候选对数量
cluster_batch_size = 60      # 每批术语数量
max_pairs_per_term = 5       # 每个术语保留的邻居上限
context_chars = 300          # 候选对附带的代表块原文片段长度

# ───────────── 候选对生成 ─────────────
[merge]
sim_threshold = 0.55   # 相似度下限，低于此值不进候选
ngram_n = 2            # 字符 n-gram 的 n

# ───────────── 产物形状 ─────────────
[cluster]
term_max_chars = 48   # canonical 与别名长度上限，超出在自检里提示

# ───────────── 课程元信息（写进 clusters.md 标题与 system，影响 Prompt 缓存命中的稳定性）─────────────
[course]
course_name = ""   # 课程名，例如 免疫学；留空时 clusters.md 标题写 未命名课程

# ───────────── 提示词外置覆盖 ─────────────
[prompt]
system = ""   # 可选：系统提示词文件路径，填了就整份覆盖内建版本

# ───────────── 费用估算（只用于报告，不参与流程）─────────────
[cost]
input_per_mtok = 0.0    # 每百万输入 Token 的单价，货币单位自定
output_per_mtok = 0.0   # 每百万输出 Token 的单价

# ───────────── 输出 ─────────────
[output]
dir = "ai/machina/cluster"            # 账本、报告所在目录，相对当前工作目录（一般即项目根），不存在会自动新建
cache = "cluster_cache.jsonl"         # 账本，断点续跑靠它
report = "cluster-report.txt"
clusters_dir = "ai/machina/clusters"  # 主产物：terms.md、clusters.md、cluster_map.jsonl
'''

# ══════════════════════════ 文本处理 ══════════════════════════


def text_sha1(text: str) -> str:
    return hashlib.sha1((text or "").encode("utf-8")).hexdigest()


def norm_atom(text: str) -> str:
    """与 atomize 同一套归一化：去掉标点、空白与符号，只留字母数字与汉字。"""
    return re.sub(r"[\W_]+", "", str(text or "")).lower()


def char_ngrams(text: str, n: int) -> set[str]:
    """字符 n-gram 集合；长度不足 n 时整串作为一个 gram，保证短串也能参与比较。"""
    s = norm_atom(text)
    if not s:
        return set()
    if len(s) <= n:
        return {s}
    return {s[i:i + n] for i in range(len(s) - n + 1)}


def pair_score(grams_a: set[str], grams_b: set[str], norm_a: str, norm_b: str) -> float:
    """Jaccard 相似度，短串被长串包含时加分，上限 1。"""
    if not grams_a or not grams_b:
        return 0.0
    union = grams_a | grams_b
    score = len(grams_a & grams_b) / len(union) if union else 0.0
    short, long = (norm_a, norm_b) if len(norm_a) <= len(norm_b) else (norm_b, norm_a)
    if short and short in long:
        score = min(1.0, score + CONTAIN_BONUS)
    return score


def compact_text(text: str, limit: int) -> str:
    """代表块片段：压掉连续空白后截断，避免表格与标签占满配额。"""
    t = re.sub(r"\s+", " ", str(text or "")).strip()
    if limit and len(t) > limit:
        return t[:limit]
    return t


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

def build_decision_model() -> type:
    """一条候选对判定；全部字段必填、禁止多余键。"""
    return create_model(
        "MergeDecision",
        __config__=ConfigDict(extra="forbid"),
        pair_id=(int, Field(description="候选对编号，逐字复制输入")),
        same=(bool, Field(description="两个写法是否指同一个概念")),
        canonical=(str, Field(description="同一概念的标准写法；same 为 false 时写空字符串")),
        reason=(str, Field(description="一句话依据")),
    )


def build_merge_model(decision_model: type) -> type:
    return create_model(
        "MergeDecisions",
        __config__=ConfigDict(extra="forbid"),
        decisions=(list[decision_model], Field(description="本批全部候选对的判定")),
    )


def build_cluster_model() -> type:
    """一个主题簇；全部字段必填、禁止多余键。"""
    return create_model(
        "ClusterItem",
        __config__=ConfigDict(extra="forbid"),
        name=(str, Field(description="簇名，名词短语")),
        summary=(str, Field(description="一句话说明这个簇讲的是什么")),
        term_ids=(list[int], Field(description="本簇包含的 term_id")),
    )


def build_group_model(cluster_model: type) -> type:
    return create_model(
        "GroupClusters",
        __config__=ConfigDict(extra="forbid"),
        clusters=(list[cluster_model], Field(description="本批术语分出的主题簇")),
    )


# ══════════════════════════ 提示词 ══════════════════════════

MERGE_SYSTEM_TEMPLATE = '''你是课程笔记的术语归并判定器。每次处理一批候选写法对，判断每一对是否指同一个概念，并给出这个概念的标准写法。

【输出形状】
只输出一个 JSON 对象，结构为 {"decisions": [{"pair_id": 0, "same": true, "canonical": "...", "reason": "..."}]}。
pair_id 逐字复制输入里的 pair_id；每一对恰好给一条判定，不多不少。
same 为 true 表示两个写法指同一个概念，为 false 表示不是。
canonical 写这个概念的标准写法：same 为 true 时必须写，且只能从两个写法里选一个；same 为 false 时写空字符串。
reason 用一句话说明依据，不超过 30 字。

【判定规则】
只依据输入里的写法、所属讲次与小节、代表块原文片段判断，不用外部知识扩写。
算同一个概念：全称与缩写、英文与中文译名、同一对象的不同措辞、只差限定词且限定词不改变指称对象。
不算同一个概念：上下位关系（如 T 细胞 与 初始 T 细胞）、并列关系（如 TCR 与 BCR）、同一通路的不同环节、同一家族的不同成员。
拿不准时判 false。宁可少合并，不可把不同概念并到一起。

【课程】
__COURSE__
'''

MERGE_FEWSHOT = '''
【正例｜全称与缩写】
写法 A：树突状细胞；写法 B：DC
输出：{"pair_id": 0, "same": true, "canonical": "树突状细胞", "reason": "DC 是树突状细胞的缩写"}

【正例｜同义措辞】
写法 A：抗原提呈细胞；写法 B：抗原呈递细胞
输出：{"pair_id": 1, "same": true, "canonical": "抗原提呈细胞", "reason": "同一对象的不同译法"}

【反例｜上下位不算同一概念】
写法 A：T 细胞；写法 B：初始 T 细胞
输出：{"pair_id": 2, "same": false, "canonical": "", "reason": "初始 T 细胞是 T 细胞的亚群"}

【反例｜并列不算同一概念】
写法 A：TCR；写法 B：BCR
输出：{"pair_id": 3, "same": false, "canonical": "", "reason": "两种不同的抗原受体"}
'''

GROUP_SYSTEM_TEMPLATE = '''你是课程笔记的主题分簇器。每次处理一批术语，把它们分进主题簇并给每个簇命名。

【输出形状】
只输出一个 JSON 对象，结构为 {"clusters": [{"name": "...", "summary": "...", "term_ids": [0, 1]}]}。
term_id 只能来自本批输入；每个 term_id 恰好出现一次，不重复、不遗漏、不跨批。
name 是簇名，名词短语，不超过 16 字，不用「其他」「补充」这类空泛名称。
summary 用一句话说明这个簇讲的是什么，不超过 60 字。

【分簇规则】
只依据输入里的术语、所属讲次、小节样例与出现次数判断，不用外部知识扩写。
一个簇对应一个主题：同一结构、同一过程、同一类对象或同一方法。
粒度适中：整批术语分成若干簇，既不要全部塞进一个簇，也不要一个术语一个簇。
每个 term 只属于一个簇，不做层级簇与多归属。

【课程】
__COURSE__
'''

GROUP_FEWSHOT = '''
【正例】
输入术语：0 树突状细胞（免疫学 / 抗原提呈细胞）；1 巨噬细胞（免疫学 / 抗原提呈细胞）；2 TCR（免疫学 / T 细胞活化）
输出：
{"clusters":[{"name":"抗原提呈细胞","summary":"摄取、加工并呈递抗原的细胞","term_ids":[0,1]},{"name":"T 细胞受体","summary":"T 细胞表面识别抗原肽-MHC 复合物的受体","term_ids":[2]}]}

【反例｜一个术语一个簇】
把三个术语写成三个簇，粒度过碎；应按主题合并。

【反例｜空泛簇名】
簇名写「其他」或「补充说明」，读者无法据此判断内容。
'''


@dataclass
class Prompts:
    merge_system: str
    group_system: str
    merge_model: type
    group_model: type
    merge_format: dict | None
    group_format: dict | None


def load_prompt_override(path: str) -> str:
    p = Path(path)
    if not p.exists():
        sys.exit(f"提示词文件不存在：{path}")
    return p.read_text(encoding="utf-8").strip()


def _course_hint(cfg: dict) -> str:
    course = str(cfg["course"].get("course_name") or "").strip()
    if course:
        return f"本批课程：{course}。簇名与标准写法优先沿用课程原文写法，不要自造同义改写。"
    return "簇名与标准写法优先沿用原文写法，不要自造同义改写。"


def _build_system(cfg: dict, template: str, fewshot: str, schema: dict) -> str:
    override = str(cfg["prompt"].get("system") or "").strip()
    if override:
        # 整份覆盖：覆盖文件需要自带输出形状，脚本只补 json_object 模式下的 Schema
        base = load_prompt_override(override)
    else:
        base = template.replace("__COURSE__", _course_hint(cfg)) + fewshot
    if cfg["api"]["structured_mode"] == "json_object":
        base += ("\n\n【JSON Schema】\n只输出符合下面 Schema 的 JSON 对象，不要输出多余字段，"
                 "不要 Markdown 代码围栏：\n" + json.dumps(schema, ensure_ascii=False))
    return base


def _response_format(mode: str, name: str, schema: dict) -> dict | None:
    if mode == "json_schema":
        return {"type": "json_schema",
                "json_schema": {"name": name, "strict": True, "schema": schema}}
    return {"type": "json_object"}


def build_prompts(cfg: dict) -> Prompts:
    decision_model = build_decision_model()
    merge_model = build_merge_model(decision_model)
    cluster_model = build_cluster_model()
    group_model = build_group_model(cluster_model)
    merge_schema = merge_model.model_json_schema()
    group_schema = group_model.model_json_schema()
    mode = str(cfg["api"].get("structured_mode") or "json_schema").lower()
    if mode not in ("json_schema", "json_object"):
        sys.exit(f"api.structured_mode 只能是 json_schema 或 json_object，当前为「{mode}」")
    return Prompts(
        merge_system=_build_system(cfg, MERGE_SYSTEM_TEMPLATE, MERGE_FEWSHOT, merge_schema),
        group_system=_build_system(cfg, GROUP_SYSTEM_TEMPLATE, GROUP_FEWSHOT, group_schema),
        merge_model=merge_model,
        group_model=group_model,
        merge_format=_response_format(mode, "merge_decisions", merge_schema),
        group_format=_response_format(mode, "group_clusters", group_schema),
    )


def build_merge_user_prompt(pairs: list[dict]) -> str:
    lines = [
        "【批元信息】",
        "kind: merge",
        f"候选对数: {len(pairs)}",
        "",
        "<candidate_pairs>",
        json.dumps(pairs, ensure_ascii=False),
        "</candidate_pairs>",
    ]
    return "\n".join(lines)


def build_group_user_prompt(terms: list[dict]) -> str:
    lines = [
        "【批元信息】",
        "kind: group",
        f"术语数: {len(terms)}",
        "",
        "<terms>",
        json.dumps(terms, ensure_ascii=False),
        "</terms>",
    ]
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
class BaseTerm:
    """精确归并后的写法组：归一化后完全相同的一组原子。"""
    norm: str
    forms: dict[str, int] = field(default_factory=dict)
    atoms: list[dict] = field(default_factory=list)

    @property
    def count(self) -> int:
        return len(self.atoms)

    def first_key(self) -> tuple[str, int, str]:
        return min(atom_sort_key(a) for a in self.atoms)

    def docs(self) -> list[str]:
        return sorted({str(a.get("doc") or "") for a in self.atoms if a.get("doc")})

    def sections(self) -> list[str]:
        return sorted({str(a.get("section_path") or "") for a in self.atoms if a.get("section_path")})

    def representative_atom(self) -> dict:
        return min(self.atoms, key=atom_sort_key)


@dataclass
class Term:
    """并查集合并后的最终术语：一个连通分量对应一个 term。"""
    term_id: str
    canonical: str
    aliases: list[str]
    forms: dict[str, int]
    atoms: list[dict]
    cluster_id: str = ""
    cluster_name: str = ""

    @property
    def count(self) -> int:
        return len(self.atoms)

    def first_key(self) -> tuple[str, int, str]:
        return min(atom_sort_key(a) for a in self.atoms)

    def docs(self) -> list[str]:
        return sorted({str(a.get("doc") or "") for a in self.atoms if a.get("doc")})

    def sections(self) -> list[str]:
        return sorted({str(a.get("section_path") or "") for a in self.atoms if a.get("section_path")})


@dataclass
class Cluster:
    cluster_id: str
    name: str
    summary: str
    term_ids: list[str] = field(default_factory=list)


@dataclass
class SelfCheck:
    orphan_atoms: list[tuple[str, str]] = field(default_factory=list)
    cluster_bad: list[tuple[str, str]] = field(default_factory=list)
    shape_bad: list[tuple[str, str]] = field(default_factory=list)
    ungrounded: list[tuple[str, str]] = field(default_factory=list)
    token_checked: int = 0
    count_mismatch: list[str] = field(default_factory=list)
    boundary_pairs: list[tuple[str, str, float]] = field(default_factory=list)
    cross_doc_terms: list[tuple[str, str]] = field(default_factory=list)


@dataclass
class Stats:
    atoms: int = 0
    bases: int = 0
    terms: int = 0
    clusters: int = 0
    pairs: int = 0
    merged_pairs: int = 0
    batches_total: int = 0
    batches_reused: int = 0
    batches_processed: int = 0
    batches_failed: int = 0
    merge_batches: int = 0
    group_batches: int = 0
    prompt_tokens: int = 0
    completion_tokens: int = 0
    clusters_written: bool = True
    failed_items: list[tuple[str, str]] = field(default_factory=list)
    zero_batches: list[tuple[str, str]] = field(default_factory=list)
    undecided_batches: list[str] = field(default_factory=list)
    product_files: list[str] = field(default_factory=list)
    self_check: SelfCheck = field(default_factory=SelfCheck)

    def add_tokens(self, prompt_tokens: int, completion_tokens: int) -> None:
        self.prompt_tokens += prompt_tokens
        self.completion_tokens += completion_tokens


def atom_sort_key(atom: dict) -> tuple[str, int, str]:
    """首次出现顺序：讲次、块序号、原子 id。"""
    return (str(atom.get("doc") or ""),
            int(atom.get("order", 0) or 0),
            str(atom.get("id") or ""))


def pick_canonical(forms: dict[str, int], candidates: list[str] | None = None) -> str:
    """出现次数最多的写法；并列取归一化后字典序最小者。candidates 不在写法里时退回全部写法。"""
    pool = [c for c in (candidates or []) if c in forms] or list(forms)
    if not pool:
        return ""
    return sorted(pool, key=lambda f: (-forms.get(f, 0), norm_atom(f)))[0]


# ══════════════════════════ 账本 ══════════════════════════

class Ledger:
    """追加写，读取时同一个 batch_id 取最后一行；崩溃后重启按最后一行恢复。"""

    def __init__(self, path: Path, cache: dict[str, dict]):
        self.path = path
        self.cache = cache
        self.lock = asyncio.Lock()

    async def add(self, row: dict) -> None:
        async with self.lock:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with self.path.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(row, ensure_ascii=False) + "\n")
            self.cache[str(row["batch_id"])] = row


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
        if not isinstance(row, dict) or not row.get("batch_id"):
            bad += 1
            continue
        cache[str(row["batch_id"])] = row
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


# ══════════════════════════ 读入与精确归并 ══════════════════════════

def load_atom_ledger(path: Path) -> tuple[dict[str, dict], int]:
    """atomize 账本：同一个 chunk_id 取最后一行。"""
    cache: dict[str, dict] = {}
    bad = 0
    if not path.exists():
        sys.exit(f"atomize 账本不存在：{path}（先跑阶段 2）")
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


def load_chunks(path: Path) -> dict[str, dict]:
    """块索引：chunk_id → 块记录，用于候选对消歧片段与自检回查。"""
    if not path.exists():
        sys.exit(f"块索引不存在：{path}（先跑阶段 1）")
    index: dict[str, dict] = {}
    for ln, line in enumerate(path.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
        line = line.strip()
        if not line:
            continue
        try:
            row = json.loads(line)
        except json.JSONDecodeError as e:
            sys.exit(f"块索引第 {ln} 行不是合法 JSON：{e}")
        if not isinstance(row, dict) or not row.get("chunk_id"):
            sys.exit(f"块索引第 {ln} 行缺 chunk_id")
        cid = str(row["chunk_id"])
        if cid in index:
            sys.exit(f"chunk_id 重复：{cid}，先重跑 chunk_notes.py")
        index[cid] = row
    return index


def collect_atoms(cache: dict[str, dict], chunk_index: dict[str, dict]) -> tuple[list[dict], list[tuple[str, str]]]:
    """收集 status == ok 的原子；doc、order、section_path 缺失时回退到块索引。"""
    atoms: list[dict] = []
    orphans: list[tuple[str, str]] = []
    seen: set[str] = set()
    for cid in sorted(cache):
        row = cache[cid]
        if str(row.get("status") or "") != "ok":
            continue
        chunk = chunk_index.get(cid, {})
        for raw in row.get("atoms") or []:
            if not isinstance(raw, dict):
                continue
            aid = str(raw.get("id") or "")
            text = str(raw.get("atom") or "").strip()
            if not aid:
                orphans.append((cid, "原子缺 id"))
                continue
            if aid in seen:
                sys.exit(f"原子 id 重复：{aid}，atomize 账本可能损坏")
            seen.add(aid)
            atom = {
                "id": aid,
                "atom": text,
                "chunk_id": cid,
                "doc": str(raw.get("doc") or chunk.get("doc") or ""),
                "order": int(raw.get("order", chunk.get("order", 0)) or 0),
                "section_path": str(raw.get("section_path") or chunk.get("section_path") or ""),
            }
            if not norm_atom(text):
                orphans.append((aid, "atom 文本为空"))
                continue
            atoms.append(atom)
    return atoms, orphans


def exact_merge(atoms: list[dict]) -> list[BaseTerm]:
    """归一化后完全相同的写法并成一个 BaseTerm，不调接口。"""
    groups: dict[str, BaseTerm] = {}
    for atom in atoms:
        norm = norm_atom(atom.get("atom"))
        group = groups.get(norm)
        if group is None:
            group = BaseTerm(norm=norm)
            groups[norm] = group
        form = str(atom.get("atom") or "").strip()
        group.forms[form] = group.forms.get(form, 0) + 1
        group.atoms.append(atom)
    return sorted(groups.values(), key=lambda g: g.first_key())


# ══════════════════════════ 候选对 ══════════════════════════

def _length_ok(a: int, b: int) -> bool:
    if a <= 0 or b <= 0:
        return False
    return max(a, b) <= 2 * min(a, b)


def build_candidates(bases: list[BaseTerm], cfg: dict) -> list[dict]:
    """字符 n-gram 倒排筛邻居，按阈值与 top-k 收敛成无序对；不做全量两两比较。"""
    n = max(1, int(cfg["merge"].get("ngram_n", 2) or 2))
    threshold = float(cfg["merge"].get("sim_threshold", 0.55) or 0.0)
    top_k = max(1, int(cfg["run"].get("max_pairs_per_term", 5) or 5))

    norms = [b.norm for b in bases]
    grams = [char_ngrams(norm, n) for norm in norms]
    inverted: dict[str, list[int]] = {}
    for i, g in enumerate(grams):
        for gram in g:
            inverted.setdefault(gram, []).append(i)

    pairs: dict[tuple[int, int], float] = {}
    for i, g in enumerate(grams):
        neighbors: set[int] = set()
        for gram in g:
            for j in inverted[gram]:
                if j != i:
                    neighbors.add(j)
        scored: list[tuple[float, int]] = []
        for j in neighbors:
            if not _length_ok(len(norms[i]), len(norms[j])):
                continue
            score = pair_score(g, grams[j], norms[i], norms[j])
            if score >= threshold:
                scored.append((score, j))
        scored.sort(key=lambda t: (-t[0], t[1]))
        for score, j in scored[:top_k]:
            key = (i, j) if i < j else (j, i)
            if key not in pairs or score > pairs[key]:
                pairs[key] = score

    out = [{"a": a, "b": b, "score": round(score, 4)}
           for (a, b), score in sorted(pairs.items(), key=lambda kv: (-kv[1], kv[0]))]
    return out


def _side_payload(base: BaseTerm, chunk_index: dict[str, dict], limit: int) -> dict:
    atom = base.representative_atom()
    chunk = chunk_index.get(str(atom.get("chunk_id") or ""), {})
    return {
        "writing": pick_canonical(base.forms),
        "forms": sorted(base.forms, key=lambda f: (-base.forms[f], norm_atom(f)))[:5],
        "docs": base.docs()[:5],
        "sections": base.sections()[:3],
        "context": compact_text(chunk.get("text", ""), limit),
    }


def build_pair_payload(pairs: list[dict], bases: list[BaseTerm],
                       chunk_index: dict[str, dict], cfg: dict) -> list[dict]:
    limit = max(0, int(cfg["run"].get("context_chars", 300) or 0))
    return [{
        "pair_id": pid,
        "similarity": pair["score"],
        "a": _side_payload(bases[pair["a"]], chunk_index, limit),
        "b": _side_payload(bases[pair["b"]], chunk_index, limit),
    } for pid, pair in enumerate(pairs)]


def build_term_payload(terms: list[Term]) -> list[dict]:
    return [{
        "term_id": tid,
        "canonical": term.canonical,
        "aliases": term.aliases[:5],
        "first_doc": term.docs()[0] if term.docs() else "",
        "count": term.count,
        "sections": term.sections()[:3],
    } for tid, term in enumerate(terms)]


# ══════════════════════════ 批次 ══════════════════════════

@dataclass
class Batch:
    batch_id: str
    kind: str                      # merge | group
    payload: list[dict]
    fingerprint: str
    items: list[Any] = field(default_factory=list)


@dataclass
class BatchResult:
    batch_id: str
    kind: str
    status: str                    # ok | failed
    result: dict = field(default_factory=dict)
    model: str = ""
    prompt_tokens: int = 0
    completion_tokens: int = 0
    latency_ms: int = 0
    attempts: int = 0
    error: str = ""


def payload_json(payload: list[dict]) -> str:
    return json.dumps(payload, ensure_ascii=False, sort_keys=True)


def make_batch(kind: str, payload: list[dict], items: list[Any], system: str) -> Batch:
    """batch_id 由批输入决定；指纹额外并入 schema 版本与提示词，任一变化重跑该批。"""
    body = payload_json(payload)
    return Batch(
        batch_id=f"{kind}-{text_sha1(body)[:12]}",
        kind=kind,
        payload=payload,
        fingerprint=text_sha1("\n".join([CLUSTER_SCHEMA_VERSION, kind, body, text_sha1(system)])),
        items=items,
    )


def split_batches(items: list[Any], size: int) -> list[list[Any]]:
    size = max(1, int(size or 1))
    return [items[i:i + size] for i in range(0, len(items), size)]


def needs_run(cache: dict[str, dict], batch: Batch, force: bool) -> bool:
    if force:
        return True
    row = cache.get(batch.batch_id)
    if not row:
        return True
    if row.get("status") != "ok":
        return True
    return row.get("input_fingerprint") != batch.fingerprint


def check_merge_coverage(obj: Any, payload: list[dict]) -> None:
    """每对恰好一条判定；判为同一概念时必须给 canonical。"""
    ids = [int(d.pair_id) for d in obj.decisions]
    expected = {int(p["pair_id"]) for p in payload}
    if len(ids) != len(set(ids)):
        raise ValueError(f"pair_id 重复：{sorted({i for i in ids if ids.count(i) > 1})[:5]}")
    missing = sorted(expected - set(ids))
    extra = sorted(set(ids) - expected)
    if missing or extra:
        raise ValueError(f"pair_id 未恰好覆盖本批：缺 {missing[:5]}，多 {extra[:5]}")
    for d in obj.decisions:
        if d.same and not str(d.canonical or "").strip():
            raise ValueError(f"pair_id {d.pair_id} 判为同一概念，但 canonical 为空")


def check_group_coverage(obj: Any, payload: list[dict]) -> None:
    """term_id 恰好覆盖本批，不重复、不遗漏、不跨批。"""
    expected = {int(p["term_id"]) for p in payload}
    seen: list[int] = []
    for c in obj.clusters:
        if not str(c.name or "").strip():
            raise ValueError("存在簇名为空的簇")
        if not c.term_ids:
            raise ValueError(f"簇「{c.name}」没有成员")
        seen.extend(int(i) for i in c.term_ids)
    if len(seen) != len(set(seen)):
        raise ValueError(f"term_id 重复出现：{sorted({i for i in seen if seen.count(i) > 1})[:5]}")
    missing = sorted(expected - set(seen))
    extra = sorted(set(seen) - expected)
    if missing or extra:
        raise ValueError(f"term_id 未恰好覆盖本批：缺 {missing[:5]}，多 {extra[:5]}")


def _checker(kind: str, payload: list[dict]):
    """把批输入绑进覆盖校验，返回只吃模型对象的可调用。"""
    check = check_merge_coverage if kind == "merge" else check_group_coverage
    return lambda obj: check(obj, payload)


def cached_result(cache: dict[str, dict], batch: Batch, prompts: Prompts) -> dict | None:
    """账本命中且指纹未变时复用；复用前重新校验，避免旧格式结果混入。"""
    row = cache.get(batch.batch_id)
    if not row or row.get("status") != "ok" or row.get("input_fingerprint") != batch.fingerprint:
        return None
    result = row.get("result")
    if not isinstance(result, dict):
        return None
    model_cls = prompts.merge_model if batch.kind == "merge" else prompts.group_model
    try:
        obj = model_cls.model_validate(result)
        _checker(batch.kind, batch.payload)(obj)
    except Exception:                                # noqa: BLE001 旧结果不合规就当没有
        return None
    return result


# ══════════════════════════ 进度 ══════════════════════════

class Progress:
    def __init__(self, total: int, label: str = ""):
        self.total = max(0, total)
        self.done = 0
        self.ok = 0
        self.failed = 0
        self.tokens = 0
        self.label = label
        self.enabled = sys.stdout.isatty() or os.environ.get("CLUSTER_PROGRESS") == "1"

    def tick(self, result: BatchResult) -> None:
        self.done += 1
        if result.status == "ok":
            self.ok += 1
        else:
            self.failed += 1
        self.tokens += result.prompt_tokens + result.completion_tokens
        if not self.enabled:
            return
        sys.stdout.write(f"\r{self.label}[{self.done}/{self.total}] ok {self.ok} | "
                         f"失败 {self.failed} | Token {self.tokens}")
        sys.stdout.flush()

    def close(self) -> None:
        if self.enabled and self.done:
            sys.stdout.write("\n")
            sys.stdout.flush()


# ══════════════════════════ 调用 ══════════════════════════

class Runner:
    def __init__(self, cfg: dict, prompts: Prompts, client: Any, ledger: Ledger, stats: Stats):
        self.cfg = cfg
        self.prompts = prompts
        self.client = client
        self.ledger = ledger
        self.stats = stats

    async def _ask(self, model: str, messages: list[dict], model_cls: type,
                   response_format: dict | None, check) -> tuple[Any, int, int, int]:
        """调用并校验；解析、Schema 或覆盖校验失败时带错误信息重问。"""
        max_repair = max(0, int(self.cfg["run"]["json_repair_attempts"]))
        attempts = 0
        prompt_tokens = completion_tokens = 0
        while True:
            attempts += 1
            text, pt, ct = await call_model(self.client, self.cfg, model, messages, response_format)
            prompt_tokens += pt
            completion_tokens += ct
            try:
                obj = model_cls.model_validate(parse_payload(text))
                check(obj)
                return obj, prompt_tokens, completion_tokens, attempts
            except Exception as exc:                 # noqa: BLE001 JSON、Schema 与覆盖校验归一处理
                detail = format_validation_error(exc)
                if attempts > max_repair:
                    raise RuntimeError(f"连续 {attempts} 次输出未通过校验：{detail}") from exc
                messages = list(messages) + [
                    {"role": "assistant", "content": text[:4000]},
                    {"role": "user",
                     "content": "上面的输出无法通过校验：\n" + detail +
                                "\n只输出修正后的 JSON 对象，不要解释，不要代码围栏。"},
                ]

    async def _run_one(self, batch: Batch, model: str) -> BatchResult:
        merge = batch.kind == "merge"
        messages = [
            {"role": "system",
             "content": self.prompts.merge_system if merge else self.prompts.group_system},
            {"role": "user",
             "content": (build_merge_user_prompt(batch.payload) if merge
                         else build_group_user_prompt(batch.payload))},
        ]
        started = time.perf_counter()
        try:
            obj, pt, ct, attempts = await self._ask(
                model, messages,
                self.prompts.merge_model if merge else self.prompts.group_model,
                self.prompts.merge_format if merge else self.prompts.group_format,
                _checker(batch.kind, batch.payload))
        except Exception as exc:                     # noqa: BLE001 单批失败不该拖垮整轮
            return BatchResult(batch_id=batch.batch_id, kind=batch.kind, status="failed",
                               model=model,
                               latency_ms=int((time.perf_counter() - started) * 1000),
                               error=f"{type(exc).__name__}: {exc}")
        return BatchResult(batch_id=batch.batch_id, kind=batch.kind, status="ok",
                           result=obj.model_dump(), model=model,
                           prompt_tokens=pt, completion_tokens=ct,
                           latency_ms=int((time.perf_counter() - started) * 1000),
                           attempts=attempts)

    async def run_batches(self, batches: list[Batch], label: str) -> None:
        if not batches:
            return
        model = str(self.cfg["model"]["main"] or "").strip()
        if not model:
            sys.exit("model.main 为空：在配置里填一个模型名")
        sem = asyncio.Semaphore(max(1, int(self.cfg["run"]["max_concurrency"])))
        progress = Progress(len(batches), label)

        async def worker(batch: Batch) -> None:
            async with sem:
                result = await self._run_one(batch, model)
                await self.ledger.add(ledger_row(result, batch))
                self._record(result)
                progress.tick(result)

        await asyncio.gather(*(worker(b) for b in batches))
        progress.close()

    def _record(self, result: BatchResult) -> None:
        self.stats.batches_processed += 1
        self.stats.add_tokens(result.prompt_tokens, result.completion_tokens)
        if result.status != "ok":
            self.stats.batches_failed += 1
            self.stats.failed_items.append((result.batch_id, result.error))
            return
        if result.kind == "merge":
            same = [d for d in result.result.get("decisions") or [] if d.get("same")]
            self.stats.merged_pairs += len(same)
            if not same:
                self.stats.zero_batches.append((result.batch_id, "全部候选对判定为不同写法"))


def ledger_row(result: BatchResult, batch: Batch) -> dict:
    return {
        "batch_id": result.batch_id,
        "kind": batch.kind,
        "schema": CLUSTER_SCHEMA_VERSION,
        "status": result.status,
        "input_fingerprint": batch.fingerprint,
        "payload": batch.payload,
        "result": result.result,
        "model": result.model,
        "prompt_tokens": result.prompt_tokens,
        "completion_tokens": result.completion_tokens,
        "latency_ms": result.latency_ms,
        "attempts": result.attempts,
        "error": result.error,
        "updated_at": datetime.now().strftime("%Y-%m-%dT%H:%M:%S"),
    }


# ══════════════════════════ 合并与分簇 ══════════════════════════

class UnionFind:
    def __init__(self, n: int):
        self.parent = list(range(n))

    def find(self, x: int) -> int:
        while self.parent[x] != x:
            self.parent[x] = self.parent[self.parent[x]]
            x = self.parent[x]
        return x

    def union(self, a: int, b: int) -> None:
        ra, rb = self.find(a), self.find(b)
        if ra == rb:
            return
        if ra < rb:
            self.parent[rb] = ra
        else:
            self.parent[ra] = rb


def collect_decisions(batches: list[Batch], results: dict[str, dict]) -> dict[tuple[int, int], dict]:
    """把各批判定摊平到 (a, b) 上；未判定的对不入表，按不同写法处理。"""
    decisions: dict[tuple[int, int], dict] = {}
    for batch in batches:
        result = results.get(batch.batch_id)
        if not result:
            continue
        for d in result.get("decisions") or []:
            pid = int(d.get("pair_id", -1))
            if pid < 0 or pid >= len(batch.items):
                continue
            pair = batch.items[pid]
            decisions[(int(pair["a"]), int(pair["b"]))] = d
    return decisions


def apply_merges(bases: list[BaseTerm], decisions: dict[tuple[int, int], dict]) -> list[Term]:
    """并查集合并 same=true 的对；canonical 取模型给出的写法中出现次数最多者。"""
    uf = UnionFind(len(bases))
    same_pairs: list[tuple[int, int, str]] = []
    for (a, b), d in decisions.items():
        if not d.get("same"):
            continue
        uf.union(a, b)
        same_pairs.append((a, b, str(d.get("canonical") or "").strip()))

    votes: dict[int, list[str]] = {}
    for a, _b, canonical in same_pairs:
        votes.setdefault(uf.find(a), []).append(canonical)

    comps: dict[int, list[int]] = {}
    for i in range(len(bases)):
        comps.setdefault(uf.find(i), []).append(i)

    terms: list[Term] = []
    for root in sorted(comps):
        forms: dict[str, int] = {}
        atoms: list[dict] = []
        for i in comps[root]:
            for form, n in bases[i].forms.items():
                forms[form] = forms.get(form, 0) + n
            atoms.extend(bases[i].atoms)
        canonical = pick_canonical(forms, votes.get(root, []))
        aliases = sorted((f for f in forms if f != canonical),
                         key=lambda f: (-forms[f], norm_atom(f)))
        terms.append(Term(term_id="", canonical=canonical, aliases=aliases,
                          forms=forms, atoms=atoms))
    terms.sort(key=lambda t: t.first_key())
    for n, term in enumerate(terms, 1):
        term.term_id = f"t{n:04d}"
    return terms


def apply_groups(terms: list[Term], group_results: list[dict]) -> list[Cluster]:
    """按成员最早出现位置排序，簇与 term 双向登记。"""
    raw: list[tuple[int, str, str, list[int]]] = []
    for result in group_results:
        for c in result.get("clusters") or []:
            ids = sorted({int(i) for i in c.get("term_ids") or [] if 0 <= int(i) < len(terms)})
            if not ids:
                continue
            raw.append((min(ids), str(c.get("name") or "").strip(),
                        str(c.get("summary") or "").strip(), ids))
    raw.sort(key=lambda r: r[0])
    clusters: list[Cluster] = []
    for n, (_first, name, summary, ids) in enumerate(raw, 1):
        cid = f"c{n:02d}"
        clusters.append(Cluster(cluster_id=cid, name=name, summary=summary,
                                term_ids=[terms[i].term_id for i in ids]))
        for i in ids:
            terms[i].cluster_id = cid
            terms[i].cluster_name = name
    return clusters


# ══════════════════════════ 编译 ══════════════════════════

def _alias_note(term: Term) -> str:
    return f"（别名：{'、'.join(term.aliases)}）" if term.aliases else ""


def render_terms_md(terms: list[Term]) -> str:
    """全局术语索引：按首次出现的讲次分组，组内按块序号排列。"""
    lines = ["# 术语索引", "", f"共 {len(terms)} 个术语，按首次出现的讲次与块序号排列。", ""]
    current: str | None = None
    for term in terms:
        docs = term.docs()
        doc = docs[0] if docs else "未标注讲次"
        if doc != current:
            lines += [f"## {doc}", ""]
            current = doc
        cluster = f" · 簇：{term.cluster_name}" if term.cluster_name else ""
        lines.append(f"- {term.canonical}{_alias_note(term)} · 出现 {term.count} 次{cluster}")
    return "\n".join(lines).rstrip() + "\n"


def render_clusters_md(course_name: str, clusters: list[Cluster], terms: list[Term]) -> str:
    by_id = {t.term_id: t for t in terms}
    lines = [f"# {course_name or '未命名课程'}", ""]
    for cluster in clusters:
        lines += [f"## {cluster.name}", "", cluster.summary, ""]
        for tid in cluster.term_ids:
            term = by_id.get(tid)
            if term is None:
                continue
            lines.append(f"- {term.canonical}{_alias_note(term)}")
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def build_cluster_map(terms: list[Term]) -> list[dict]:
    rows: list[dict] = []
    for term in terms:
        for atom in sorted(term.atoms, key=atom_sort_key):
            rows.append({
                "atom_id": str(atom.get("id") or ""),
                "term_id": term.term_id,
                "canonical": term.canonical,
                "cluster_id": term.cluster_id,
                "cluster_name": term.cluster_name,
                "doc": str(atom.get("doc") or ""),
                "section_path": str(atom.get("section_path") or ""),
                "chunk_id": str(atom.get("chunk_id") or ""),
            })
    return rows


def write_products(clusters_dir: Path, terms: list[Term], clusters: list[Cluster],
                   course_name: str, write_clusters: bool, stats: Stats) -> int:
    """全量重建；本批不存在的 .md 与 .jsonl 会被清掉。分簇未完成时只写 terms.md，不清理已有文件。"""
    clusters_dir.mkdir(parents=True, exist_ok=True)
    expected = {"terms.md"}
    (clusters_dir / "terms.md").write_text(render_terms_md(terms), encoding="utf-8")
    rows = 0
    if write_clusters:
        expected |= {"clusters.md", "cluster_map.jsonl"}
        (clusters_dir / "clusters.md").write_text(
            render_clusters_md(course_name, clusters, terms), encoding="utf-8")
        map_rows = build_cluster_map(terms)
        with (clusters_dir / "cluster_map.jsonl").open("w", encoding="utf-8") as fh:
            for row in map_rows:
                fh.write(json.dumps(row, ensure_ascii=False) + "\n")
        rows = len(map_rows)
        for pattern in ("*.md", "*.jsonl"):
            for path in sorted(clusters_dir.glob(pattern)):
                if path.is_file() and path.name not in expected:
                    path.unlink()
    stats.product_files = sorted(expected)
    return rows


# ══════════════════════════ 本地自检 ══════════════════════════

def self_check(atoms: list[dict], bases: list[BaseTerm], terms: list[Term],
               clusters: list[Cluster], pairs: list[dict],
               decisions: dict[tuple[int, int], dict], cfg: dict,
               chunk_index: dict[str, dict], stats: Stats, map_rows: int,
               orphans: list[tuple[str, str]]) -> SelfCheck:
    report = SelfCheck()
    mapped = {str(a.get("id")) for t in terms for a in t.atoms}
    for atom in atoms:
        if str(atom.get("id")) not in mapped:
            report.orphan_atoms.append((str(atom.get("id")), "未映射到任何 term"))
    report.orphan_atoms.extend(orphans)

    if stats.clusters_written:
        known = {t.term_id for t in terms}
        seen: dict[str, int] = {}
        for cluster in clusters:
            for tid in cluster.term_ids:
                if tid not in known:
                    report.cluster_bad.append((tid, f"簇「{cluster.name}」引用了不存在的 term"))
                    continue
                seen[tid] = seen.get(tid, 0) + 1
        for term in terms:
            n = seen.get(term.term_id, 0)
            if n == 0:
                report.cluster_bad.append((term.term_id, f"{term.canonical}：未归入任何簇"))
            elif n > 1:
                report.cluster_bad.append((term.term_id, f"{term.canonical}：出现在 {n} 个簇"))

    max_chars = int(cfg["cluster"].get("term_max_chars", 48) or 0)
    bad_chars = re.compile(r"[\n、|\[\]。；！？]")
    for term in terms:
        items = [("canonical", term.canonical)] + [(f"别名 {a}", a) for a in term.aliases]
        for label, text in items:
            n = len(norm_atom(text))
            if not text.strip():
                report.shape_bad.append((term.term_id, f"{label} 为空"))
            elif max_chars and n > max_chars:
                report.shape_bad.append((term.term_id, f"{label} 长度 {n} 超过 {max_chars}：{text[:30]}"))
            elif bad_chars.search(text):
                report.shape_bad.append((term.term_id, f"{label} 含换行、顿号或句末标点：{text[:30]}"))

    token_re = re.compile(r"[A-Za-z][A-Za-z0-9\-\.']*|\d+(?:\.\d+)?%?")
    for term in terms:
        body = "\n".join(str(chunk_index.get(str(a.get("chunk_id") or ""), {}).get("text") or "")
                         for a in term.atoms).lower()
        for text in [term.canonical] + term.aliases:
            tokens = token_re.findall(text)
            if not tokens:
                continue
            report.token_checked += 1
            missing = [t for t in tokens if t.lower() not in body]
            if missing:
                report.ungrounded.append((term.term_id, f"{text[:24]}：{'、'.join(missing[:6])}"))

    exact_reduced = len(atoms) - len(bases)
    llm_reduced = len(bases) - len(terms)
    if len(atoms) != exact_reduced + llm_reduced + len(terms):
        report.count_mismatch.append(
            f"原子 {len(atoms)} ≠ 精确合并减少 {exact_reduced} + LLM 合并减少 {llm_reduced} + term {len(terms)}")
    mapped_count = map_rows if stats.clusters_written else len(mapped)
    if mapped_count != len(atoms):
        report.count_mismatch.append(f"原子 {len(atoms)} 条，映射记录 {mapped_count} 条")

    threshold = float(cfg["merge"].get("sim_threshold", 0.55) or 0.0)
    for pair in pairs:
        score = float(pair["score"])
        if abs(score - threshold) > 0.05:
            continue
        a, b = int(pair["a"]), int(pair["b"])
        label = f"{pick_canonical(bases[a].forms)} / {pick_canonical(bases[b].forms)}"
        d = decisions.get((a, b))
        status = "未判定" if d is None else ("已判同一" if d.get("same") else "已判不同")
        report.boundary_pairs.append((label, status, score))

    for term in terms:
        docs = term.docs()
        if len(docs) >= 2:
            report.cross_doc_terms.append((term.canonical, "、".join(docs)))
    return report


# ══════════════════════════ 编排 ══════════════════════════

def plan_batches(batches: list[Batch], cache: dict[str, dict], force: bool,
                 only: set[str] | None, budget: list[int | None]) -> tuple[list[Batch], int]:
    """返回 (本次待处理, 复用数)。--limit 的额度由两个阶段共用，额度耗尽后不再处理。"""
    pending = [b for b in batches if needs_run(cache, b, force)]
    reused = len(batches) - len(pending)
    if only:
        pending = [b for b in pending if b.batch_id in only]
    if budget[0] is not None:
        pending = pending[:max(0, budget[0])]
        budget[0] -= len(pending)
    return pending, reused


def build_merge_batches(pairs: list[dict], bases: list[BaseTerm],
                        chunk_index: dict[str, dict], cfg: dict,
                        prompts: Prompts) -> list[Batch]:
    batches: list[Batch] = []
    for subset in split_batches(pairs, int(cfg["run"]["pair_batch_size"])):
        payload = build_pair_payload(subset, bases, chunk_index, cfg)
        batches.append(make_batch("merge", payload, subset, prompts.merge_system))
    return batches


def build_group_batches(terms: list[Term], cfg: dict, prompts: Prompts) -> list[Batch]:
    payload = build_term_payload(terms)
    batches: list[Batch] = []
    for subset in split_batches(payload, int(cfg["run"]["cluster_batch_size"])):
        batches.append(make_batch("group", subset, subset, prompts.group_system))
    return batches


async def cluster_all(atom_ledger: Path, chunk_index: dict[str, dict], cfg: dict, client: Any,
                      out_dir: Path, clusters_dir: Path, force: bool = False, limit: int = 0,
                      only: set[str] | None = None, no_merge: bool = False) -> Stats:
    prompts = build_prompts(cfg)
    atom_cache, bad = load_atom_ledger(atom_ledger)
    if bad:
        print(f"⚠ atomize 账本里有 {bad} 行无法解析，已跳过")
    atoms, orphans = collect_atoms(atom_cache, chunk_index)
    stats = Stats(atoms=len(atoms))

    bases = exact_merge(atoms)
    stats.bases = len(bases)
    pairs = [] if no_merge else build_candidates(bases, cfg)
    stats.pairs = len(pairs)

    cache_path = out_dir / cfg["output"]["cache"]
    cache, bad_rows = load_cache(cache_path)
    if bad_rows:
        print(f"⚠ 聚类账本里有 {bad_rows} 行无法解析，已跳过")
    ledger = Ledger(cache_path, cache)
    runner = Runner(cfg, prompts, client, ledger, stats)
    budget: list[int | None] = [limit if limit and limit > 0 else None]

    merge_batches = build_merge_batches(pairs, bases, chunk_index, cfg, prompts)
    stats.merge_batches = len(merge_batches)
    stats.batches_total += len(merge_batches)
    pending, reused = plan_batches(merge_batches, cache, force, only, budget)
    stats.batches_reused += reused
    await runner.run_batches(pending, "归并判定 ")

    results: dict[str, dict] = {}
    for batch in merge_batches:
        result = cached_result(cache, batch, prompts)
        if result is None:
            stats.undecided_batches.append(batch.batch_id)
        else:
            results[batch.batch_id] = result

    decisions = collect_decisions(merge_batches, results)
    terms = apply_merges(bases, decisions)
    stats.terms = len(terms)

    group_batches = build_group_batches(terms, cfg, prompts)
    stats.group_batches = len(group_batches)
    stats.batches_total += len(group_batches)
    pending, reused = plan_batches(group_batches, cache, force, only, budget)
    stats.batches_reused += reused
    await runner.run_batches(pending, "主题分簇 ")

    group_results: list[dict] = []
    group_ok = True
    for batch in group_batches:
        result = cached_result(cache, batch, prompts)
        if result is None:
            group_ok = False
            stats.undecided_batches.append(batch.batch_id)
            continue
        group_results.append(result)

    clusters = apply_groups(terms, group_results) if group_ok else []
    stats.clusters = len(clusters)
    stats.clusters_written = group_ok

    course = str(cfg["course"].get("course_name") or "").strip()
    map_rows = write_products(clusters_dir, terms, clusters, course, group_ok, stats)
    stats.self_check = self_check(atoms, bases, terms, clusters, pairs, decisions, cfg,
                                  chunk_index, stats, map_rows, orphans)
    return stats


# ══════════════════════════ 报告 ══════════════════════════

def render_report(stats: Stats, cfg: dict, paths: dict) -> str:
    L = ["═" * 74, "cluster —— 聚类报告", "═" * 74]
    exact_reduced = stats.atoms - stats.bases
    llm_reduced = stats.bases - stats.terms
    L.append(f"原子 {stats.atoms} 条　精确归并 {stats.bases} 组（减少 {exact_reduced}）"
             f"　最终术语 {stats.terms} 个（LLM 合并减少 {llm_reduced}）")
    L.append(f"候选对 {stats.pairs} 对　判为同一 {stats.merged_pairs} 对　主题簇 {stats.clusters} 个")
    L.append(f"批次 {stats.batches_total} 个（归并 {stats.merge_batches}、分簇 {stats.group_batches}）"
             f"　复用账本 {stats.batches_reused}　本轮处理 {stats.batches_processed}"
             f"　失败 {stats.batches_failed}")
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
          f"原子未映射 {len(sc.orphan_atoms)}　簇归属异常 {len(sc.cluster_bad)}"
          f"　形状异常 {len(sc.shape_bad)}"
          f"　专有名词无出处 {len(sc.ungrounded)}（含英文或数字的 {sc.token_checked} 条）"
          f"　计数不一致 {len(sc.count_mismatch)}"]
    for label, items in (("原子未映射", sc.orphan_atoms),
                         ("簇归属异常", sc.cluster_bad),
                         ("形状异常", sc.shape_bad),
                         ("专有名词无出处", sc.ungrounded)):
        if not items:
            continue
        L.append(f"  【{label} {len(items)} 个】")
        for key, detail in items[:20]:
            L.append(f"    · {key}：{detail}")
        if len(items) > 20:
            L.append(f"    … 另 {len(items) - 20} 条")
    for line in sc.count_mismatch:
        L.append(f"  ✗ 计数：{line}")

    if sc.boundary_pairs:
        threshold = float(cfg["merge"].get("sim_threshold", 0.55) or 0.0)
        L += ["", f"【阈值边界候选对 {len(sc.boundary_pairs)} 个（阈值 {threshold} ±0.05）】"]
        for label, status, score in sc.boundary_pairs[:20]:
            L.append(f"  · {label}（{score:.3f}，{status}）")
        if len(sc.boundary_pairs) > 20:
            L.append(f"  … 另 {len(sc.boundary_pairs) - 20} 对")
    if sc.cross_doc_terms:
        L += ["", f"【跨讲合并术语 {len(sc.cross_doc_terms)} 个】"]
        for canonical, docs in sc.cross_doc_terms[:20]:
            L.append(f"  · {canonical}：{docs}")
        if len(sc.cross_doc_terms) > 20:
            L.append(f"  … 另 {len(sc.cross_doc_terms) - 20} 个")
    if stats.undecided_batches:
        L += ["", f"【未判定批次 {len(stats.undecided_batches)} 个】"]
        for bid in stats.undecided_batches[:20]:
            L.append(f"  · {bid}")
        if len(stats.undecided_batches) > 20:
            L.append(f"  … 另 {len(stats.undecided_batches) - 20} 个")
    if stats.failed_items:
        L += ["", f"【失败批次 {len(stats.failed_items)} 个】"]
        for bid, err in stats.failed_items[:20]:
            L.append(f"  ✗ {bid}：{err.splitlines()[0][:160] if err else '未知错误'}")
        if len(stats.failed_items) > 20:
            L.append(f"  … 另 {len(stats.failed_items) - 20} 个")
    if stats.zero_batches:
        L += ["", f"【零判定批次 {len(stats.zero_batches)} 个】"]
        for bid, reason in stats.zero_batches[:20]:
            L.append(f"  · {bid}：{reason}")
        if len(stats.zero_batches) > 20:
            L.append(f"  … 另 {len(stats.zero_batches) - 20} 个")
    if not stats.clusters_written:
        L += ["", "分簇未完成：未重写 clusters.md 与 cluster_map.jsonl，clusters/ 下已有文件保持原样。"]

    L += ["", "产物：",
          f"  {paths.get('clusters', '')}（{'、'.join(stats.product_files) or '无'}）",
          f"  {paths.get('cache', '')}"]
    return "\n".join(L) + "\n"


# ══════════════════════════ CLI ══════════════════════════

def _resolve(args: argparse.Namespace, cfg: dict) -> tuple[Path, Path, Path]:
    out_dir = Path(args.out_dir or cfg["output"]["dir"])
    clusters_dir = Path(args.clusters_dir or cfg["output"]["clusters_dir"])
    report = Path(args.report) if args.report else out_dir / cfg["output"]["report"]
    return out_dir, clusters_dir, report


def _dry_run(args: argparse.Namespace, cfg: dict, chunk_index: dict[str, dict],
             out_dir: Path, clusters_dir: Path) -> int:
    prompts = build_prompts(cfg)
    atom_cache, bad = load_atom_ledger(Path(args.ledger))
    atoms, _orphans = collect_atoms(atom_cache, chunk_index)
    bases = exact_merge(atoms)
    pairs = [] if args.no_merge else build_candidates(bases, cfg)
    merge_batches = build_merge_batches(pairs, bases, chunk_index, cfg, prompts)
    group_upper = len(split_batches(list(range(len(bases))), int(cfg["run"]["cluster_batch_size"])))
    cache, bad_rows = load_cache(out_dir / cfg["output"]["cache"])
    budget: list[int | None] = [int(args.limit) if args.limit and int(args.limit) > 0 else None]
    pending, reused = plan_batches(merge_batches, cache, bool(args.force),
                                   set(args.only or []), budget)
    print(f"原子 {len(atoms)} 条　精确归并 {len(bases)} 组　候选对 {len(pairs)} 对")
    print(f"归并批次 {len(merge_batches)} 个　已缓存 {reused}　本次待处理 {len(pending)}")
    print(f"分簇批次数上限 {group_upper} 个（按精确归并后的写法组计，LLM 合并只会减少）")
    print(f"模型 main={cfg['model']['main'] or '未设置'}"
          f"　并发 {cfg['run']['max_concurrency']}"
          f"　结构化 {cfg['api']['structured_mode']}"
          f"　schema {CLUSTER_SCHEMA_VERSION}"
          f"　阈值 {cfg['merge']['sim_threshold']}")
    if bad:
        print(f"atomize 账本有 {bad} 行无法解析")
    if bad_rows:
        print(f"聚类账本有 {bad_rows} 行无法解析")
    print(f"产物 → {clusters_dir}（terms.md、clusters.md、cluster_map.jsonl）")
    print(f"账本 → {out_dir / cfg['output']['cache']}")
    return 0


async def _pipeline(args: argparse.Namespace, cfg: dict, chunk_index: dict[str, dict],
                    client: Any, out_dir: Path, clusters_dir: Path) -> Stats:
    try:
        return await cluster_all(Path(args.ledger), chunk_index, cfg, client, out_dir, clusters_dir,
                                 force=bool(args.force), limit=int(args.limit or 0),
                                 only=set(args.only or []), no_merge=bool(args.no_merge))
    finally:
        closer = getattr(client, "close", None)
        if callable(closer):
            try:
                await closer()
            except Exception:                    # noqa: BLE001 关闭失败不影响已产出结果
                pass


def main() -> int:
    ap = argparse.ArgumentParser(
        prog="cluster",
        description="阶段三聚类：atomize 账本 + chunks.jsonl → clusters/ 术语索引与主题簇",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="例：python cluster_atoms.py ai/machina/atomize/atomize_cache.jsonl "
               "--chunks ai/machina/chunks/chunks.jsonl --config cluster.toml "
               "--out-dir ai/machina/cluster --clusters-dir ai/machina/clusters")
    ap.add_argument("ledger", nargs="?", help="atomize 账本 atomize_cache.jsonl 路径")
    ap.add_argument("--chunks", help="chunks.jsonl 路径")
    ap.add_argument("--config", help="TOML/JSON 配置")
    ap.add_argument("--init-config", metavar="PATH", help="生成配置模板后退出")
    ap.add_argument("--out-dir", help="账本、报告所在目录")
    ap.add_argument("--clusters-dir", help="主产物目录（terms.md、clusters.md、cluster_map.jsonl）")
    ap.add_argument("--report", help="报告路径")
    ap.add_argument("--limit", type=int, default=0, help="本次只处理前 N 个未完成批次，归并与分簇共用额度")
    ap.add_argument("--only", action="append", metavar="BATCH_ID",
                    help="只处理指定批次，可重复；配合 --force 做定点重判")
    ap.add_argument("--force", action="store_true", help="忽略账本，全部重跑")
    ap.add_argument("--concurrency", type=int, help="覆盖配置里的并发数")
    ap.add_argument("--dry-run", action="store_true", help="只打印计划，不调接口、不写文件")
    ap.add_argument("--no-merge", action="store_true", help="跳过 LLM 归并，只做精确归并（调试用）")
    args = ap.parse_args()

    if args.init_config:
        Path(args.init_config).write_text(CONFIG_TEMPLATE, encoding="utf-8")
        print(f"已生成配置模板：{args.init_config}")
        return 0

    if not args.ledger:
        ap.error("缺少 atomize 账本路径")
    if not args.chunks:
        ap.error("缺少 --chunks 块索引路径")

    cfg = load_config(args.config)
    if args.concurrency:
        cfg["run"]["max_concurrency"] = max(1, int(args.concurrency))

    chunk_index = load_chunks(Path(args.chunks))
    out_dir, clusters_dir, report_path = _resolve(args, cfg)

    if args.dry_run:
        return _dry_run(args, cfg, chunk_index, out_dir, clusters_dir)

    out_dir.mkdir(parents=True, exist_ok=True)
    try:
        client = make_client(cfg)
    except SystemExit as exc:
        print(str(exc), file=sys.stderr)
        return 2

    stats = asyncio.run(_pipeline(args, cfg, chunk_index, client, out_dir, clusters_dir))

    compact_cache(out_dir / cfg["output"]["cache"])
    report_path.parent.mkdir(parents=True, exist_ok=True)
    paths = {
        "clusters": clusters_dir,
        "cache": out_dir / cfg["output"]["cache"],
    }
    text = render_report(stats, cfg, paths)
    report_path.write_text(text, encoding="utf-8")
    print("\n" + text)

    if stats.batches_failed or not stats.clusters_written:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
