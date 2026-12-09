#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
validate_cards.py —— 原子化产物校验：atoms/<序号>.jsonl → 报告 / 送审 / 重抽清单

为什么这一层必须有，而且必须是脚本
----------------------------------
模型自检等于没检。原子化阶段最常见的隐性 bug 是：它把 quote 写得很像原文，
实际改了字、换了词，或者根本不是这一块里的句子。唯一可靠的防线是【把 quote 拉回原文比对】。

本脚本只做四件事
----------------
1. 形状校验：id、kind、entity、claim、quote、chunk_id 齐不齐，id 重不重（账本与旧紧凑行会自动展开成原子）。
2. 溯源校验：chunk_id 存在吗？quote 真是本块正文的连续片段吗？是否误取自 prev_context？（防幻觉的核心）
3. 覆盖检查：长块一条原子都没有时报警，抓整块漏抽。
4. 分流：ERROR 进 retry.jsonl（只重跑出问题的块），WARN 进 review.md。

它不做的事：不去重、不聚类、不改原子、不判断内容对不对。

快速开始
--------
    python validate_cards.py --init-config validate.toml
    python validate_cards.py ai/machina/atoms --config validate.toml --chunks ai/machina/chunks/chunks.jsonl
    python validate_cards.py ai/machina/atoms --chunks ai/machina/chunks/chunks.jsonl --cache ai/machina/atomize/atomize_cache.jsonl

退出码：0 = 无 ERROR；1 = 有 ERROR（CI 可用）；2 = 输入/配置问题。
"""

from __future__ import annotations

import argparse
import difflib
import json
import re
import sys
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path

try:
    import tomllib
except ModuleNotFoundError:
    tomllib = None

DEFAULT_CONFIG = {
    "input": {
        "atoms": "ai/machina/atomize/atomize_cache.jsonl",
        "chunks": "ai/machina/chunks/chunks.jsonl",
        "cache": "",
        "glob": ["*.jsonl", "*.json"],
        "encoding": "utf-8",
    },
    "fields": {
        "id": ["id"],
        "kind": ["kind"],
        "entity": ["entity"],
        "claim": ["claim"],
        "quote": ["quote"],
        "chunk_id": ["chunk_id"],
        "required": ["id", "kind", "entity", "claim", "quote", "chunk_id"],
    },
    "checks": {
        "required": True,
        "id_unique": True,
        "chunk_exists": True,
        "require_quote": True,
        "quote_grounded": True,
        "quote_in_chunk": True,
        "overlap_leak": True,
        "dead_atom": True,
        "entity_grounded": True,
        "table_shred_warn": True,
        "chunk_coverage": True,
    },
    "limits": {
        "min_quote_chars": 8,
        "min_coverage": 0.85,
        "min_claim_chars": 10,
        "min_claim_info_chars": 6,
        "min_chars_warn": 120,
    },
    "output": {
        "report": "validate-report.txt",
        "review": "review.md",
        "retry": "retry.jsonl",
        "result": "validate-result.json",
    },
}

CONFIG_TEMPLATE = """# validate_cards 配置模板
# 校验原子账本或完整 JSONL。通常只需要改 [input] 的路径。

# ───────────── 输入 ─────────────
[input]
atoms  = "ai/machina/atomize/atomize_cache.jsonl"  # 账本、完整原子 JSONL，或其目录
chunks = "ai/machina/chunks/chunks.jsonl"     # chunk_notes.py 的产出，用来回查原文
cache  = ""                       # 可选：另指一份账本，用来读取零产出原因
glob   = ["*.jsonl", "*.json"]
encoding = "utf-8"

# ───────────── 字段映射 ─────────────
# 左边是【规范名】（脚本内部用），右边是原子行里实际写的名字（可写多个别名）
[fields]
id       = ["id"]
kind     = ["kind"]
entity   = ["entity"]
claim    = ["claim"]
quote    = ["quote"]              # 防幻觉的核心字段：必须是 extract_target 原文连续片段
chunk_id = ["chunk_id"]

# 必填项（规范名）
required = ["id", "kind", "entity", "claim", "quote", "chunk_id"]

# ───────────── 检查开关 ─────────────
[checks]
required        = true   # 缺必填字段
id_unique       = true   # id 重复
chunk_exists    = true   # chunk_id 能在 chunks.jsonl 里找到
require_quote   = true   # 必须有 quote
quote_grounded  = true   # quote 必须是本块正文的连续片段 ← 最重要的一条
quote_in_chunk  = true   # quote 必须落在它声明的那个 chunk 里
overlap_leak    = true   # quote 来自 prev_context → E09 跨区误抽
dead_atom       = true   # entity == claim 或信息量不足 → E10 空壳死词
entity_grounded = true   # claim 里的分子名、缩写、数字必须在原文有出处 → E11
table_shred_warn = true  # 对比表未产出 compare 原子 → W10
chunk_coverage  = true   # 块零产出检测（抓整块漏抽）

