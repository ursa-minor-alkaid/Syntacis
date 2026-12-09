#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
atomize.py —— 阶段二原子化：chunks.jsonl → atoms/<序号>.jsonl

为什么要有这一层
----------------
逐块手写笔记依赖对话上下文，块一多就漂移：概括越来越长、引文被润色、术语不统一。
这里把原子化变成确定性脚本：每块独立请求、并发受控、结果落账本、字段由代码注入。

它做四件事
----------
1. 调 OpenAI 兼容接口，把每个块拆成高密度命题原子（kind/entity/claim/quote）；system 只放静态规则以命中 Prompt 缓存。
2. 结果写进账本 atomize_cache.jsonl，按块幂等：重跑跳过已完成块，块指纹变了自动重抽。
3. 编译成按讲义序号分组的 compiled/<前缀>.md 与 _index.md，每个原子含 kind、entity、claim 与逐字 quote，其余字段由代码注入。
4. 读 retry.jsonl 做靶向修复，只重跑报错块；也可用 --validate-cmd 自动修复到 ERROR 归零。

用法
----
    python atomize.py --init-config atomize.toml
    python atomize.py ai/machina/chunks/chunks.jsonl --config atomize.toml
    python atomize.py ai/machina/chunks/chunks.jsonl --config atomize.toml --limit 5
    python atomize.py ai/machina/chunks/chunks.jsonl --config atomize.toml --retry ai/machina/validation/retry.jsonl
    python atomize.py ai/machina/chunks/chunks.jsonl --config atomize.toml --validate-cmd "python validate_cards.py ..."

