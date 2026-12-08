#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
validate_cards.py —— 原子化产物校验：atoms/<序号>.jsonl → 报告 / 送审 / 重抽清单

为什么这一层必须有，而且必须是脚本
----------------------------------
模型自检等于没检。原子化阶段最常见的隐性 bug 是：它把关键词和短句写得很像原文，
实际改了字、换了词，或者根本不是这一块里的句子。唯一可靠的防线是【把短句拉回原文比对】。

本脚本只做四件事
----------------
1. 形状校验：id、term、text、chunk_id 齐不齐，id 重不重（紧凑行会自动展开成原子）。
2. 溯源校验：chunk_id 存在吗？text 真是本块原文的连续片段吗？（防幻觉的核心）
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
        "atoms": "ai/machina/atoms",
        "chunks": "ai/machina/chunks/chunks.jsonl",
        "cache": "",
        "glob": ["*.jsonl", "*.json"],
        "encoding": "utf-8",
    },
    "fields": {
        "id": ["id"],
        "term": ["term"],
        "text": ["text"],
        "chunk_id": ["chunk_id"],
        "required": ["id", "term", "text", "chunk_id"],
    },
    "checks": {
        "required": True,
        "id_unique": True,
        "chunk_exists": True,
        "require_text": True,
        "text_grounded": True,
        "text_in_chunk": True,
        "chunk_coverage": True,
    },
    "limits": {
        "min_text_chars": 8,
        "min_coverage": 0.88,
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
# 校验按讲义序号分组的原子 JSONL。通常只需要改 [input] 的路径。

# ───────────── 输入 ─────────────
[input]
atoms  = "ai/machina/atoms"                  # 原子目录，或单个 .jsonl
chunks = "ai/machina/chunks/chunks.jsonl"     # chunk_notes.py 的产出，用来回查原文
cache  = ""                       # 可选：atomize_cache.jsonl，用来读取零产出原因
glob   = ["*.jsonl", "*.json"]
encoding = "utf-8"

# ───────────── 字段映射 ─────────────
# 左边是【规范名】（脚本内部用），右边是原子行里实际写的名字（可写多个别名）
[fields]
id       = ["id"]
term     = ["term"]
text     = ["text"]               # 防幻觉的核心字段：必须是原文连续片段
chunk_id = ["chunk_id"]

# 必填项（规范名）
required = ["id", "term", "text", "chunk_id"]

# ───────────── 检查开关 ─────────────
[checks]
required        = true   # 缺必填字段
id_unique       = true   # id 重复
chunk_exists    = true   # chunk_id 能在 chunks.jsonl 里找到
require_text    = true   # 必须有 text
text_grounded   = true   # text 必须是原文连续片段 ← 最重要的一条
text_in_chunk   = true   # text 必须落在它声明的那个 chunk 里
chunk_coverage  = true   # 块零产出检测（抓整块漏抽）

# ───────────── 阈值 ─────────────
[limits]
min_text_chars = 8     # 太短的短句没有鉴别力
min_coverage   = 0.88  # 子串匹配失败时，接近度高于此值只记 WARN（改写），低于则 ERROR（幻觉）
min_chars_warn = 120   # 块可见字数达到此值却零产出 → W08，防止整块漏抽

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
    "E06": "补 text：从本块原文原样复制一句，不能概括",
    "E07": "把该块原文发给模型，要求它只输出原文真实存在的句子；编的就删",
    "E08": "chunk_id 写错了，改成引用实际所在的那一块",
    "W07": "短句太短没有鉴别力：换一句更完整的原文",
    "W08": "这一块没抽到原子：确认原文确实无内容，或只有图片/流程提示词",
    "W09": "短句被改写过：让模型只复制原文，不要润色",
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


# ══════════════════════════ 读取 ══════════════════════════

def expand_compact(row: dict) -> list[dict]:
    """把 {"c": chunk_id, "a": [[term, text], ...]} 展开成逐条原子。

    id 按顺序重建为 <chunk_id>-aNN，与完整版一致；坏二元组留空交给 E06 报出来。
    """
    cid = str(row.get("c") or "")
    pairs = row.get("a")
    if not cid or not isinstance(pairs, list):
        return []
    out: list[dict] = []
    for i, pair in enumerate(pairs, 1):
        term = text = ""
        if isinstance(pair, (list, tuple)) and len(pair) >= 2:
            term, text = str(pair[0] or ""), str(pair[1] or "")
        out.append({"id": f"{cid}-a{i:02d}", "term": term, "text": text, "chunk_id": cid})
    return out


def load_atoms(target: Path, cfg: dict) -> list[dict]:
    enc = cfg["input"]["encoding"]
    atoms: list[dict] = []
    if target.is_file():
        files = [target]
    elif target.is_dir():
        files = []
        for g in cfg["input"]["glob"]:
            files.extend(sorted(target.rglob(g)))
    else:
        sys.exit(f"原子路径不存在：{target}")

    for f in files:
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
                    expanded = expand_compact(d) if ("c" in d and "a" in d) else [d]
                    for atom in expanded:
                        atom.setdefault("_path", str(f))
                        atoms.append(atom)
        elif f.suffix.lower() == ".json":
            data = json.loads(f.read_text(encoding=enc, errors="replace"))
            rows = data if isinstance(data, list) else data.get("atoms", [])
            for d in rows:
                if isinstance(d, dict):
                    expanded = expand_compact(d) if ("c" in d and "a" in d) else [d]
                    for atom in expanded:
                        atom.setdefault("_path", str(f))
                        atoms.append(atom)
    return atoms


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


# ══════════════════════════ 校验 ══════════════════════════

def check_atom(atom: dict, cfg: dict, chunks: dict[str, dict],
               id_counter: Counter) -> list[dict]:
    F, C, L = cfg["fields"], cfg["checks"], cfg["limits"]
    issues: list[dict] = []

    atom_id = get_field(atom, "id", cfg) or "?"
    atom["_aid"] = atom_id
    id_counter[atom_id] += 1
    chunk_id = get_field(atom, "chunk_id", cfg)
    term = get_field(atom, "term", cfg)
    text = get_field(atom, "text", cfg)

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

    # ---- 3. text 溯源（核心）----
    if C["require_text"] and not text:
        add("ERROR", "E06 无短句", "text",
            "缺 text：原子无法回查原文，视为不可信")
    if text and chunk:
        source_text = chunk.get("text", "") or ""
        text_n = norm(text)
        source_n = norm(source_text)
        too_short = len(text_n) < int(L["min_text_chars"])

        if C["text_grounded"]:
            if too_short:
                add("WARN", "W07 短句过短", "text",
                    f"短句太短（{len(text_n)} 字），没有鉴别力", text)
            elif text_n and text_n in source_n:
                pass
            else:
                cov = coverage(text, source_text)
                near = best_match(text, source_text)
                if cov >= float(L["min_coverage"]):
                    add("WARN", "W09 短句有改动", "text",
                        f"不是原文连续片段，但覆盖率 {cov:.0%}，像是被轻微改写", text)
                else:
                    add("ERROR", "E07 短句无出处", "text",
                        f"原文中找不到（覆盖率 {cov:.0%}）→ 幻觉嫌疑", text)
                    if near and cov >= 0.35:
                        issues[-1]["detail"] += f"\n最接近的原文：{near}"

        if C["text_in_chunk"] and not too_short:
            if not (text_n and text_n in source_n) \
                    and coverage(text, source_text) < float(L["min_coverage"]):
                for other_id, other in chunks.items():
                    if other_id != chunk_id and text_n in norm(other.get("text", "")):
                        add("ERROR", "E08 引错块", "chunk_id",
                            f"这段短句实际在第 {other_id} 块，不在 {chunk_id}")
                        break

    return issues


def run_checks(atoms: list[dict], cfg: dict, chunks: dict[str, dict],
               empty_reasons: dict[str, str] | None = None) -> tuple[list[dict], dict]:
    id_counter: Counter = Counter()
    all_issues: list[dict] = []
    for a in atoms:
        for iss in check_atom(a, cfg, chunks, id_counter):
            iss["atom"] = a["_aid"]
            iss["path"] = a.get("_path", "")
            iss["title"] = (get_field(a, "term", cfg) or a["_aid"])[:40]
            all_issues.append(iss)

    if cfg["checks"]["id_unique"]:
        for atom_id, n in id_counter.items():
            if n > 1:
                all_issues.append({"level": "ERROR", "code": "E04 id 重复",
                                   "field": "id", "atom": atom_id, "title": atom_id,
                                   "msg": f"id「{atom_id}」出现 {n} 次", "detail": ""})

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


# ══════════════════════════ 输出 ══════════════════════════

def render_report(stats: dict, issues: list[dict], cfg: dict) -> str:
    L = ["═" * 74, "validate_cards —— 原子校验报告", "═" * 74,
         f"原子 {stats['atoms']} 条　块索引 {stats['chunks']} 个　"
         f"干净 {stats['clean']}/{stats['atoms']} 条", ""]
    lv = stats["by_level"]
    L.append(f"ERROR {lv.get('ERROR', 0)}　WARN {lv.get('WARN', 0)}　INFO {lv.get('INFO', 0)}")
    if not stats["chunks"]:
        L += ["",
              "⚠ 没有块索引：只做了形状检查，text 没有回查原文。",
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
         "> 用法：把「短句无出处」这几条连同原文一起发给模型，让它重抽该块；",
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
                L.append(f"- 原子短句：`{i.get('detail', '').splitlines()[0][:200]}`")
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
        description="原子校验：id / term / text / chunk 溯源，分流成 送审 + 重跑",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="例：python validate_cards.py atoms/ --chunks chunks/chunks.jsonl")
    ap.add_argument("atoms", nargs="?", help="原子目录或 .jsonl")
    ap.add_argument("--config", help="TOML/JSON 配置")
    ap.add_argument("--init-config", metavar="PATH", help="生成配置模板后退出")
    ap.add_argument("--chunks", help="chunks.jsonl 路径（回查原文用）")
    ap.add_argument("--cache", help="atomize_cache.jsonl 路径（读取零产出原因）")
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

    atoms = load_atoms(atoms_path, cfg)
    chunks = load_chunks(chunks_path)
    empty_reasons = load_empty_reasons(cache_path)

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