# ───────────── 阈值 ─────────────
[limits]
min_quote_chars = 8      # 太短的证据片段没有鉴别力
min_coverage    = 0.85   # 子串匹配失败时，接近度高于此值只记 WARN（改写），低于则 ERROR（幻觉）
min_claim_chars = 10     # 非 compare 原子的 claim 归一化后最少字符数
min_claim_info_chars = 6 # 去掉 entity 后 claim 仍应保留的信息字符数
min_chars_warn  = 120    # 块可见字数达到此值却零产出 → W08，防止整块漏抽

# ───────────── 输出 ─────────────
[output]
report = "validate-report.txt"
review = "review.md"          # 给 LLM 或你自己看的清单
retry  = "retry.jsonl"        # 按 chunk 聚合，只重跑这些块
result = "validate-result.json"
"""

LEVEL_ORDER = {"ERROR": 0, "WARN": 1, "INFO": 2}

# 每个问题码对应的修复动作（给人看，不是给机器执行）
FIX_HINT = {
    "E01": "补字段。让模型只补这一个字段，不要整块重写，否则会把已通过的内容改坏",
    "E04": "id 撞了：检查是否重复编译了同一个块",
    "E05": "核对 chunk_id；如果原文确实没有这块，说明原子不是从这批材料抽的",
    "E06": "补 quote：从 extract_target 原样复制一句，不能概括",
    "E07": "把该块正文发给模型，要求它只输出原文真实存在的句子；编的就删",
    "E08": "chunk_id 写错了，改成引用实际所在的那一块",
    "E09": "quote 来自 prev_context：删除该原子，或从 extract_target 重新取证",
    "E10": "空壳死词：删除，或把 entity 与 claim 合并成有谓语的完整断言",
    "E11": "claim 里的分子名或数值在原文找不到：改回原文写法，原文没有就删",
    "W07": "证据片段太短没有鉴别力：换一句更完整的原文",
    "W08": "这一块没抽到原子：确认原文确实无内容，或只有图片/流程提示词",
    "W09": "quote 被改写过：让模型只复制原文，不要润色",
    "W10": "对比表疑似碎裂：改成 1 条 kind=compare 原子，claim 保留精简 Markdown 表格",
}


def fix_hint(code: str) -> str:
    for prefix, hint in FIX_HINT.items():
        if code.startswith(prefix):
            return hint
    return ""


# ══════════════════════════ 配置 ══════════════════════════

def _deep_update(base: dict, extra: dict) -> dict:
    for k, v in extra.items():
        if isinstance(v, dict) and isinstance(base.get(k), dict):
            _deep_update(base[k], v)
        else:
            base[k] = v
    return base


def load_config(path: str | None) -> dict:
    cfg = json.loads(json.dumps(DEFAULT_CONFIG))
    if not path:
        return cfg
    p = Path(path)
    if not p.exists():
        sys.exit(f"配置文件不存在：{path}（先用 --init-config 生成）")
    raw = p.read_text(encoding="utf-8")
    if p.suffix.lower() == ".json":
        return _deep_update(cfg, json.loads(raw))
    if tomllib is None:
        sys.exit("Python < 3.11 不支持 TOML，请用 .json 配置或升级 Python")
    return _deep_update(cfg, tomllib.loads(raw))


# ══════════════════════════ 文本归一化 ══════════════════════════

HTML_CONTAINER_RE = re.compile(r"<(svg|style|script)\b[^>]*>.*?</\1\s*>", re.I | re.S)
HTML_COMMENT_RE = re.compile(r"<!--.*?-->", re.S)
MD_IMAGE_RE = re.compile(r"!\[[^\]]*\]\([^)]+\)")
_TAG_NAMES = (
    "img|mark|b|i|u|s|em|strong|sub|sup|span|a|font|center|kbd|small|del|ins|"
    "figure|figcaption|details|summary|table|thead|tbody|tfoot|tr|td|th|p|div|"
    "video|audio|source|br|hr|li|ul|ol|dl|dt|dd|blockquote|pre|code|h[1-6]"
)
HTML_TAG_RE = re.compile(rf"</?(?:{_TAG_NAMES})\b[^>]*>", re.I)


def _skip_ranges(s: str) -> list[tuple[int, int]]:
    """归一化时要跳过的区间：容器整体、注释、Markdown 图片、HTML 标签外壳。"""
    spans = [m.span() for m in HTML_CONTAINER_RE.finditer(s)]
    spans += [m.span() for m in HTML_COMMENT_RE.finditer(s)]
    spans += [m.span() for m in MD_IMAGE_RE.finditer(s)]
    spans += [m.span() for m in HTML_TAG_RE.finditer(s)]
    spans.sort()
    merged: list[tuple[int, int]] = []
    for a, b in spans:
        if merged and a <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], b))
        else:
            merged.append((a, b))
    return merged


def norm_with_map(s: str) -> tuple[str, list[int]]:
    """返回 (归一化文本, 每个保留字符在原文里的下标)。"""
    s = s or ""
    ranges = _skip_ranges(s)
    out: list[str] = []
    pos: list[int] = []
    ri = 0
    for i, ch in enumerate(s):
        while ri < len(ranges) and ranges[ri][1] <= i:
            ri += 1
        if ri < len(ranges) and ranges[ri][0] <= i < ranges[ri][1]:
            continue
        # NFKC 会把部分字符拆成多个，逐个字符落位才能保证 norm 串与下标一一对应。
        for c in unicodedata.normalize("NFKC", ch).lower():
            if unicodedata.category(c)[0] in "LN":
                out.append(c)
                pos.append(i)
    return "".join(out), pos


def norm(s: str) -> str:
    """NFKC + 小写 + 去标签/标点/空白。两边同样处理，公式符号差异不影响判断。"""
    return norm_with_map(s)[0]


def ngrams(s: str, n: int = 3) -> set[str]:
    s = norm(s)
    if len(s) < n:
        return {s} if s else set()
    return {s[i:i + n] for i in range(len(s) - n + 1)}


def coverage(piece: str, text: str) -> float:
    """短句与原文的接近程度：3-gram 重合度与局部序列相似度取较大者。"""
    a = ngrams(piece)
    if not a:
        return 0.0
    gram = len(a & ngrams(text)) / len(a)

    p_n, tx_n = norm(piece), norm(text)
    sm = difflib.SequenceMatcher(None, p_n, tx_n, autojunk=False)
    m = sm.find_longest_match(0, len(p_n), 0, len(tx_n))
    if m.size == 0:
        return gram
    L = len(p_n)
    lo = max(0, m.b - 2 * L)
    region = tx_n[lo:min(len(tx_n), m.b + m.size + 2 * L)]
    best = 0.0
    for i in range(max(1, len(region) - L + 1)):
        r = difflib.SequenceMatcher(None, p_n, region[i:i + L], autojunk=False).ratio()
        if r > best:
            best = r
            if best >= 0.99:
                break
    return max(gram, best)


def best_match(piece: str, text: str) -> str:
    """在原文里找与短句最接近的片段，用于 review 里的原文对照。"""
    p_n, _ = norm_with_map(piece)
    tx_n, pos = norm_with_map(text)
    if not p_n or not tx_n:
        return ""
    m = difflib.SequenceMatcher(None, p_n, tx_n, autojunk=False) \
        .find_longest_match(0, len(p_n), 0, len(tx_n))
    if m.size == 0:
        return ""
    lo = pos[m.b] if m.b < len(pos) else 0
    hi_i = min(len(pos) - 1, m.b + m.size - 1)
    hi = pos[hi_i] + 1 if pos else 0
    return text[max(0, lo - 15):min(len(text), hi + 15)].replace("\n", " ").strip()


# ══════════════════════════ 敏感实体与数值 ══════════════════════════

_DASHES = "‐‑‒–—―"
_TOKEN_RE = re.compile(r"[A-Za-z][A-Za-z0-9]*(?:[-–—/*][A-Za-z0-9α-ωΑ-Ωγβ]+)*")
_GENERIC_ABBR = {"vs", "eg", "ie", "and", "or", "not", "url", "pdf", "md",
                 "html", "json", "csv", "api"}
_NUM_PATTERNS = [
    re.compile(r"\d+(?:\.\d+)?\s*%", re.I),
    re.compile(r"-?\d+(?:\.\d+)?\s*(?:℃|°C)", re.I),
    re.compile(r"\b(?:19|20)\d{2}\b", re.I),
    re.compile(r"\d+\s*\^\s*\{?\d+\}?", re.I),
    re.compile(r"\d+(?:\.\d+)?\s*(?:μl|µl|ul|ml|mL|mg|kg|μg|µg|ng|mmol|mol|"
               r"mM|μM|µM|nM|min|级|万|亿)", re.I),
]


def _norm_symbol(s: str) -> str:
    """NFKC + 小写 + 统一连字符，供宽松比对。"""
    t = unicodedata.normalize("NFKC", s or "").lower()
    for dash in _DASHES:
        t = t.replace(dash, "-")
    return t


def _compact_symbol(s: str) -> str:
    """去掉空白、连字符、花括号、美元符与 ^，让 MHC I / MHC-I、T$^{14}$ / T14 等价。"""
    return re.sub(r"[\s\-{}\\^$]", "", _norm_symbol(s))


def _sensitive(tok: str) -> bool:
    lower = tok.lower()
    if lower in _GENERIC_ABBR:
        return False
    if sum(1 for c in tok if c.isalpha()) < 2:
        return False
    return (any(c.isupper() for c in tok) or any(c.isdigit() for c in tok)
            or any(c in tok for c in "-–—"))


def extract_sensitive_tokens(claim: str) -> list[str]:
    """抽取 claim 里需要回原文核对的生物医学标识与关键数值。"""
    text = unicodedata.normalize("NFKC", claim or "")
    found: list[str] = []
    for m in _TOKEN_RE.finditer(text):
        tok = m.group(0)
        if _sensitive(tok):
            found.append(tok)
    for pattern in _NUM_PATTERNS:
        for m in pattern.finditer(text):
            found.append(m.group(0))
    out: list[str] = []
    seen: set[str] = set()
    for tok in found:
        key = _compact_symbol(tok)
        if key and key not in seen:
            seen.add(key)
            out.append(tok)
    return out


def token_in_pool(token: str, pool_norm: str, pool_compact: str) -> bool:
    if _norm_symbol(token) in pool_norm:
        return True
    return _compact_symbol(token) in pool_compact


# ══════════════════════════ 校验 ══════════════════════════

def check_atom(atom: dict, cfg: dict, chunks: dict[str, dict],
               id_counter: Counter) -> list[dict]:
    F, C, L = cfg["fields"], cfg["checks"], cfg["limits"]
    issues: list[dict] = []

    atom_id = get_field(atom, "id", cfg) or "?"
    atom["_aid"] = atom_id
    id_counter[atom_id] += 1
    chunk_id = get_field(atom, "chunk_id", cfg)
    kind = get_field(atom, "kind", cfg)
    entity = get_field(atom, "entity", cfg)
    claim = get_field(atom, "claim", cfg)
    quote = get_field(atom, "quote", cfg)

    def add(level, code, field, msg, detail=""):
        issues.append({"level": level, "code": code, "field": field,
                       "msg": msg, "detail": detail, "chunk_id": chunk_id})

    # ---- 1. 必填 ----
    if C["required"]:
        for name in F.get("required", []):
            if not get_field(atom, name, cfg):
                add("ERROR", "E01 缺字段", name,
                    f"必填字段「{human_field(name, cfg)}」为空或缺失")

    # ---- 2. chunk 定位 ----
    chunk = chunks.get(chunk_id) if chunk_id else None
    if C["chunk_exists"] and chunk_id and chunks and chunk is None:
        add("ERROR", "E05 块不存在", "chunk_id",
            f"chunk_id「{chunk_id}」不在 chunks.jsonl 里，无法回查原文")

    # ---- 3. quote 必须有 ----
    if C["require_quote"] and not quote:
        add("ERROR", "E06 无证据短句", "quote",
            "缺 quote：原子无法回查原文，视为不可信")

    # ---- 4. quote 溯源（核心）----
    if quote and chunk:
        source_text = chunk.get("text", "") or ""
        prev_text = chunk.get("prev_context", "") or ""
        q_norm = norm(quote)
        s_norm = norm(source_text)
        too_short = len(q_norm) < int(L["min_quote_chars"])
        grounded = bool(q_norm) and q_norm in s_norm
        min_cov = float(L["min_coverage"])
        cov = 1.0 if grounded else coverage(quote, source_text)

        # 先判跨区误抽：quote 出自 prev_context，而不是本块正文
        leaked = False
        if C.get("overlap_leak") and not grounded and not too_short and prev_text:
            if q_norm and (q_norm in norm(prev_text) or coverage(quote, prev_text) >= min_cov):
                leaked = True
                add("ERROR", "E09 跨区误抽", "quote",
                    "quote 来自上一块的重叠上下文 prev_context，不在本块正文里")

        if C["quote_grounded"]:
            if too_short:
                add("WARN", "W07 证据片段过短", "quote",
                    f"证据片段太短（{len(q_norm)} 字），没有鉴别力", quote)
            elif grounded:
                pass
            elif leaked:
                pass                              # E09 已经报过，不重复报 E07
            elif cov >= min_cov:
                add("WARN", "W09 证据有改动", "quote",
                    f"不是原文连续片段，但覆盖率 {cov:.0%}，像是被轻微改写", quote)
            else:
                near = best_match(quote, source_text)
                detail = quote
                if near and cov >= 0.35:
                    detail += f"\n最接近的原文：{near}"
                add("ERROR", "E07 证据无出处", "quote",
                    f"原文中找不到（覆盖率 {cov:.0%}）→ 幻觉嫌疑", detail)

        if (C["quote_in_chunk"] and not too_short and not grounded
                and not leaked and cov < min_cov):
            for other_id, other in chunks.items():
                if other_id != chunk_id and q_norm in norm(other.get("text", "")):
                    add("ERROR", "E08 引错块", "chunk_id",
                        f"这段证据实际在第 {other_id} 块，不在 {chunk_id}")
                    break

    # ---- 5. 空壳 / 死词 ----
    if C.get("dead_atom"):
        e_norm, c_norm = norm(entity), norm(claim)
        if e_norm and c_norm and e_norm == c_norm:
            add("ERROR", "E10 空壳死词", "claim",
                "entity 与 claim 归一化后相同，属于没有信息量的空壳原子")
        elif kind != "compare" and c_norm and len(c_norm) < int(L["min_claim_chars"]):
            add("ERROR", "E10 空壳死词", "claim",
                f"claim 过短（{len(c_norm)} 字），缺少实质命题")
        elif kind != "compare" and e_norm and c_norm:
            rest = c_norm.replace(e_norm, "", 1)
            if len(rest) < int(L["min_claim_info_chars"]):
                add("ERROR", "E10 空壳死词", "claim",
                    f"claim 去掉 entity 后仅剩 {len(rest)} 字，疑似同义复读")

    # ---- 6. 关键实体与数值防幻觉 ----
    if C.get("entity_grounded") and claim and chunk is not None:
        pool = "\n".join([chunk.get("text", "") or "",
                          chunk.get("prev_context", "") or "",
                          chunk.get("section_path", "") or "",
                          chunk.get("doc", "") or ""])
        pool_norm, pool_compact = _norm_symbol(pool), _compact_symbol(pool)
        missing = [t for t in extract_sensitive_tokens(claim)
                   if not token_in_pool(t, pool_norm, pool_compact)]
        if missing:
            add("ERROR", "E11 实体或数值无出处", "claim",
                f"claim 含原文找不到的术语或数值：{'、'.join(missing[:8])}",
                "未命中：" + "、".join(missing))

    return issues


def run_checks(atoms: list[dict], cfg: dict, chunks: dict[str, dict],
               empty_reasons: dict[str, str] | None = None) -> tuple[list[dict], dict]:
    id_counter: Counter = Counter()
    all_issues: list[dict] = []
    for a in atoms:
        for iss in check_atom(a, cfg, chunks, id_counter):
            iss["atom"] = a["_aid"]
            iss["path"] = a.get("_path", "")
            iss["title"] = (get_field(a, "entity", cfg) or a["_aid"])[:40]
            all_issues.append(iss)

    if cfg["checks"]["id_unique"]:
        for atom_id, n in id_counter.items():
            if n > 1:
                all_issues.append({"level": "ERROR", "code": "E04 id 重复",
                                   "field": "id", "atom": atom_id, "title": atom_id,
                                   "msg": f"id「{atom_id}」出现 {n} 次", "detail": ""})

    # ---- 对比表碎裂：compare 块产出多条原子却没有 compare 原子 ----
    if cfg["checks"].get("table_shred_warn", True) and chunks:
        by_chunk: dict[str, list[dict]] = defaultdict(list)
        for a in atoms:
            by_chunk[get_field(a, "chunk_id", cfg)].append(a)
        for cid, ch in chunks.items():
            if ch.get("table_role") != "compare":
                continue
            group = by_chunk.get(cid) or []
            if len(group) >= 4 and not any(get_field(a, "kind", cfg) == "compare"
                                           for a in group):
                all_issues.append({
                    "level": "WARN", "code": "W10 对比表疑似碎裂", "field": "kind",
                    "atom": "—", "title": cid, "chunk_id": cid, "path": "",
                    "msg": f"块 {cid} 是对比表，产出 {len(group)} 条原子却没有 kind=compare",
                    "detail": "改为 1 条 compare 原子，claim 保留精简 Markdown 表格",
                })

    # ---- 块 → 原子反向覆盖：抓整块漏抽 ----
    if cfg["checks"].get("chunk_coverage", True) and chunks:
        per_chunk = Counter(get_field(a, "chunk_id", cfg) for a in atoms)
        thr = int(cfg["limits"].get("min_chars_warn", 120))
        for cid, ch in chunks.items():
            if per_chunk.get(cid):
                continue
            source_text = ch.get("text", "") or ""
            vis = int(ch.get("n_visible_chars") or len(norm(source_text)))
            if vis < thr:
                continue      # 纯图 / 少字块不报，避免噪音
            reason = (empty_reasons or {}).get(cid) or "账本未记录原因"
            all_issues.append({
                "level": "WARN", "code": "W08 块零产出", "field": "chunk_id",
                "atom": "—", "title": cid, "chunk_id": cid, "path": "",
                "msg": f"块 {cid}（{vis} 字）没有产出任何原子，可能整块漏抽",
                "detail": f"{source_text.strip()[:120]}\n零产出原因：{reason}",
            })

    stats = {
        "atoms": len(atoms),
        "chunks": len(chunks),
        "by_level": dict(Counter(i["level"] for i in all_issues)),
        "by_code": dict(Counter(i["code"] for i in all_issues)),
        "clean": sum(1 for a in atoms
                     if not any(i["atom"] == a["_aid"] and i["level"] == "ERROR"
                                for i in all_issues)),
    }
    return all_issues, stats


# ══════════════════════════ 读取 ══════════════════════════

def expand_compact(row: dict) -> list[dict]:
    """兼容旧的紧凑行 {"c": chunk_id, "a": [[term, text], ...]}。"""
    cid = str(row.get("c") or "")
    pairs = row.get("a")
    if not cid or not isinstance(pairs, list):
        return []
    out: list[dict] = []
    for i, pair in enumerate(pairs, 1):
        term = text = ""
        if isinstance(pair, (list, tuple)) and len(pair) >= 2:
            term, text = str(pair[0] or ""), str(pair[1] or "")
        out.append({"id": f"{cid}-a{i:02d}", "entity": term, "claim": text,
                    "quote": text, "chunk_id": cid})
    return out


def load_atoms(target: Path, cfg: dict) -> tuple[list[dict], dict[str, str]]:
    """读取原子：账本（最后一行生效）、完整原子 JSONL/目录、旧紧凑行。

    返回 (原子列表, 账本里的零产出原因)。
    """
    enc = cfg["input"]["encoding"]
    atoms: list[dict] = []
    empty_reasons: dict[str, str] = {}
    if target.is_file():
        files = [target]
    elif target.is_dir():
        files = []
        for g in cfg["input"]["glob"]:
            files.extend(sorted(target.rglob(g)))
    else:
        sys.exit(f"原子路径不存在：{target}")

    for f in files:
        rows: list[dict] = []
        if f.suffix.lower() == ".jsonl":
            for line in f.read_text(encoding=enc, errors="replace").splitlines():
                line = line.strip()
                if not line:
                    continue
                try:
                    d = json.loads(line)
                except json.JSONDecodeError as e:
                    sys.exit(f"{f.name} 有非法 JSON 行：{e}")
                if isinstance(d, dict):
                    rows.append(d)
        elif f.suffix.lower() == ".json":
            data = json.loads(f.read_text(encoding=enc, errors="replace"))
            rows = data if isinstance(data, list) else data.get("atoms", [])
        else:
            continue

        ledger: dict[str, dict] = {}
        for d in rows:
            if not isinstance(d, dict):
                continue
            if ("status" in d and isinstance(d.get("atoms"), list)
                    and d.get("chunk_id")):
                ledger[str(d["chunk_id"])] = d      # 账本行：同一个 chunk 取最后一行
                continue
            expanded = expand_compact(d) if ("c" in d and "a" in d) else [d]
            for atom in expanded:
                atom.setdefault("_path", str(f))
                atoms.append(atom)

        for cid, row in ledger.items():
            status = str(row.get("status") or "")
            if status == "ok":
                for i, atom in enumerate(row.get("atoms") or [], 1):
                    if not isinstance(atom, dict):
                        continue
                    item = dict(atom)
                    item.setdefault("id", f"{cid}-a{i:02d}")
                    item.setdefault("chunk_id", cid)
                    item["_path"] = str(f)
                    atoms.append(item)
            elif status == "empty":
                empty_reasons[cid] = str(row.get("no_atom_reason") or "").strip()
    return atoms, empty_reasons


def load_chunks(path: Path | None) -> dict[str, dict]:
    if not path or not path.exists():
        return {}
    out: dict[str, dict] = {}
    text = path.read_text(encoding="utf-8", errors="replace")
    rows = []
    if path.suffix.lower() == ".jsonl":
        rows = [json.loads(line) for line in text.splitlines() if line.strip()]
    else:
        data = json.loads(text)
        rows = data if isinstance(data, list) else data.get("chunks", [])
    for d in rows:
        if isinstance(d, dict) and d.get("chunk_id"):
            out[str(d["chunk_id"])] = d
    return out


def load_empty_reasons(path: Path | None) -> dict[str, str]:
    """从 atomize 账本读取零产出原因；同一个 chunk 取最后一行。"""
    if not path or not path.exists():
        return {}
    cache: dict[str, dict] = {}
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            row = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(row, dict) and row.get("chunk_id"):
            cache[str(row["chunk_id"])] = row
    return {cid: str(row.get("no_atom_reason") or "").strip()
            for cid, row in cache.items() if row.get("status") == "empty"}


# ══════════════════════════ 取值 ══════════════════════════

def human_field(name: str, cfg: dict) -> str:
    aliases = cfg["fields"].get(name, [name])
    return aliases[0] if aliases else name


def get_field(atom: dict, name: str, cfg: dict) -> str:
    for a in cfg["fields"].get(name, [name]):
        if a in atom:
            v = atom[a]
            if isinstance(v, list):
                v = "\n".join(str(x) for x in v)
            if str(v).strip():
                return str(v).strip()
    return ""


# ══════════════════════════ 输出 ══════════════════════════

def render_report(stats: dict, issues: list[dict], cfg: dict) -> str:
    L = ["═" * 74, "validate_cards —— 原子校验报告", "═" * 74,
         f"原子 {stats['atoms']} 条　块索引 {stats['chunks']} 个　"
         f"干净 {stats['clean']}/{stats['atoms']} 条", ""]
    lv = stats["by_level"]
    L.append(f"ERROR {lv.get('ERROR', 0)}　WARN {lv.get('WARN', 0)}　INFO {lv.get('INFO', 0)}")
    if not stats["chunks"]:
        L += ["",
              "⚠ 没有块索引：只做了形状检查，quote 没有回查原文。",
              "   这种情况下「干净」不代表可信——先跑 chunk_notes.py 拿到 chunks.jsonl。"]
    if stats["by_code"]:
        L.append("")
        L.append("【问题分布】")
        for code, n in sorted(stats["by_code"].items(), key=lambda x: -x[1]):
            L.append(f"  {code:<18} {n:>4}")
    err = [i for i in issues if i["level"] == "ERROR"]
    if err:
        L += ["", "【必须修的问题】"]
        for i in err[:40]:
            L.append(f"  ✗ [{i['atom']}] {i['code']}：{i['msg']}")
            for line in (i.get("detail") or "").splitlines():
                L.append(f"      {line[:180]}")
        if len(err) > 40:
            L.append(f"  … 另 {len(err) - 40} 条，见 review.md")
    zero = [i for i in issues if i["level"] == "WARN" and i["code"].startswith("W08")]
    if zero:
        L += ["", f"【零产出块 {len(zero)} 个（可能整块漏抽）】"]
        for i in zero[:20]:
            L.append(f"  ! {i['chunk_id']}：{i['msg']}")
    warn = [i for i in issues if i["level"] == "WARN"]
    if warn:
        L += ["", "【值得看一眼】"]
        for i in warn[:25]:
            L.append(f"  ! [{i['atom']}] {i['code']}：{i['msg']}")
    L += ["", "下一步：",
          f"  1. 看 {cfg['output']['review']}（含原文对照，逐条裁）",
          f"  2. 只重跑 {cfg['output']['retry']} 里列出的块",
          "  3. 修完再跑一次，直到 ERROR=0"]
    return "\n".join(L)


def render_review(issues: list[dict], cfg: dict) -> str:
    err = [i for i in issues if i["level"] == "ERROR"]
    warn = [i for i in issues if i["level"] == "WARN"]
    L = ["# 送审清单", "",
         f"ERROR {len(err)} 条 · WARN {len(warn)} 条。", "",
         "> 用法：把「证据无出处」这几条连同原文一起发给模型，让它重抽该块；",
         "> 其余 WARN 自己扫一眼即可。", ""]

    if err:
        L += ["## ERROR（不进下游，先修）", ""]
        for i in err:
            L.append(f"### `{i['atom']}` — {i['code']}")
            L.append("")
            L.append(f"- 字段：`{i['field']}`")
            L.append(f"- 问题：{i['msg']}")
            hint = fix_hint(i["code"])
            if hint:
                L.append(f"- 建议：{hint}")
            if i["code"].startswith("E07"):
                L.append(f"- 证据片段：`{i.get('detail', '').splitlines()[0][:200]}`")
                extra = [ln for ln in i.get("detail", "").splitlines() if ln.startswith("最接近")]
                if extra:
                    L.append(f"- {extra[0]}")
            elif i.get("detail"):
                L.append(f"- 详情：{i['detail'][:200]}")
            L.append("")

    if warn:
        zero = [i for i in warn if i["code"].startswith("W08")]
        if zero:
            L += ["## 零产出块（整块可能漏抽）", ""]
            for i in zero:
                L.append(f"- `{i.get('chunk_id') or '—'}`：{i['msg']}")
                reason = [ln for ln in (i.get("detail") or "").splitlines()
                          if ln.startswith("零产出原因")]
                if reason:
                    L.append(f"  - {reason[0]}")
            L.append("")
        L += ["## WARN（扫一眼）", "", "| 原子 | 问题 | 说明 |", "|---|---|---|"]
        for i in warn:
            if i["code"].startswith("W08"):
                continue
            L.append(f"| `{i['atom']}` | {i['code']} | {i['msg'][:90]} |")
        L.append("")
    return "\n".join(L)


def render_retry(issues: list[dict], chunks: dict[str, dict]) -> list[dict]:
    """按 chunk 聚合，只重跑有问题的块。"""
    by_chunk: dict[str, list[dict]] = defaultdict(list)
    for i in issues:
        if i["level"] != "ERROR":
            continue
        by_chunk[i.get("chunk_id") or "UNKNOWN"].append(
            {"atom": i["atom"], "code": i["code"], "msg": i["msg"]})
    out = []
    for k, v in by_chunk.items():
        exists = k in chunks
        out.append({
            "chunk_id": k,
            "atoms": v,
            "reasons": sorted({x["code"] for x in v}),
            "action": ("重跑该块的原子化提示词；只补失败字段，别整块重写" if exists
                       else "该块不存在：先核对 chunk_id 是否写错，重跑没有意义"),
        })
    return out


def main() -> int:
    ap = argparse.ArgumentParser(
        description="原子校验：kind / entity / claim / quote / chunk 溯源，分流成 送审 + 重跑",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="例：python validate_cards.py atomize/atomize_cache.jsonl "
               "--chunks chunks/chunks.jsonl")
    ap.add_argument("atoms", nargs="?", help="账本、完整原子目录或 .jsonl")
    ap.add_argument("--config", help="TOML/JSON 配置")
    ap.add_argument("--init-config", metavar="PATH", help="生成配置模板后退出")
    ap.add_argument("--chunks", help="chunks.jsonl 路径（回查原文用）")
    ap.add_argument("--cache", help="另一份 atomize_cache.jsonl（读取零产出原因）")
    ap.add_argument("--out-dir", default="ai/machina/validation",
                    help="产出目录（默认 ai/machina/validation，不存在会自动新建）")
    ap.add_argument("--strict", action="store_true", help="有 WARN 也返回非零（更严）")
    ap.add_argument("--no-files", action="store_true", help="只打印，不写文件")
    args = ap.parse_args()

    if args.init_config:
        Path(args.init_config).write_text(CONFIG_TEMPLATE, encoding="utf-8")
        print(f"已生成配置模板：{args.init_config}")
        return 0

    cfg = load_config(args.config)
    atoms_path = Path(args.atoms or cfg["input"]["atoms"])
    if not atoms_path.exists():
        sys.exit(f"原子路径不存在：{atoms_path}")
    chunks_path = Path(args.chunks or cfg["input"]["chunks"])
    if not chunks_path.exists():
        print(f"⚠ 找不到块索引 {chunks_path}：溯源校验将被跳过（强烈建议先跑 chunk_notes.py）",
              file=sys.stderr)
    cache_arg = args.cache or cfg["input"].get("cache") or ""
    cache_path = Path(cache_arg) if cache_arg else None

    atoms, ledger_reasons = load_atoms(atoms_path, cfg)
    chunks = load_chunks(chunks_path)
    empty_reasons = {**ledger_reasons, **load_empty_reasons(cache_path)}

    issues, stats = run_checks(atoms, cfg, chunks, empty_reasons)

    report = render_report(stats, issues, cfg)
    review = render_review(issues, cfg)
    retry = render_retry(issues, chunks)

    print(report)

    if not args.no_files:
        out = Path(args.out_dir)
        out.mkdir(parents=True, exist_ok=True)
        (out / cfg["output"]["report"]).write_text(report + "\n", encoding="utf-8")
        (out / cfg["output"]["review"]).write_text(review + "\n", encoding="utf-8")
        with (out / cfg["output"]["retry"]).open("w", encoding="utf-8") as fh:
            for r in retry:
                fh.write(json.dumps(r, ensure_ascii=False) + "\n")
        (out / cfg["output"]["result"]).write_text(json.dumps({
            "stats": stats,
            "issues": issues,
            "retry": retry,
            "config": {"atoms": str(atoms_path), "chunks": str(chunks_path)},
        }, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"\n产出：{out / cfg['output']['report']}")
        print(f"      {out / cfg['output']['review']}")
        print(f"      {out / cfg['output']['retry']}")

    n_err = stats["by_level"].get("ERROR", 0)
    n_warn = stats["by_level"].get("WARN", 0)
    if n_err:
        return 1
    if args.strict and n_warn:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