退出码：0 = 全部成功；1 = 有失败块或校验 ERROR 未归零；2 = 输入/配置/依赖问题。
"""

from __future__ import annotations

import argparse
import asyncio
import copy
import hashlib
import json
import os
import re
import subprocess
import sys
import time
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Literal

from pydantic import ConfigDict, Field, ValidationError, create_model

try:
    import tomllib
except ModuleNotFoundError:
    tomllib = None

SKILL_ROOT = Path(__file__).resolve().parents[1]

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
        "retry": "",
        "temperature": 0.2,
        "max_output_tokens": 2000,
    },
    "run": {
        "max_concurrency": 8,
        "min_visible_chars": 25,
        "json_repair_attempts": 2,
        "max_atoms_warn": 12,
    },
    "course": {
        "course_name": "",
    },
    "prompt": {
        "system": "",
        "repair": "",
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
retry = ""             # 修复用；留空则复用 main
temperature = 0.2
max_output_tokens = 2000   # 设为 0 则不传 max_tokens（部分新模型不接受该参数）

# ───────────── 运行参数 ─────────────
[run]
max_concurrency = 8          # 并发请求数，遇到 429 就往下调
min_visible_chars = 25       # 块可见字数低于此值直接记过短跳过，不调接口
json_repair_attempts = 2     # 解析或 Schema 校验失败后，带错误信息重问的次数
max_atoms_warn = 12          # 单块原子数超过此值时在报告里提示，不截断

# ───────────── 课程元信息（写进 system，影响 Prompt 缓存命中的稳定性）─────────────
[course]
course_name = ""   # 课程名，例如 免疫学；只作术语语境提示

# ───────────── 提示词外置覆盖 ─────────────
[prompt]
system = ""   # 可选：系统提示词文件路径，填了就整份覆盖内建版本
repair = ""   # 可选：修复提示词文件路径，填了就整份覆盖内建版本

# ───────────── 费用估算（只用于报告，不参与流程）─────────────
[cost]
input_per_mtok = 0.0    # 每百万输入 Token 的单价，货币单位自定
output_per_mtok = 0.0   # 每百万输出 Token 的单价

# ───────────── 输出 ─────────────
[output]
dir = "ai/machina/atomize"          # 账本、报告所在目录，相对当前工作目录（一般即项目根），不存在会自动新建
cache = "atomize_cache.jsonl"       # 账本，断点续跑靠它
report = "atomize-report.txt"
compiled_dir = "ai/machina/compiled"  # 主产物：<序号>.md 锚点 Markdown 与 _index.md 导航索引
jsonl_dir = ""                      # 可选：完整原子 JSONL 目录（保留 quote 与全部溯源字段）；留空不写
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
    """块指纹：正文、重叠上下文与表格角色任一变化都重抽，避免旧缓存误导。"""
    payload = "\n".join([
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
    """每个原子 = 类型 + 主语 + 高密度命题 + 逐字证据；全部字段必填、禁止多余键。"""
    fields: dict[str, Any] = {
        "kind": (Literal["fact", "mechanism", "compare", "case"],
                 Field(description="fact 定义/属性，mechanism 机制/步骤，compare 对比，case 案例")),
        "entity": (str, Field(description="核心主语或概念锚点，多个对比主体用英文逗号分隔")),
        "claim": (str, Field(description="补全主语、可脱离上下文读懂的高密度知识命题")),
        "quote": (str, Field(description="从 extract_target 逐字复制的核心证据片段，不改写")),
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

SYSTEM_TEMPLATE = '''你是课程笔记的原子化抽取器。每次只处理一个文本块，把块里的知识拆成互不重叠的原子。

【输出形状】
只输出一个 JSON 对象，结构为 {"atoms": [...], "no_atom_reason": "..."}。
atoms 为空时，no_atom_reason 写明这一块为什么拆不出原子；atoms 非空时，no_atom_reason 写空字符串。

【字段规则】
kind 四选一：
  fact      概念定义、核心属性、分类标准、关键阈值
  mechanism 因果链条、信号通路、免疫过程、技术原理或操作步骤
  compare   多维对比或结构化小表
  case      经典实验证据、动物模型、临床案例、代表药物与不良反应
entity 核心主语或概念锚点，2 到 18 字；多个对比主体用英文逗号分隔（如 TCR-T,CAR-T）；只写名词短语，不写动词长句。
claim 是给人读的命题。补全隐含主语，脱离上下文也能读懂；不出现「它/前者/该类细胞」。
  用自己的句法重写，不要整句照搬原文。原文提供事实，quote 负责逐字证据。
  通常 20 到 60 字；一句话能说清就不写两句。compare 表格不受这条限制。
  只留支撑命题所需的条件、机制与边界，删掉铺垫、重复、课堂提醒和举例。
  严禁改动或捏造任何分子名、标志物、药物名、百分比、剂量与年份。
  kind = compare 且原文是表格时，claim 直接输出精简后的 Markdown 表格。
quote 只供机械校验：从 <extract_target> 逐字复制的 10 到 40 个可见字的连续证据片段。
  不改写、不缩写、不跨段拼接；原文里的 HTML 标签不要写进 quote。

【写法】
第一句直接给判断、机制或结论，再补条件与边界。
主语明确，动词落实；少用无必要的「被」和空泛的名词化表达。
按中文语序写，少堆「的」，不写「这一现象体现了……」这类空壳句。
不用「值得注意的是」「综上所述」「总而言之」「毫无疑问」开头或收尾。
不写对偶式强调，也不凑三项排比、不堆近义词；直接说是什么。
命题之间的逻辑自己接上，不用「首先/其次/此外/同时」硬转场。
不向读者解释自己正在做什么，不写「本块介绍」「下面说明」。
原文的口语赘述可以删，术语、数值、条件和例外不能删。

【只看 extract_target】
<context_only> 是前块末尾，只用于补全代词与隐含主语。
quote 必须 100% 出自 <extract_target>；绝不允许从 <context_only> 抽新原子或复制 quote。

【原子性】
一个原子只对应一个断言、一个术语或一个关系。复合句里并列多个机制、步骤、对比项时拆成多个原子。
同一个块内不要重复同一个知识点。

【禁止空壳与死词】
不产出 entity 与 claim 相同、或只有名词罗列没有实质谓语的条目。
孤立的图示标签与单独的动作词（如 CD40、迁移、增殖、细胞）直接跳过。

【过滤教学事务】
课堂练习规则、作业与展示排期、课程更名、学时说明等非学科内容直接忽略。
整块只有这类内容时返回空 atoms，并在 no_atom_reason 说明。

【表格】
table_role = compare：必须合并为 1 条 kind = compare 原子，claim 保留精简后的 Markdown 表格，不要按单元格拆成丢主语的碎条。
table_role = catalog：清单型长表（临床试验注册表、文献清单）不逐行抄 NCT 编号、医院名、预计入组数；只提炼 1 到 2 条规律性总结，quote 摘表头或关键统计句。

【忠实原文】
只拆 <extract_target> 明确讲过的内容，不用外部知识补全。
原文缺图或断句处保留 [待核对原图] 标记，严禁脑补。

【课程】
__COURSE__
'''

FEWSHOT = '''
【正例｜机制重写与去指代】
块原文：树突状细胞（dendritic cell, DC）摄取抗原后经淋巴管迁移至引流淋巴结，将抗原肽-MHC 复合物呈递给初始 T 细胞，使其活化。没有淋巴引流的组织不通过这条路径启动适应性免疫应答。
输出：
{"atoms":[{"kind":"mechanism","entity":"树突状细胞","claim":"树突状细胞把抗原经淋巴管带到引流淋巴结，用抗原肽-MHC 复合物激活初始 T 细胞。","quote":"树突状细胞（dendritic cell, DC）摄取抗原后经淋巴管迁移至引流淋巴结"},{"kind":"fact","entity":"淋巴引流依赖","claim":"组织缺少淋巴引流时，适应性免疫应答无法通过这条路径启动。","quote":"没有淋巴引流的组织不通过这条路径启动适应性免疫应答。"}],"no_atom_reason":""}

【反例｜套话】
把 claim 写成「值得注意的是，树突状细胞在免疫应答中发挥了至关重要的作用」。形容词删掉后没有新增事实，属于套话。
把原文整句原样搬进 claim；quote 才是逐字证据，claim 要重写。

【正例｜对比表保型】
块原文：TCR-T 识别 MHC-肽复合物，适合胞内抗原；CAR-T 识别表面抗原，适合表面抗原。
输出：
{"atoms":[{"kind":"compare","entity":"TCR-T,CAR-T","claim":"| 维度 | TCR-T | CAR-T |\\n|---|---|---|\\n| 识别对象 | MHC-肽复合物 | 表面抗原 |\\n| 适用场景 | 胞内抗原 | 表面抗原 |","quote":"TCR-T 识别 MHC-肽复合物，适合胞内抗原"}],"no_atom_reason":""}

【反例｜对比表】
把上面这张表按单元格拆成「TCR-T」「胞内抗原」「CAR-T」四条，每条都缺少对照关系。
'''

REPAIR_RULES = '''
【本次是修复任务】
下面会给出块原文、该块当前原子、以及校验报出的问题。你的任务是只修这些问题，不重写整块。

修复规则：
1. 只改被点名的字段。没被点名的 entity 与 claim 逐字保留。
2. 不删除没有被点名的原子。报错原子修好后仍要输出。
3. 不新增原文没有的内容。
4. E06 无证据 / W07 quote 过短 / E07 quote 无出处 / W09 quote 被改写：换成本块原文真实存在的连续可见片段，去掉标签后仍要够 8 个字。
5. E01 缺字段：entity 为空补核心主语；claim 为空补完整命题；quote 为空补原文片段；kind 为空按内容补类型。
6. E09 跨区误抽：quote 来自 <context_only>，删除该原子，或从 <extract_target> 重新取证。
7. E10 空壳死词：删除该原子，或把 entity 与 claim 合并成有谓语的完整断言。
8. E11 实体或数值无出处：核对原文，把分子名、标志物、药物名、百分比、剂量、年份改回原文写法；原文没有的幻觉词必须删除。
9. 改写 claim 时保持同样的写法：重写，不摘抄；删套话，不删术语、数值、条件与例外。
10. 输出的仍是完整的 {"atoms": [...], "no_atom_reason": "..."}，覆盖该块的全部原子。
'''


@dataclass
class Prompts:
    system: str
    repair_system: str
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


def build_repair_system(cfg: dict, system_prompt: str) -> str:
    override = str(cfg["prompt"].get("repair") or "").strip()
    if override:
        return load_prompt_override(override)
    return system_prompt + "\n" + REPAIR_RULES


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
                   repair_system=build_repair_system(cfg, system),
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
    prev = str(chunk.get("prev_context") or "").strip()
    if prev:
        lines += [
            "<context_only>",
            "（以下为前块末尾，仅用于理解指代与补全主语，严禁从中抽取原子或复制 quote）",
            prev,
            "</context_only>",
            "",
        ]
    lines += ["<extract_target>", chunk.get("text", ""), "</extract_target>"]
    return "\n".join(lines)


def _issue_lines(items: list[dict]) -> str:
    lines: list[str] = []
    for i, it in enumerate(items, 1):
        head = f"{i}) 原子 {it.get('atom', '')}"
        if it.get("field"):
            head += f"　字段 {it['field']}"
        lines.append(head)
        if it.get("code"):
            lines.append(f"   - {it['code']}：{it.get('msg', '')}")
        for ln in str(it.get("detail") or "").splitlines():
            if ln.strip():
                lines.append(f"     {ln.strip()}")
    return "\n".join(lines) if lines else "（没有具体问题条目，按校验错误码自查）"


def build_repair_user(chunk: dict, atoms: list[dict], items: list[dict]) -> str:
    lines = [
        f"【待修复块】{chunk.get('chunk_id', '')}",
        f"doc: {chunk.get('doc', '')}",
        f"section_path: {chunk.get('section_path', '')}",
        f"table_role: {chunk.get('table_role', 'none')}",
        f"块序号: {int(chunk.get('order', 0) or 0) + 1}",
        "",
    ]
    prev = str(chunk.get("prev_context") or "").strip()
    if prev:
        lines += [
            "<context_only>",
            "（以下为前块末尾，仅用于理解指代与补全主语，严禁从中抽取原子或复制 quote）",
            prev,
            "</context_only>",
            "",
        ]
    lines += [
        "<extract_target>",
        chunk.get("text", ""),
        "</extract_target>",
        "",
        "【该块当前原子】",
        json.dumps(atoms, ensure_ascii=False, indent=2),
        "",
        "【必须修复的问题】",
        _issue_lines(items),
        "",
        "【输出要求】",
        "输出该块的完整原子数组，只改动上面点名的字段，其余字段逐字保留；",
        "不删除未被点名的原子；不新增原文没有的内容。只输出 JSON，不要解释。",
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
class Stats:
    total: int = 0
    reused: int = 0
    processed: int = 0
    ok: int = 0
    empty: int = 0
    skipped: int = 0
    failed: int = 0
    repaired: int = 0
    repair_failed: int = 0
    repaired_ids: list[str] = field(default_factory=list)
    atoms: int = 0
    run_atoms: int = 0
    deduped: int = 0
    source_visible_chars: int = 0
    compiled_chars: int = 0
    prompt_tokens: int = 0
    completion_tokens: int = 0
    atom_files: list[str] = field(default_factory=list)
    index_path: str = ""
    overfull: list[tuple[str, int]] = field(default_factory=list)
    failed_items: list[tuple[str, str]] = field(default_factory=list)
    empty_items: list[tuple[str, str]] = field(default_factory=list)
    error_history: list[int] = field(default_factory=list)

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
    source = f"[{doc or 'doc'} chunk#{order + 1}]"
    prefix = doc_prefix(doc)
    rows: list[dict] = []
    for idx, atom in enumerate(atoms, 1):
        rows.append({
            "id": f"{cid}-a{idx:02d}",
            "short_id": f"{prefix}-{order + 1:02d}.{idx}",
            "kind": str(atom.get("kind", "") or "").strip(),
            "entity": str(atom.get("entity", "") or "").strip(),
            "claim": str(atom.get("claim", "") or "").strip(),
            "quote": str(atom.get("quote", "") or "").strip(),
            "chunk_id": cid,
            "doc": doc,
            "order": order,
            "section_path": section_path,
            "source": source,
        })
    return rows


def row_to_model_atom(row: dict) -> dict:
    """修复时把账本行还原成模型字段形状。"""
    return {
        "kind": str(row.get("kind", "") or ""),
        "entity": str(row.get("entity", "") or ""),
        "claim": str(row.get("claim", "") or ""),
        "quote": str(row.get("quote", "") or ""),
    }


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

    async def _run_one(self, chunk: dict, model: str, messages: list[dict],
                       repair: bool = False) -> ChunkResult:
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
            if repair:
                return ChunkResult(chunk_id=cid, status="failed", model=model,
                                   prompt_tokens=pt, completion_tokens=ct,
                                   latency_ms=latency, attempts=attempts,
                                   error="修复返回空原子，保留账本里的旧原子")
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

    async def run_repair(self, rows: list[dict], chunks_by_id: dict[str, dict]) -> None:
        pending: list[tuple[dict, dict, dict]] = []
        for row in rows:
            cid = str(row.get("chunk_id", "") or "")
            chunk = chunks_by_id.get(cid)
            if chunk is None:
                self.stats.failed_items.append((cid, "块不在 chunks.jsonl 里，修复无意义"))
                self.stats.repair_failed += 1
                continue
            cached = self.cache.get(cid)
            if not cached or cached.get("status") != "ok" or not cached.get("atoms"):
                self.stats.failed_items.append((cid, "账本里没有该块的有效原子，先正常原子化"))
                self.stats.repair_failed += 1
                continue
            pending.append((row, chunk, cached))
        if not pending:
            return

        sem = asyncio.Semaphore(max(1, int(self.cfg["run"]["max_concurrency"])))
        progress = Progress(len(pending), "修复 ")
        model = str(self.cfg["model"]["retry"] or self.cfg["model"]["main"] or "").strip()

        async def worker(item: tuple[dict, dict, dict]) -> None:
            row, chunk, cached = item
            async with sem:
                atoms = [row_to_model_atom(a) for a in cached.get("atoms") or []]
                items = row.get("items") or []
                messages = [
                    {"role": "system", "content": self.prompts.repair_system},
                    {"role": "user", "content": build_repair_user(chunk, atoms, items)},
                ]
                result = await self._run_one(chunk, model, messages, repair=True)
                if result.status == "ok":
                    self.stats.repaired += 1
                    self.stats.repaired_ids.append(result.chunk_id)
                else:
                    self.stats.repair_failed += 1
                    self.stats.failed_items.append((result.chunk_id, result.error))
                # 修复失败不覆盖旧卡，只补一行修复记录，下一轮还能再修
                if result.status == "ok":
                    await self.ledger.add(result, chunk)
                else:
                    await self._touch_failure(result, chunk)
                self.stats.add_tokens(result.prompt_tokens, result.completion_tokens)
                progress.tick(result)

        await asyncio.gather(*(worker(x) for x in pending))
        progress.close()

    async def _touch_failure(self, result: ChunkResult, chunk: dict) -> None:
        """修复失败时只记账不删卡：保留旧的 ok 状态，下一轮还能再修。"""
        async with self.ledger.lock:
            row = dict(self.cache.get(result.chunk_id) or {})
            if not row:
                return
            row["last_repair_error"] = result.error
            row["last_repair_at"] = datetime.now().strftime("%Y-%m-%dT%H:%M:%S")
            self.ledger.path.parent.mkdir(parents=True, exist_ok=True)
            with self.ledger.path.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(row, ensure_ascii=False) + "\n")
            self.cache[result.chunk_id] = row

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


def norm_claim(text: str) -> str:
    """去重用的归一化：去掉标点、空白与符号，只留字母数字与汉字。"""
    return re.sub(r"[\W_]+", "", str(text or "")).lower()


def dedup_doc_atoms(atoms: list[dict], window: int = 40) -> tuple[list[dict], int]:
    """文档内轻去重：完全重复丢弃；同节或相邻块的包含关系保留信息更全的一条。"""
    seen: set[str] = set()
    kept: list[dict] = []
    dropped = 0
    for atom in atoms:
        key = norm_claim(atom.get("claim"))
        if key and key in seen:
            dropped += 1
            continue
        if key:
            seen.add(key)
        kept.append(atom)

    drop: set[int] = set()
    for i, atom in enumerate(kept):
        claim = str(atom.get("claim") or "")
        a_norm = norm_claim(claim)
        if not a_norm or atom.get("kind") == "compare" or "|" in claim:
            continue
        for j in range(max(0, i - window), i):
            if j in drop:
                continue
            other = kept[j]
            if other.get("kind") != atom.get("kind"):
                continue
            same_section = str(other.get("section_path") or "") == str(atom.get("section_path") or "")
            near_chunk = abs(int(other.get("order", 0) or 0) - int(atom.get("order", 0) or 0)) <= 1
            if not (same_section or near_chunk):
                continue
            b_norm = norm_claim(other.get("claim"))
            if len(b_norm) > len(a_norm) and a_norm in b_norm:
                drop.add(i)
                break
            if len(a_norm) > len(b_norm) and b_norm in a_norm:
                drop.add(j)
                break
    if drop:
        kept = [a for idx, a in enumerate(kept) if idx not in drop]
        dropped += len(drop)
    return kept, dropped


def _short_id(atom: dict) -> str:
    sid = str(atom.get("short_id") or "").strip()
    if sid:
        return sid
    prefix = doc_prefix(str(atom.get("doc") or ""))
    order = int(atom.get("order", 0) or 0)
    m = re.search(r"-a(\d+)$", str(atom.get("id") or ""))
    idx = int(m.group(1)) if m else 0
    return f"{prefix}-{order + 1:02d}.{idx}"


def render_compiled_doc(doc_name: str, atoms: list[dict]) -> str:
    """锚点 Markdown：## 小节 + 每行一条 [short_id|kind|entity] claim，不写 quote。"""
    lines = [f"# {doc_name}", ""]
    current: str | None = None
    for atom in atoms:
        section = str(atom.get("section_path") or "").strip() or "未分组"
        if section != current:
            if current is not None:
                lines.append("")
            lines += [f"## {section}", ""]
            current = section
        head = (f"- [{_short_id(atom)}|{str(atom.get('kind') or '').strip()}"
                f"|{str(atom.get('entity') or '').strip()}]")
        claim = str(atom.get("claim") or "").strip()
        if "\n" in claim:
            lines.append(head)
            for ln in claim.splitlines():
                lines.append("  " + ln if ln.strip() else "")
        else:
            lines.append(f"{head} {claim}")
    return "\n".join(lines).rstrip() + "\n"


def render_index(prefix_docs: dict[str, str], groups: dict[str, list[dict]]) -> str:
    """全局导航索引：每讲按小节列原子数、编译字符数与核心实体。"""
    lines = ["# 原子索引", "",
             "每讲按小节列出原子数、编译字符数与核心实体，供下游跨讲去重与大纲重组。", ""]
    for prefix in sorted(groups):
        atoms = groups[prefix]
        lines += [f"## {prefix_docs[prefix]}", ""]
        if not atoms:
            lines += ["（无原子）", ""]
            continue
        buckets: dict[str, list[dict]] = {}
        for atom in atoms:
            section = str(atom.get("section_path") or "").strip() or "未分组"
            buckets.setdefault(section, []).append(atom)
        for section, items in buckets.items():
            entities: list[str] = []
            for atom in items:
                ent = str(atom.get("entity") or "").strip()
                if ent and ent not in entities:
                    entities.append(ent)
            chars = sum(len(str(a.get("claim") or "")) for a in items)
            lines.append(f"- **{section}**：{len(items)} 条 · {chars} 字符 · "
                         f"{'、'.join(entities[:15]) or '—'}")
        lines.append("")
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
    """按讲义序号编译锚点 Markdown 与导航索引；完整 JSONL 仅在配置 jsonl_dir 时写出。"""
    prefix_docs = check_doc_prefixes(chunks)
    raw: dict[str, list[dict]] = {prefix: [] for prefix in prefix_docs}
    seen: set[str] = set()
    overfull: list[tuple[str, int]] = []
    warn_at = int(cfg["run"].get("max_atoms_warn", 12) or 0)

    for chunk in chunks:
        cid = str(chunk.get("chunk_id", ""))
        row = cache.get(cid)
        if not row or row.get("status") != "ok":
            continue
        atoms = row.get("atoms") or []
        if warn_at and len(atoms) > warn_at:
            overfull.append((cid, len(atoms)))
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
            atoms, dropped = dedup_doc_atoms(atoms)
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
        if path.is_file() and path.name not in expected and path.name != "_index.md":
            path.unlink()
    index_path = compiled_dir / "_index.md"
    index_path.write_text(render_index(prefix_docs, groups), encoding="utf-8")

    jsonl_dir = str(cfg["output"].get("jsonl_dir") or "").strip()
    if jsonl_dir:
        _write_jsonl(Path(jsonl_dir), groups)

    rows = [atom for prefix in sorted(groups) for atom in groups[prefix]]
    if stats is not None:
        stats.atoms = len(rows)
        stats.deduped = total_deduped
        stats.overfull = overfull
        stats.atom_files = sorted(expected)
        stats.compiled_chars = compiled_chars
        stats.source_visible_chars = sum(
            int(chunk.get("n_visible_chars") or 0) for chunk in chunks)
        stats.index_path = str(index_path)
    return rows


# ══════════════════════════ 修复与自动循环 ══════════════════════════

def _attach_issue_details(rows: list[dict], data: dict | None) -> list[dict]:
    """把 validate-result.json 里 ERROR 的 field 与 detail 关联到每个坏原子。"""
    details: dict[str, list[dict]] = {}
    for issue in (data or {}).get("issues", []) or []:
        if issue.get("level") != "ERROR":
            continue
        atom_id = str(issue.get("atom") or "")
        if atom_id:
            details.setdefault(atom_id, []).append(issue)

    for row in rows:
        items: list[dict] = []
        for bad in row.get("atoms") or []:
            atom_id = str(bad.get("atom") or "")
            extra = details.get(atom_id, [])
            fields: list[str] = []
            for issue in extra:
                fname = str(issue.get("field") or "").strip()
                if fname and fname not in fields:
                    fields.append(fname)
            items.append({
                "atom": atom_id,
                "code": bad.get("code", ""),
                "msg": bad.get("msg", ""),
                "field": "、".join(fields),
                "detail": "\n".join(str(x.get("detail") or "") for x in extra if x.get("detail")),
            })
        row["items"] = items
    return rows


def load_retry_rows(path: Path, validate_result: Path | None = None) -> list[dict]:
    if not path.exists():
        sys.exit(f"重跑清单不存在：{path}")
    rows: list[dict] = []
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            d = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(d, dict) and d.get("chunk_id"):
            rows.append(d)

    data: dict = {}
    if validate_result and validate_result.exists():
        try:
            data = json.loads(validate_result.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            data = {}
    return _attach_issue_details(rows, data)


def retry_rows_from_result(data: dict) -> list[dict]:
    rows = data.get("retry")
    if not isinstance(rows, list):
        return []
    out = []
    for row in rows:
        if isinstance(row, dict) and row.get("chunk_id"):
            out.append(dict(row))
    return _attach_issue_details(out, data)


def read_validate_result(path: Path) -> tuple[int, dict]:
    if not path.exists():
        return -1, {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return -1, {}
    stats = (data.get("stats") or {})
    errors = int((stats.get("by_level") or {}).get("ERROR", 0) or 0)
    return errors, data


def run_validate_cmd(cmd: str) -> int:
    print(f"\n执行校验：{cmd}")
    proc = subprocess.run(cmd, shell=True)
    return int(proc.returncode)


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

    compile_outputs(chunks, cache, cfg, compiled_dir, stats, dedup=dedup)
    return stats


async def repair_all(chunks: list[dict], cfg: dict, client: Any, out_dir: Path,
                     compiled_dir: Path, rows: list[dict], dedup: bool = True) -> Stats:
    prompts = build_prompts(cfg)
    cache_path = out_dir / cfg["output"]["cache"]
    cache, _bad = load_cache(cache_path)
    stats = Stats(total=len(chunks))
    ledger = Ledger(cache_path, cache)
    chunks_by_id = {str(c.get("chunk_id", "")): c for c in chunks}
    runner = Runner(cfg, prompts, client, ledger, cache, stats)
    await runner.run_repair(rows, chunks_by_id)
    compile_outputs(chunks, cache, cfg, compiled_dir, stats, dedup=dedup)
    return stats


# ══════════════════════════ 报告 ══════════════════════════

def render_report(stats: Stats, cfg: dict, paths: dict) -> str:
    L = ["═" * 74, "atomize —— 原子化报告", "═" * 74]
    L.append(f"块 {stats.total} 个　复用账本 {stats.reused}　本轮处理 {stats.processed}"
             f"　原子 {stats.atoms} 条（文档内去重 {stats.deduped} 条）")
    L.append(f"ok {stats.ok}　零产出 {stats.empty}　失败 {stats.failed}　过短跳过 {stats.skipped}"
             f"　修复成功 {stats.repaired}　修复失败 {stats.repair_failed}")
    if stats.ok:
        L.append(f"块均 {stats.run_atoms / max(1, stats.ok):.1f} 条（按本轮成功块计）")
    if stats.source_visible_chars:
        ratio = stats.compiled_chars / stats.source_visible_chars
        L.append(f"压缩：原文可见 {stats.source_visible_chars} 字符 → 编译后 "
                 f"{stats.compiled_chars} 字符（{ratio:.0%}）")
    L.append("")
    L.append(f"Token：输入 {stats.prompt_tokens}　输出 {stats.completion_tokens}")
    price_in = float(cfg["cost"].get("input_per_mtok") or 0)
    price_out = float(cfg["cost"].get("output_per_mtok") or 0)
    if price_in or price_out:
        money = stats.prompt_tokens / 1e6 * price_in + stats.completion_tokens / 1e6 * price_out
        L.append(f"费用估算：{money:.4f}（按配置单价）")
    else:
        L.append("费用估算：未配置单价，跳过")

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
    if stats.overfull:
        L += ["", f"【单块原子偏多 {len(stats.overfull)} 个（阈值 {cfg['run']['max_atoms_warn']}）】"]
        for cid, n in stats.overfull[:20]:
            L.append(f"  · {cid}：{n} 条")
    if stats.error_history:
        L += ["", "校验轮次 ERROR 序列：" + " → ".join(str(x) for x in stats.error_history)]

    L += ["", "产物：",
          f"  {paths.get('compiled', '')}（{len(stats.atom_files)} 个序号 Markdown，主产物）",
          f"  {paths.get('index', '')}（全局导航索引）",
          f"  {paths.get('cache', '')}"]
    if paths.get("jsonl"):
        L.append(f"  {paths['jsonl']}（完整 JSONL，含 quote 与溯源字段）")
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
    stats: Stats
    if args.retry:
        rows = load_retry_rows(Path(args.retry),
                               Path(args.validate_result) if args.validate_result else None)
        stats = await repair_all(chunks, cfg, client, out_dir, compiled_dir, rows, dedup=dedup)
    else:
        stats = await extract_all(chunks, cfg, client, out_dir, compiled_dir,
                                  force=bool(args.force), limit=int(args.limit or 0),
                                  only=set(args.only or []), dedup=dedup)

    if not args.validate_cmd:
        return stats

    result_path = Path(args.validate_result) if args.validate_result else None
    if result_path is None:
        sys.exit("--validate-cmd 需要同时给出 --validate-result 指向 validate-result.json")
    rounds = 0
    max_rounds = max(0, int(args.max_retry_rounds))
    while True:
        rc = await asyncio.to_thread(run_validate_cmd, args.validate_cmd)
        errors, data = read_validate_result(result_path)
        stats.error_history.append(errors)
        if rc == 2 or errors < 0:
            print("⚠ 校验命令返回异常或结果文件不可读，自动修复停止")
            break
        if errors == 0 or rounds >= max_rounds:
            break
        rows = retry_rows_from_result(data)
        if not rows:
            print("⚠ 有 ERROR 但重跑清单为空，自动修复停止")
            break
        print(f"\n第 {rounds + 1} 轮修复：{len(rows)} 个块")
        st = await repair_all(chunks, cfg, client, out_dir, compiled_dir, rows, dedup=dedup)
        done = set(st.repaired_ids)
        stats.repaired += len(done)
        stats.repair_failed += st.repair_failed
        stats.failed_items = [x for x in stats.failed_items if x[0] not in done]
        stats.failed_items += [x for x in st.failed_items if x[0] not in done]
        stats.add_tokens(st.prompt_tokens, st.completion_tokens)
        stats.atoms = st.atoms
        stats.deduped = st.deduped
        stats.compiled_chars = st.compiled_chars
        stats.source_visible_chars = st.source_visible_chars
        stats.index_path = st.index_path
        stats.atom_files = st.atom_files
        stats.overfull = st.overfull
        rounds += 1
    return stats


def main() -> int:
    ap = argparse.ArgumentParser(
        prog="atomize",
        description="阶段二原子化：chunks.jsonl → compiled/<序号>.md 与 _index.md",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="例：python atomize.py chunks/chunks.jsonl --config atomize.toml "
               "--compiled-dir compiled --limit 5")
    ap.add_argument("chunks", nargs="?", help="chunks.jsonl 路径")
    ap.add_argument("--config", help="TOML/JSON 配置")
    ap.add_argument("--init-config", metavar="PATH", help="生成配置模板后退出")
    ap.add_argument("--out-dir", help="账本、报告所在目录")
    ap.add_argument("--compiled-dir", help="锚点 Markdown 主产物目录（<序号>.md 与该 _index.md）")
    ap.add_argument("--jsonl-dir", help="可选：完整原子 JSONL 输出目录（保留 quote 与溯源字段）")
    ap.add_argument("--no-dedup", action="store_true", help="关闭文档内轻去重（调试用）")
    ap.add_argument("--report", help="报告路径")
    ap.add_argument("--limit", type=int, default=0, help="本次只处理前 N 个未完成块")
    ap.add_argument("--only", action="append", metavar="CHUNK_ID",
                    help="只处理指定 chunk_id，可重复；配合 --force 做定点重抽")
    ap.add_argument("--force", action="store_true", help="忽略账本，全部重跑")
    ap.add_argument("--concurrency", type=int, help="覆盖配置里的并发数")
    ap.add_argument("--retry", metavar="RETRY_JSONL", help="只修复 retry.jsonl 里列出的块")
    ap.add_argument("--validate-result", metavar="PATH", help="validate-result.json 路径")
    ap.add_argument("--validate-cmd", metavar="CMD", help="原子化后执行的校验命令")
    ap.add_argument("--max-retry-rounds", type=int, default=2, help="自动修复的最大轮次")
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
              f"　retry={cfg['model']['retry'] or '同 main'}"
              f"　并发 {cfg['run']['max_concurrency']}"
              f"　结构化 {cfg['api']['structured_mode']}")
        if bad:
            print(f"账本有 {bad} 行无法解析")
        files = "、".join(f"{p}.md" for p in sorted(prefix_docs))
        print(f"编译产物 → {compiled_dir}（{len(prefix_docs)} 个序号文件：{files}）")
        print(f"导航索引 → {compiled_dir / '_index.md'}")
        print(f"账本 → {out_dir / cfg['output']['cache']}")
        print("产物格式 → 锚点 Markdown（不写 quote）")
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
        "index": compiled_dir / "_index.md",
        "cache": out_dir / cfg["output"]["cache"],
    }
    jsonl_dir = str(cfg["output"].get("jsonl_dir") or "").strip()
    if jsonl_dir:
        paths["jsonl"] = Path(jsonl_dir)
    text = render_report(stats, cfg, paths)
    report_path.write_text(text, encoding="utf-8")
    print("\n" + text)

    if stats.failed or stats.repair_failed:
        return 1
    if stats.error_history and stats.error_history[-1] != 0:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
