#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
chunk_notes.py —— 长笔记 → 抽取用文本块（结构感知切分）

为什么不能按字数硬切
--------------------
硬切会把表格切两半、把「A 属于 B，B 又包含 C」这种跨句关系切断，
抽出来的全是断头路。所以按【结构边界】切：标题 → 段落 → 句子，只在这三层里选刀口。

为什么要有重叠
--------------
边界是信息死掉的地方。相邻块留 10~15% 重叠，让跨块的句子在至少一块里是完整的。
重叠句只存进下一块的 prev_context，用于补全指代，不并入净正文，避免相邻块重复抽取。
重复好过缺失：跨块重复交给下游聚类统一处理，缺失没救。

三件本脚本不做的事（别在这里做）
--------------------------------
1. 不抽原子 —— 那是 atomize.py 的活。
2. 不去重 —— 去重已并入下游聚类阶段，不在这里做。
3. 不判断知识点边界 —— 脚本只按排版切，一个知识点的完整性靠重叠兜底。

快速开始
--------
    python chunk_notes.py --init-config chunk.toml        # 生成配置模板
    python chunk_notes.py --config chunk.toml notes/      # 切整个目录
    python chunk_notes.py notes/lecture-03.md --dry-run   # 只看统计不写文件

产出
----
    ai/machina/chunks/*.md        每块一个文件（带 front matter，可直接喂给抽取提示词）
    ai/machina/chunks/chunks.jsonl 同内容机器可读版，校验脚本用它回查原文
    ai/machina/chunks/chunk-report.txt   统计与警告
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

try:
    import tomllib
except ModuleNotFoundError:  # Python < 3.11
    tomllib = None

EPS = 1e-9

# 「日期：`2026年10月19日`」「整理日期：2026-10-19」「Date: 2026/10/19」都算日期行
DATE_LINE_RE = re.compile(
    r"^\s*(?:整理|更新|修改|创建|生成|编写|最后修改|last\s+updated|updated)?\s*"
    r"(?:日期|date)\s*[:：]", re.I)

# 丢弃原因 → 报告里的可读标签
DROP_LABELS = {
    "oversized_table": "丢弃超长表格",
    "title_date": "丢弃标题+日期块",
    "rule": "丢弃分隔线",
    "empty": "丢弃无正文块",
}

DEFAULT_CONFIG = {
    "input": {
        "glob": ["*.md", "*.txt"],
        "encoding": "utf-8",
        "recursive": True,
    },
    "split": {
        "target_chars": 600,      # 目标块大小（字符）。中文 600 字 ≈ 400~600 token
        "max_chars": 1200,        # 硬上限，段落超长时按句子切
        "overlap_ratio": 0.12,    # 重叠比例
        "overlap_max_chars": 200,
        "min_chars_warn": 120,    # 小于此值在报告里警告
        "min_merge_chars": 240,   # 同一节内的碎块：小于此值并进上一块
        "sibling_merge_max_chars": 360,  # 同级兄弟节：后一块小于此值才允许打包（0 = 禁止）
        "merge_target_ratio": 1.15,      # 合并后总长 ≤ target × 此值
        "empty_min_chars": 20,    # 去掉标题/图片后正文少于此值 → 视为「无正文块」
    },
    "structure": {
        "heading_levels": 6,      # 识别 # ~ ###### 几级标题
        "keep_heading_level": 1,  # 块内保留从几级标题开始的行（1 = 全保留）
        "keep_together": ["table", "code", "list"],  # 这些块不拆
        "drop_front_matter": True,
        "split_sections": True,   # 跨标题不合并（section_path 变化即封块）
        "merge_short_sections": True,  # 碎块合并，避免「一句话一块」
        "merge_scope": "parent",  # exact = 只合同一节；parent = 同父的同级小节也打包
        "drop_empty_chunks": True,     # 无正文块（纯标题/纯图）并入下一块，无合适去处则丢
        "oversized_table_mode": "split",  # split 带表头切片 / drop 整块丢 / keep 原样留
        "catalog_table_max_chars": 3600,  # 清单型长表（试验注册表等）放宽到该阈值才切片
        "drop_oversized_table": True,  # 旧配置：未写 oversized_table_mode 时按它映射 drop/keep
        "drop_title_date": True,       # 只有「一级标题 + 日期」的块（课程元信息）直接丢弃
    },
    "output": {
        "dir": "ai/machina/chunks",
        "jsonl": "chunks.jsonl",
        "write_md": True,
    },
}

CONFIG_TEMPLATE = """# chunk_notes 配置模板
# 常规只动 [split] 的 target_chars / overlap_ratio。
# 块被切得太碎（多数块远小于 target）时，才动 merge_scope 与 sibling_merge_max_chars。

# ───────────── 输入 ─────────────
[input]
glob = ["*.md", "*.txt"]      # 匹配哪些文件
encoding = "utf-8"
recursive = true              # 目录是否递归

# ───────────── 切分 ─────────────
[split]
target_chars = 600      # 目标块大小（字符）。中文 600 字 ≈ 400~600 token
max_chars = 1200        # 硬上限：单段超过它就按句子切（含表格的块不受此限制）
overlap_ratio = 0.12    # 重叠比例（推荐 0.10~0.15）
overlap_max_chars = 200 # 重叠绝对上限，防止大块把重叠撑爆
min_chars_warn = 120    # 小于这个值的块在报告里警告
min_merge_chars = 240   # 同一节内的碎块：小于此值并回上一块
sibling_merge_max_chars = 360  # 同级兄弟节：后一块小于此值才打包（0 = 禁止）
merge_target_ratio = 1.15      # 合并后总长 ≤ target × 此值
empty_min_chars = 20    # 去掉标题/图片后正文少于此值 → 视为「无正文块」

# ───────────── 结构 ─────────────
[structure]
heading_levels = 6      # 识别 # ~ ###### 几级标题（笔记用 ## 就够）
keep_heading_level = 1  # 块内保留从几级标题开始的行（1 = 全保留，块能独立读懂）
keep_together = ["table", "code", "list"]  # 这三类块整块保留，不切开；表格还会与同节的引导句、解释段同块
drop_front_matter = true   # 输入若带 --- front matter，先剥掉
split_sections = true      # 跨标题不合并：section_path 变化即封块
merge_short_sections = true  # 碎块合并，避免「一句话一块」
merge_scope = "parent"     # exact = 只合并同一节；parent = 同父的同级小节也打包
drop_empty_chunks = true   # 无正文块（纯标题 / 纯图）并入下一块，无合适去处则丢弃
drop_oversized_table = true  # 旧配置，保留兼容；未写 oversized_table_mode 时按它映射 drop/keep
oversized_table_mode = "split"  # split = 带表头按行切片，drop = 整块丢弃，keep = 原样保留
catalog_table_max_chars = 3600  # 清单型长表（临床试验注册表等）在阈值内整块保留，超出才带表头切片
drop_title_date = true     # 只有「一级标题 + 日期」的块直接丢弃（那是课程元信息，不是知识）

# ───────────── 输出 ─────────────
[output]
dir = "ai/machina/chunks"  # 块文件目录，相对当前工作目录（一般即项目根），不存在会自动新建
jsonl = "chunks.jsonl"  # 机器可读索引（校验脚本靠它回查原文）
write_md = true         # 是否同时写每块一个 .md
"""


# ══════════════════════════ 配置 ══════════════════════════

def _deep_update(base: dict, extra: dict) -> dict:
    for k, v in extra.items():
        if isinstance(v, dict) and isinstance(base.get(k), dict):
            _deep_update(base[k], v)
        else:
            base[k] = v
    return base


def load_config(path: str | None) -> dict:
    cfg = json.loads(json.dumps(DEFAULT_CONFIG))  # deep copy
    if not path:
        return cfg
    p = Path(path)
    if not p.exists():
        sys.exit(f"配置文件不存在：{path}（先用 --init-config 生成）")
    raw = p.read_text(encoding="utf-8")
    if p.suffix.lower() == ".json":
        extra = json.loads(raw)
    else:
        if tomllib is None:
            sys.exit("当前 Python < 3.11 不支持 TOML 读取，请用 --config x.json 或升级 Python")
        extra = tomllib.loads(raw)

    explicit: set[str] = set()

    def walk(prefix: str, d: dict):
        for k, v in d.items():
            key = f"{prefix}.{k}" if prefix else k
            explicit.add(key)
            if isinstance(v, dict):
                walk(key, v)

    walk("", extra)
    cfg = _deep_update(cfg, extra)
    cfg["_explicit"] = explicit      # 记录哪些键由配置文件显式给出，供旧配置兼容判断
    return cfg


# ══════════════════════════ Markdown 结构解析 ══════════════════════════

HEADING_RE = re.compile(r"^(#{1,6})\s+(.+?)\s*#*\s*$")
FENCE_RE = re.compile(r"^\s*(```|~~~)")
TABLE_RE = re.compile(r"^\s*\|")
LIST_RE = re.compile(r"^\s*(?:[-*+]|\d+[.)])\s+")

SENT_END = "。！？!?…"
SENT_TRAIL = "”’」』）)】]\"'"

# ── HTML 标签透明化：存储原样保留，计算只看可见文字 ──
# 白名单严格限定标签名，绝不用 <[^>]+>，否则 a < b 且 c > d 会被误吞。
HTML_CONTAINER_RE = re.compile(r"<(svg|style|script)\b[^>]*>.*?</\1\s*>", re.I | re.S)
HTML_COMMENT_RE = re.compile(r"<!--.*?-->", re.S)
MD_IMAGE_RE = re.compile(r"!\[[^\]]*\]\([^)]+\)")
_TAG_NAMES = (
    "img|mark|b|i|u|s|em|strong|sub|sup|span|a|font|center|kbd|small|del|ins|"
    "figure|figcaption|details|summary|table|thead|tbody|tfoot|tr|td|th|p|div|"
    "video|audio|source|br|hr|li|ul|ol|dl|dt|dd|blockquote|pre|code|h[1-6]"
)
HTML_TAG_RE = re.compile(rf"</?(?:{_TAG_NAMES})\b[^>]*>", re.I)
# 块级/换行标签换成空格，防止 word1<br>word2 在特征里粘成 word1word2
HTML_BREAK_RE = re.compile(
    r"<br\s*/?>|<hr\s*/?>|</(?:p|div|td|th|li|tr|h[1-6])\s*>", re.I)


def strip_html_visible(text: str) -> str:
    """按三类分级脱壳，只返回可计算文本；原文一个字都不改。"""
    t = HTML_COMMENT_RE.sub("", text)
    t = HTML_CONTAINER_RE.sub("", t)      # svg/style/script 连内容一起丢
    t = MD_IMAGE_RE.sub("", t)
    t = HTML_BREAK_RE.sub(" ", t)
    t = HTML_TAG_RE.sub("", t)            # 行内标签只脱壳，保留内部文字
    return t


def visible_len(text: str, kind: str = "paragraph") -> int:
    """可见字数。代码块按原文算，其余按脱壳后的文字算。"""
    if kind == "code":
        return len(text.strip())
    return len(strip_html_visible(text).strip())


def _has_media(text: str) -> bool:
    return bool(re.search(r"<img\b|<svg\b|!\[", text, re.I))


def _atomic_ranges(text: str) -> list[tuple[int, int]]:
    """不可切分的区间：HTML 标签、容器、注释、Markdown 图片。"""
    spans = [m.span() for m in HTML_CONTAINER_RE.finditer(text)]
    spans += [m.span() for m in HTML_COMMENT_RE.finditer(text)]
    spans += [m.span() for m in MD_IMAGE_RE.finditer(text)]
    spans += [m.span() for m in HTML_TAG_RE.finditer(text)]
    spans.sort()
    merged: list[tuple[int, int]] = []
    for s, e in spans:
        if merged and s <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], e))
        else:
            merged.append((s, e))
    return merged


def strip_front_matter(text: str) -> tuple[str, int]:
    """剥掉开头的 --- ... --- ，返回 (正文, 被剥掉的字符数)"""
    m = re.match(r"^---[ \t]*\r?\n.*?\r?\n---[ \t]*\r?\n", text, re.S)
    if not m:
        return text, 0
    return text[m.end():], m.end()


def split_sentences(text: str) -> list[str]:
    """按句切，保留分隔符。标签与容器是原子区间，绝不在其中切句。"""
    out, buf = [], ""
    i, n = 0, len(text)
    ranges = _atomic_ranges(text)
    ri = 0
    while i < n:
        while ri < len(ranges) and ranges[ri][1] <= i:
            ri += 1
        if ri < len(ranges) and ranges[ri][0] <= i < ranges[ri][1]:
            end = ranges[ri][1]
            buf += text[i:end]
            i = end
            continue
        ch = text[i]
        buf += ch
        if ch in SENT_END:
            while i + 1 < n and text[i + 1] in SENT_TRAIL:
                i += 1
                buf += text[i]
            out.append(buf)
            buf = ""
        elif ch == "." and (i + 1 == n or text[i + 1] in " \n\t"):
            out.append(buf)
            buf = ""
        elif ch == "\n":
            out.append(buf)
            buf = ""
        i += 1
    if buf.strip():
        out.append(buf)
    return [s for s in out if s.strip()]


def parse_blocks(text: str, cfg: dict, offset: int = 0) -> list[dict]:
    """
    把文本切成结构块。每块：{kind, text, start, end, path, heading}
    kind ∈ heading / paragraph / list / table / code
    offset 是正文在原始文件里的起点（剥掉 front matter 的字符数），保证坐标逐字对齐。
    """
    max_level = int(cfg["structure"]["heading_levels"])
    lines = text.splitlines(keepends=True)

    # 行 → 绝对偏移
    offsets, acc = [], offset
    for ln in lines:
        offsets.append(acc)
        acc += len(ln)
    total = acc

    blocks: list[dict] = []
    stack: list[tuple[int, str]] = []   # (level, title)
    in_fence = False
    fence_buf, fence_start = [], 0

    def cur_path() -> str:
        return " / ".join(t for _, t in stack)

    def cur_heading() -> str:
        return stack[-1][1] if stack else ""

    i = 0
    while i < len(lines):
        line = lines[i]
        line_start = offsets[i]
        stripped = line.strip()

        # ---- 代码围栏：整块保留 ----
        if FENCE_RE.match(line):
            if not in_fence:
                in_fence, fence_buf, fence_start = True, [line], line_start
            else:
                fence_buf.append(line)
                blocks.append({"kind": "code", "text": "".join(fence_buf),
                               "start": fence_start, "end": line_start + len(line),
                               "path": cur_path(), "heading": cur_heading()})
                in_fence, fence_buf = False, []
            i += 1
            continue
        if in_fence:
            fence_buf.append(line)
            i += 1
            continue
        # 围栏没闭合：兜底成块
        if fence_buf:
            blocks.append({"kind": "code", "text": "".join(fence_buf),
                           "start": fence_start, "end": total,
                           "path": cur_path(), "heading": cur_heading()})
            fence_buf = []

        # ---- 空行 ----
        if not stripped:
            i += 1
            continue

        # ---- 标题 ----
        hm = HEADING_RE.match(line)
        if hm:
            level = len(hm.group(1))
            title = hm.group(2).strip()
            if level <= max_level:
                while stack and stack[-1][0] >= level:
                    stack.pop()
                stack.append((level, title))
                blocks.append({"kind": "heading", "text": stripped, "level": level,
                               "start": line_start, "end": line_start + len(line),
                               "path": cur_path(), "heading": title})
            else:
                # 超过 heading_levels 的深层标题不能丢：当成普通段落保留，
                # 否则它下面的小节内容会失去唯一的标题线索。
                blocks.append({"kind": "paragraph", "text": line,
                               "start": line_start, "end": line_start + len(line),
                               "path": cur_path(), "heading": cur_heading()})
            i += 1
            continue

        # ---- 表格：连续 | 行整块保留 ----
        if TABLE_RE.match(line):
            j, start = i, line_start
            buf = []
            while j < len(lines) and (TABLE_RE.match(lines[j]) or not lines[j].strip()):
                if not lines[j].strip() and (j + 1 >= len(lines) or not TABLE_RE.match(lines[j + 1])):
                    break
                buf.append(lines[j])
                j += 1
            blocks.append({"kind": "table", "text": "".join(buf), "start": start,
                           "end": offsets[j - 1] + len(lines[j - 1]),
                           "path": cur_path(), "heading": cur_heading()})
            i = j
            continue

        # ---- 列表：连续列表项（含缩进续行）整组保留 ----
        if LIST_RE.match(line):
            j, start, buf = i, line_start, []
            while j < len(lines):
                cur = lines[j]
                if LIST_RE.match(cur) or (cur.startswith((" ", "\t")) and cur.strip()):
                    buf.append(cur)
                    j += 1
                elif not cur.strip():
                    # 空行后若仍是列表项，继续；否则结束
                    if j + 1 < len(lines) and LIST_RE.match(lines[j + 1]):
                        buf.append(cur)
                        j += 1
                    else:
                        break
                else:
                    break
            blocks.append({"kind": "list", "text": "".join(buf), "start": start,
                           "end": offsets[j - 1] + len(lines[j - 1]),
                           "path": cur_path(), "heading": cur_heading()})
            i = j
            continue

        # ---- 普通段落：到空行或结构行为止 ----
        j, start, buf = i, line_start, []
        while j < len(lines):
            cur = lines[j]
            if not cur.strip():
                break
            if HEADING_RE.match(cur) or FENCE_RE.match(cur) or TABLE_RE.match(cur):
                break
            if LIST_RE.match(cur):
                break
            buf.append(cur)
            j += 1
        blocks.append({"kind": "paragraph", "text": "".join(buf), "start": start,
                       "end": offsets[j - 1] + len(lines[j - 1]),
                       "path": cur_path(), "heading": cur_heading()})
        i = j

    if fence_buf:
        blocks.append({"kind": "code", "text": "".join(fence_buf), "start": fence_start,
                       "end": total, "path": cur_path(), "heading": cur_heading()})
    return blocks


# ══════════════════════════ 切块 ══════════════════════════

def _substantive(s: str) -> bool:
    """剔除纯符号句（``` 、| --- | 、# 标题残留），它们做重叠毫无意义"""
    return len(re.sub(r"[^\w\u4e00-\u9fa5]", "", s)) >= 4


NCT_RE = re.compile(r"\bNCT\d{6,}\b", re.I)
CATALOG_HEADER_WORDS = (
    "编号", "试验", "申办方", "机构", "分期", "入组", "预计", "完成时间",
    "临床试验", "文献", "作者", "年份", "nct",
)


def classify_table_role(text: str) -> str:
    """区分「对比表」与「目录/清单型长表」。

    catalog：临床试验注册表、文献清单这类逐行罗列事实的长表，逐行抽取价值极低；
    compare：字段少、行数少的多维对照表，需要整体保留供模型输出对照命题。
    """
    lines = [ln for ln in (text or "").splitlines() if ln.strip().startswith("|")]
    rows = [ln for ln in lines
            if not re.match(r"^\s*\|?[\s:|-]+\|?\s*$", ln)]
    header = rows[0] if rows else ""
    n_rows = max(0, len(rows) - 1)
    if len(NCT_RE.findall(text or "")) >= 3:
        return "catalog"
    lowered = header.lower()
    if n_rows >= 8 and any(w in lowered for w in CATALOG_HEADER_WORDS):
        return "catalog"
    return "compare"


def merge_table_role(a: str | None, b: str | None) -> str:
    """合并两块时的表格角色：catalog 优先，其次 compare。"""
    if "catalog" in (a, b):
        return "catalog"
    if "compare" in (a, b):
        return "compare"
    return "none"


def chunk_table_role(members: list[dict]) -> str:
    role = "none"
    for m in members:
        role = merge_table_role(role, m.get("table_role"))
    return role


def tail_overlap(text: str, limit: int) -> str:
    """从尾部取整句，累计不超过 limit。图片、SVG、标签不进重叠区。"""
    if limit <= 0:
        return ""
    clean = strip_html_visible(text)
    sents = [s for s in split_sentences(clean) if _substantive(s)]
    picked, n = [], 0
    for s in reversed(sents):
        if n + len(s) > limit and picked:
            break
        picked.append(s)
        n += len(s)
    return "".join(reversed(picked)).strip()


def split_table_block(b: dict, target: int) -> list[dict]:
    """超长表格按行切片，每片顶部拼回表头，保证每片独立可读。"""
    lines = b["text"].splitlines(keepends=True)
    if len(lines) < 3:
        return []
    sep = 2 if re.match(r"^\s*\|?[\s:|-]+\|?\s*$", lines[1]) else 1
    head, body = lines[:sep], lines[sep:]
    head_len = sum(len(x) for x in head)

    def make(rows: list[str], pos: int) -> dict:
        piece = "".join(head + rows).strip()
        return {
            "text": piece, "path": b["path"], "heading": b["heading"],
            "kind": "table",
            "start": b["start"] + pos,
            "end": b["start"] + pos + sum(len(x) for x in rows),
            "kinds": ["table"], "first_kind": "table", "last_kind": "table",
            "table_role": b.get("table_role", "compare"),
            "n_chars_raw": len(piece), "n_visible_chars": visible_len(piece),
            "merged_paths": [], "oversized": True,
        }

    out: list[dict] = []
    buf: list[str] = []
    size, pos, buf_pos = 0, head_len, head_len
    for ln in body:
        ln_len = visible_len(ln)
        if buf and size + ln_len > target:
            out.append(make(buf, buf_pos))
            buf, size, buf_pos = [], 0, pos
        buf.append(ln)
        size += ln_len
        pos += len(ln)
    if buf:
        out.append(make(buf, buf_pos))
    return out


_INLINE_TAGS = "mark|b|i|u|s|em|strong|span|sub|sup|del|ins|font|kbd|small|a"
_INLINE_TAG_RE = re.compile(rf"<(/)?({_INLINE_TAGS})\b[^>]*>", re.I)


def _open_inline_stack(text: str) -> list[tuple[str, str]]:
    """返回块内仍未闭合的行内开标签 [(标签名, 原始开标签文本)]。"""
    stack: list[tuple[str, str]] = []
    for m in _INLINE_TAG_RE.finditer(text):
        closing, name = bool(m.group(1)), m.group(2).lower()
        if closing:
            for idx in range(len(stack) - 1, -1, -1):
                if stack[idx][0] == name:
                    del stack[idx]
                    break
        else:
            stack.append((name, m.group(0)))
    return stack


def balance_inline_tags(chunks: list[dict]) -> list[dict]:
    """跨块被切开的成对标签：前块末尾补齐闭合，后块开头补回原始开标签。"""
    for idx in range(len(chunks) - 1):
        stack = _open_inline_stack(chunks[idx]["text"])
        if not stack:
            continue
        nxt = chunks[idx + 1]
        chunks[idx]["text"] = chunks[idx]["text"].rstrip() + "".join(
            f"</{name}>" for name, _ in reversed(stack))
        nxt["text"] = "".join(full for _, full in stack) + nxt["text"].lstrip()
        for ch in (chunks[idx], nxt):
            ch["n_chars_raw"] = len(ch["text"])
            ch["n_visible_chars"] = visible_len(ch["text"])
    return chunks


def chunk_blocks(blocks: list[dict], cfg: dict) -> tuple[list[dict], list[dict]]:
    scfg = cfg["split"]
    target = int(scfg["target_chars"])
    hard = int(scfg["max_chars"])
    ov_ratio = float(scfg["overlap_ratio"])
    ov_max = int(scfg["overlap_max_chars"])
    keep = set(cfg["structure"]["keep_together"])

    chunks: list[dict] = []
    cur: list[dict] = []
    cur_len = 0
    cur_path: str | None = None

    min_merge = int(scfg.get("min_merge_chars", 240))
    keep_heading = int(cfg["structure"].get("keep_heading_level", 1))
    # 超长表格三种去向：split 带表头按行切片，drop 整块丢弃，keep 原样保留
    explicit = cfg.get("_explicit", set())
    if "structure.oversized_table_mode" in explicit:
        table_mode = str(cfg["structure"]["oversized_table_mode"]).lower()
    elif "structure.drop_oversized_table" in explicit:
        table_mode = "drop" if cfg["structure"]["drop_oversized_table"] else "keep"
    else:
        table_mode = str(cfg["structure"].get("oversized_table_mode", "split")).lower()
    if table_mode not in ("split", "drop", "keep"):
        table_mode = "split"
    catalog_max = int(cfg["structure"].get("catalog_table_max_chars", 3600) or 0)
    dropped_big: list[dict] = []
    gaps: list[tuple[int, int]] = []   # 被丢弃的原文区间（start, end）

    def flush():
        nonlocal cur, cur_len
        if not cur:
            return
        body = "\n\n".join(b["text"].rstrip("\n") for b in cur).strip()
        if not body:
            cur, cur_len = [], 0
            return
        chunks.append({
            "text": body,
            "path": cur_path or "",
            "heading": cur[-1].get("heading", "") if cur else "",
            "start": cur[0]["start"],
            "end": cur[-1]["end"],
            "kinds": [b["kind"] for b in cur],
            "first_kind": cur[0]["kind"],
            "last_kind": cur[-1]["kind"],
            "n_chars_raw": len(body),
            "n_visible_chars": visible_len(body),
            "merged_paths": [],
            # 成员里有超长表格（keep 或切片后）就把标记带到块上，报告据此提示
            "oversized": any(x.get("oversized") for x in cur),
            "table_role": chunk_table_role(cur),
            "prev_context": "",
        })
        cur, cur_len = [], 0

    for i, b in enumerate(blocks):
        if b["kind"] == "heading":
            # 标题作为 section 边界：先封上一块
            if cfg["structure"]["split_sections"]:
                flush()
                cur_path = b["path"]
            # 标题行要留在块内：块必须能独立读懂，合并后也不丢结构线索
            if b.get("level", 2) >= keep_heading:
                cur.append({**b, "kind": "heading"})
                cur_len += visible_len(b["text"], "heading")
            continue

        if cur_path is None:
            cur_path = b["path"]
        # 跨节封块
        if cfg["structure"]["split_sections"] and b["path"] != cur_path:
            flush()
            cur_path = b["path"]

        blen = visible_len(b["text"], b["kind"])
        is_big_item = b["kind"] in ("table", "code", "list")

        # ── 表格：本身整块保持，且不受字数上限约束 ──
        # 表格必须和同节的引导段、表注、解释段同块，否则前后必留读不懂的碎片。
        # 含表格的块不按 target_chars / max_chars 切分，字符数只用于报告和下游统计。
        if b["kind"] == "table":
            role = classify_table_role(b["text"])
            b = {**b, "table_role": role}
            # 清单型长表只按 catalog_table_max_chars 放宽，避免几十行的注册表被切成大量碎片
            split_limit = catalog_max if (role == "catalog" and catalog_max > 0) else hard
            split_target = catalog_max if (role == "catalog" and catalog_max > 0) else target
            if blen > split_limit:
                pieces = split_table_block(b, split_target) if table_mode == "split" else []
                if pieces:
                    if cur:                        # 引导段一律并入第一片
                        head = pieces[0]
                        head["text"] = "\n\n".join(
                            [x["text"].rstrip() for x in cur] + [head["text"]]).strip()
                        head["start"] = cur[0]["start"]
                        head["kinds"] = [x["kind"] for x in cur] + head["kinds"]
                        head["first_kind"] = cur[0]["kind"]
                        head["n_chars_raw"] = len(head["text"])
                        head["n_visible_chars"] = visible_len(head["text"])
                        cur, cur_len = [], 0
                    chunks.extend(pieces[:-1])     # 最后一片留在块里接后文
                    cur = [pieces[-1]]
                    cur_len = pieces[-1]["n_visible_chars"]
                elif table_mode == "drop":
                    flush()                        # 引导段保留，不随表格一起丢
                    # 记下被丢区间，后续合并 / 加重叠一律不许跨过它：
                    # 一旦跨过，块的 char_start/char_end 就会把整张表也算在自己身上，
                    # 下游按区间回查原文时以为这段内容在块里，实际一个字都没有。
                    gaps.append((b["start"], b["end"]))
                    dropped_big.append({
                        "text": b["text"], "path": b["path"], "start": b["start"],
                        "end": b["end"], "n_chars_raw": blen,
                        "drop_reason": "oversized_table",
                    })
                else:                              # keep，或 split 无法切片
                    cur.append({**b, "oversized": True})
                    cur_len += blen
                cur_path = b["path"]
                continue

            cur.append(b)
            cur_len += blen
            continue          # 含表格的块不按字数封块，留给后续表注和解释段

        # ── 代码：整块保持，不拆。前面的引导句一起封进去，否则抽出来是残句 ──
        if b["kind"] == "code" and b["kind"] in keep:
            lead_only = cur and all(x["kind"] in ("paragraph", "heading") for x in cur)
            if lead_only and cur_len <= min_merge:
                cur.append(b)
                flush()
            else:
                flush()
                chunks.append({
                    "text": b["text"].strip(), "path": b["path"],
                    "heading": b["heading"], "start": b["start"], "end": b["end"],
                    "kinds": [b["kind"]], "first_kind": b["kind"],
                    "last_kind": b["kind"], "n_chars_raw": blen,
                    "n_visible_chars": blen,
                    "merged_paths": [], "oversized": blen > hard,
                    "table_role": "none", "prev_context": "",
                })
            cur_path = b["path"]
            continue

        # 超长段/列表：按句子切
        if blen > hard and not (is_big_item and b["kind"] in keep):
            for sent in split_sentences(b["text"]):
                slen = visible_len(sent.strip())
                if cur and cur_len + slen > target:
                    flush()
                cur.append({**b, "text": sent})
                cur_len += slen
                if cur_len >= target:
                    flush()
            continue

        # 块里有表格时，块尾的连续短段落继续并入：表注、图注、解读句
        # 不该被 target 拆开，否则表格后面必留十几字的碎块。
        # 遇到超过 min_merge 的实质段落才另起一块。
        table_context = bool(cur) and any(x["kind"] == "table" for x in cur)
        join_tail = table_context and blen <= min_merge
        # 下一块就是表格：这里先别封，否则表格前的长段落被单独切走，
        # 表格又从新块开始，等于把表格和它的上下文拆开。
        next_is_table = i + 1 < len(blocks) and blocks[i + 1]["kind"] == "table"
        if cur and cur_len + blen > target and not join_tail:
            flush()
        cur.append(b)
        cur_len += blen
        if cur_len >= target and not join_tail and not next_is_table:
            flush()

    flush()

    # ---- 无正文块先处理：纯标题 / 纯图片并进下一块，无处可并则丢弃 ----
    # 必须在合并之前做：否则一个 14 字的标题块会占据小块合并的"上一块"位置。
    chunks, dropped = merge_empty(chunks, cfg, gaps)    # 空块去向（也会避开被丢区间）
    dropped = dropped_big + dropped

    # ---- 碎块合并 ----
    chunks = merge_small(chunks, cfg, gaps)

    # ---- 修复被切开的成对行内标签：前块闭合、后块重开 ----
    chunks = balance_inline_tags(chunks)

    # ---- 加重叠：上一块尾部整句复制到下一块开头 ----
    # 只在「段落/列表收尾」时做。代码块、表格本身完整，从它们尾部取重叠会
    # 把 ``` 或表头复制到下一块，纯属污染。
    for idx, ch in enumerate(chunks):
        ch["order"] = idx
        ch["overlap_chars"] = 0
        ch.setdefault("prev_context", "")
    for idx in range(1, len(chunks)):
        prev, cur_ch = chunks[idx - 1], chunks[idx]
        # 重叠只在「同一节被切成多块」或「同一父节内部」发生。
        # 3.1 → 3.2 这种兄弟大节之间不重叠：那是换了主题，把上一节尾巴带过去只会污染。
        pp, pc = path_parent(prev["path"]), path_parent(cur_ch["path"])
        same_section = prev["path"] == cur_ch["path"]
        sibling_deep = pp == pc and len(pp.split(" / ")) >= 2
        if not (same_section or sibling_deep):
            continue
        if prev.get("last_kind") in ("code", "table"):
            continue
        if _spans_gap(prev["end"], cur_ch["start"], gaps):
            continue
        limit = min(int(visible_len(prev["text"]) * ov_ratio + 0.5), ov_max)
        ov = tail_overlap(prev["text"], limit)
        # 重叠句只作为「理解指代」的上下文，绝不并入净正文，否则相邻块会被重复抽取。
        if ov and not cur_ch["text"].startswith(ov[:20]):
            cur_ch["prev_context"] = ov
            cur_ch["overlap_chars"] = len(ov)
    return chunks, dropped


def path_parent(p: str) -> str:
    return p.rsplit(" / ", 1)[0] if " / " in p else p


def _spans_gap(a_end: int, b_start: int, gaps: list[tuple[int, int]]) -> bool:
    """块 a（止于 a_end）与块 b（始于 b_start）之间是否夹着被丢弃的内容。
    中间丢过东西就不许合并、不许加重叠——否则块的原文区间会跨过一片空档。"""
    return any(lo >= a_end - 1 and hi <= b_start + 1 for lo, hi in gaps)


def _residual_chars(text: str) -> int:
    """脱掉 HTML、图片、标题行、标点与空白之后还剩多少「字」"""
    t = strip_html_visible(text)
    t = re.sub(r"^\s*#{1,6}\s.*$", "", t, flags=re.M)
    return len(re.sub(r"[^\w\u4e00-\u9fa5]", "", t))


def _is_empty_chunk(ch: dict, thr: int) -> bool:
    """无正文块：只有标题、只有一张图、或者只剩一条分隔线。这种块抽不出任何知识点。"""
    res = _residual_chars(ch["text"])
    if res >= thr:
        return False
    return (set(ch["kinds"]) == {"heading"} or _has_media(ch["text"]) or res == 0)


def _is_pure_rule(ch: dict) -> bool:
    """纯分隔线（--- / ***）：并进下一块只是把分隔线搬过去，直接丢"""
    return (_residual_chars(ch["text"]) == 0
            and not _has_media(ch["text"])
            and "heading" not in ch["kinds"]
            and not any(k in ("table", "code") for k in ch["kinds"]))


def _is_title_date_chunk(ch: dict) -> bool:
    """
    「一级标题 + 日期」块：整块只有课程名/讲次名和一个日期
    （`# 免疫学 第 3 讲` + `日期：2026-10-19`）。这是课程元信息，不是知识。

    判定必须严格到「整块再无其它文字」：标题后面还跟着课程大纲、术语表、
    本讲范围的块不能丢——那些是正文。块里出现二级及以下标题的，一律不算。
    """
    lines = [l.strip() for l in ch["text"].splitlines() if l.strip()]
    if not lines:
        return False
    h1 = [l for l in lines if re.match(r"^#\s+\S", l)]
    dates = [l for l in lines if DATE_LINE_RE.match(l)]
    if len(h1) != 1 or not dates:
        return False
    # 除了这一个一级标题和日期行之外，不许有任何别的行
    return all(l in h1 or DATE_LINE_RE.match(l) for l in lines)


def merge_empty(chunks: list[dict], cfg: dict,
                gaps: list[tuple[int, int]] | None = None) -> tuple[list[dict], list[dict]]:
    """
    无正文块（纯标题、纯图）的去向：
      1) 后面紧跟着它的子节 → 并到下一块开头，当作父级标题保留（块仍然独立可读）
      2) 后面不是它的子节、或已经是最后一块 → 丢弃，记进报告
    丢弃会造成 char 覆盖上的一个小空洞，但留下一个只剩标题的块，下游只会抽出空卡片。
    """
    if not cfg["structure"].get("drop_empty_chunks", True):
        return chunks, []
    thr = int(cfg["split"].get("empty_min_chars", 20))
    out: list[dict] = []
    dropped: list[dict] = []
    i = 0
    while i < len(chunks):
        ch = chunks[i]
        # 「一级标题 + 日期」：整块就是文件名和日期，并入下一块会把课程名当正文，
        # 下游会照着一串日期编出「本讲介绍了…」的空卡。直接丢。
        if cfg["structure"].get("drop_title_date", True) and _is_title_date_chunk(ch):
            dropped.append({**ch, "drop_reason": "title_date"})
            if gaps is not None:
                gaps.append((ch["start"], ch["end"]))
            i += 1
            continue
        if _is_empty_chunk(ch, thr):
            if _is_pure_rule(ch):
                dropped.append({**ch, "drop_reason": "rule"})
                if gaps is not None:
                    gaps.append((ch["start"], ch["end"]))
                i += 1
                continue
            nxt = chunks[i + 1] if i + 1 < len(chunks) else None
            related = nxt is not None and (
                nxt["path"].startswith(ch["path"])
                or ch["path"].startswith(nxt["path"])
                or path_parent(nxt["path"]) == path_parent(ch["path"]))
            if related and _spans_gap(ch["end"], nxt["start"], gaps or []):
                related = False     # 中间是丢掉的表：并进去只会伪造区间
            if related:
                nxt["text"] = ch["text"].rstrip() + "\n\n" + nxt["text"].lstrip()
                nxt["start"] = min(nxt["start"], ch["start"])
                nxt["end"] = max(nxt["end"], ch["end"])
                nxt["kinds"] = ch["kinds"] + nxt["kinds"]
                nxt["first_kind"] = ch["first_kind"]
                nxt["n_chars_raw"] += ch["n_chars_raw"]
                nxt["n_visible_chars"] = nxt.get("n_visible_chars", 0) + ch.get("n_visible_chars", 0)
                nxt["merged_paths"] = [ch["path"]] + nxt.get("merged_paths", [])
                i += 1
                continue
            dropped.append({**ch, "drop_reason": "empty"})
            if gaps is not None:
                gaps.append((ch["start"], ch["end"]))
            i += 1
            continue        # 丢弃后必须跳过，否则会落进下面的 out.append
        out.append(ch)
        i += 1
    return out, dropped


def merge_small(chunks: list[dict], cfg: dict,
                gaps: list[tuple[int, int]] | None = None) -> list[dict]:
    """
    碎块合并，两档：
      same_section —— 同一节被切成多块，并回去（块 ≤ min_merge_chars 才并）
      sibling      —— 同一父节点下的同级小节打包（merge_scope = parent 时开启，
                      受 sibling_merge_max_chars 与 merge_target_ratio 双重约束）

    第二档会让一个块里装下两个同级小节。section_path 保留"本组第一块"的路径（最具体、
    可溯源），被并进来的小节全部列进 merged_paths——块不能假装那些内容不存在，
    但也不该把 section_path 退化成顶层标题，那样下游看到的全是"第 1 讲"。
    """
    if not cfg["structure"].get("merge_short_sections", True):
        return chunks
    s = cfg["split"]
    target = int(s["target_chars"])
    small = int(s.get("min_merge_chars", 240))
    scope = str(cfg["structure"].get("merge_scope", "parent")).lower()
    sib_max = int(s.get("sibling_merge_max_chars", 360))
    cap = target * float(s.get("merge_target_ratio", 1.15))

    out: list[dict] = []
    for ch in chunks:
        if out:
            prev = out[-1]
            gpath = prev.get("_group_path", prev["path"])   # 本组第一块的原始 path
            same = gpath == ch["path"]
            # 跨节打包必须从"整节的开头"起算（块首是标题行）。否则会把某节的尾段
            # 和下一节拼一起，块从半句话开始——它引用的上文留在上一块里，等于断章。
            sibling = (scope == "parent" and not same and sib_max > 0
                       and prev["first_kind"] == "heading"
                       and len(gpath.split(" / ")) == len(ch["path"].split(" / "))
                       and path_parent(gpath) == path_parent(ch["path"]))
            ch_vis = ch.get("n_visible_chars", ch["n_chars_raw"])
            prev_vis = prev.get("n_visible_chars", prev["n_chars_raw"])
            small_enough = ch_vis <= (small if same else sib_max)
            # 表格在前：同节的短解释段必须能接回来，否则表格后面永远留一个碎块。
            # 含表格的块不看容量，只要求被并入的那段本身够短。
            after_table = same and "table" in prev["kinds"]
            fits = after_table or prev_vis + ch_vis <= cap
            if ((same or sibling)          # 必须真有关系，否则会跨主题乱并
                    and small_enough
                    and not _spans_gap(prev["end"], ch["start"], gaps or [])
                    and prev["last_kind"] != "code"
                    and fits):
                prev["text"] = prev["text"].rstrip() + "\n\n" + ch["text"].lstrip()
                prev["end"] = max(prev["end"], ch["end"])
                prev["kinds"] = prev["kinds"] + ch["kinds"]
                prev["last_kind"] = ch["last_kind"]
                prev["n_chars_raw"] += ch["n_chars_raw"]
                prev["n_visible_chars"] = prev.get("n_visible_chars", 0) + ch.get("n_visible_chars", 0)
                prev["table_role"] = merge_table_role(prev.get("table_role"), ch.get("table_role"))
                prev["merged_paths"] = prev.get("merged_paths") or ([gpath] if sibling else [])
                if sibling:
                    prev["merged_paths"] = prev["merged_paths"] + [ch["path"]]
                    prev["_group_path"] = gpath
                continue
        out.append(ch)
    return out


# ══════════════════════════ 收集与输出 ══════════════════════════

def collect_files(targets: list[str], cfg: dict) -> list[tuple[Path, str]]:
    """返回 [(文件, doc_slug)]。递归时 slug 用相对路径，避免不同子目录同名文件撞 ID。"""
    globs = cfg["input"]["glob"]
    recursive = bool(cfg["input"]["recursive"])
    roots = [Path(t) for t in targets if Path(t).is_dir()]
    files: list[Path] = []
    for t in targets:
        p = Path(t)
        if p.is_file():
            files.append(p)
            continue
        if not p.is_dir():
            sys.exit(f"路径不存在：{t}")
        for g in globs:
            files.extend(sorted(p.rglob(g) if recursive else p.glob(g)))
    seen, out = set(), []
    for f in files:
        k = f.resolve()
        if k in seen:
            continue
        seen.add(k)
        rel = None
        for r in roots:
            try:
                rel = f.resolve().relative_to(r.resolve())
                break
            except ValueError:
                continue
        stem = rel.with_suffix("").as_posix().replace("/", "-") if rel else f.stem
        out.append((f, slugify(stem)))
    return out


def slugify(stem: str) -> str:
    s = re.sub(r"[^\w\u4e00-\u9fa5-]+", "-", stem).strip("-").lower()
    return s or "doc"


def write_outputs(doc_slug: str, chunks: list[dict], cfg: dict, out_dir: Path,
                  jsonl_path: Path, write_md: bool) -> list[dict]:
    rows = []
    if write_md:
        (out_dir).mkdir(parents=True, exist_ok=True)
    for ch in chunks:
        cid = f"{doc_slug}-{ch['order'] + 1:03d}"
        row = {
            "chunk_id": cid,
            "doc": doc_slug,
            "order": ch["order"],
            "section_path": ch["path"],
            "heading": ch["heading"],
            "merged_paths": ch.get("merged_paths", []),
            "char_start": ch["start"],
            "char_end": ch["end"],
            "n_chars": len(ch["text"]),
            "n_visible_chars": ch.get("n_visible_chars", visible_len(ch["text"])),
            "overlap_chars": ch.get("overlap_chars", 0),
            "kinds": ch.get("kinds", []),
            "oversized": bool(ch.get("oversized")),
            "table_role": ch.get("table_role", "none"),
            "prev_context": ch.get("prev_context", ""),
            "text": ch["text"],
        }
        rows.append(row)
        if write_md:
            fm = "\n".join([
                "---",
                f"chunk_id: {cid}",
                f"doc: {doc_slug}",
                f"order: {ch['order']}",
                f"section_path: {ch['path']}",
                f"heading: {ch['heading']}",
                f"char_start: {ch['start']}",
                f"char_end: {ch['end']}",
                f"n_chars: {len(ch['text'])}",
                f"n_visible_chars: {ch.get('n_visible_chars', visible_len(ch['text']))}",
                f"overlap_chars: {ch.get('overlap_chars', 0)}",
                f"table_role: {ch.get('table_role', 'none')}",
                "---",
                "",
            ])
            prev = str(ch.get("prev_context") or "").strip()
            if prev:
                # 重叠上下文只用于补全指代，不参与抽取；用注释隔离，避免混进正文
                fm += ("<!-- prev_context（仅用于补全指代，不抽取）\n"
                       + prev.replace("-->", "—>") + "\n-->\n\n")
            (out_dir / f"{cid}.md").write_text(fm + ch["text"] + "\n", encoding="utf-8")
    return rows


def main() -> int:
    ap = argparse.ArgumentParser(
        description="长笔记 → 抽取用文本块（结构感知切分）",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="例：python chunk_notes.py notes/ --config chunk.toml")
    ap.add_argument("targets", nargs="*", help="笔记文件或目录")
    ap.add_argument("--config", help="TOML/JSON 配置")
    ap.add_argument("--init-config", metavar="PATH", help="生成配置模板后退出")
    ap.add_argument("--out", help="块文件目录（默认取配置）")
    ap.add_argument("--jsonl", help="索引文件路径（默认 <out>/chunks.jsonl）")
    ap.add_argument("--no-md", action="store_true", help="只写 jsonl，不写每块 .md")
    ap.add_argument("--dry-run", action="store_true", help="只打印统计，不写文件")
    args = ap.parse_args()

    if args.init_config:
        Path(args.init_config).write_text(CONFIG_TEMPLATE, encoding="utf-8")
        print(f"已生成配置模板：{args.init_config}")
        return 0

    if not args.targets:
        ap.error("缺少输入路径（文件或目录）")

    cfg = load_config(args.config)
    enc = cfg["input"]["encoding"]
    out_dir = Path(args.out or cfg["output"]["dir"])
    jsonl_path = Path(args.jsonl or (out_dir / cfg["output"]["jsonl"]))

    files = collect_files(args.targets, cfg)
    if not files:
        sys.exit("没有匹配到任何文件（检查 input.glob）")

    all_rows: list[dict] = []
    report, warns = [], []

    for f, slug in files:
        text = f.read_text(encoding=enc, errors="replace")
        fm_offset = 0
        if cfg["structure"]["drop_front_matter"]:
            text, fm_offset = strip_front_matter(text)
        if not text.strip():
            warns.append(f"空文件：{f}")
            continue
        blocks = parse_blocks(text, cfg, fm_offset)
        chunks, empty_dropped = chunk_blocks(blocks, cfg)
        rows = write_outputs(slug, chunks, cfg, out_dir, jsonl_path,
                             bool(cfg["output"]["write_md"]) and not args.no_md) \
            if not args.dry_run else [
                {"chunk_id": f"{slug}-{c['order'] + 1:03d}", "doc": slug,
                 "n_chars": len(c["text"]),
                 "n_visible_chars": c.get("n_visible_chars", visible_len(c["text"])),
                 "section_path": c["path"],
                 "overlap_chars": c.get("overlap_chars", 0),
                 "oversized": bool(c.get("oversized")), "order": c["order"]}
                for c in chunks]
        all_rows.extend(rows)

        sizes = [r["n_visible_chars"] for r in rows] or [0]
        ov_ratio = (sum(r.get("overlap_chars", 0) for r in rows)
                    / max(sum(sizes), 1))
        merged = sum(1 for c in chunks if c.get("merged_paths"))
        catalog = sum(1 for c in chunks if c.get("table_role") == "catalog")
        report.append(
            f"{f.name:<32} 块 {len(rows):>3}　"
            f"字符 {sum(sizes):>6}　均 {sum(sizes) / max(len(sizes), 1):>6.0f}　"
            f"最大 {max(sizes):>4}　最小 {min(sizes):>4}　"
            f"合并 {merged:>2}　丢弃 {len(empty_dropped):>2}　目录表 {catalog:>2}　重叠 {ov_ratio:.1%}")
        for r in rows:
            if r.get("oversized"):
                warns.append(f"{r['chunk_id']} 超硬上限（整块保留：代码块，或 keep 模式的表格）")
            elif r["n_visible_chars"] < int(cfg["split"]["min_chars_warn"]):
                warns.append(f"{r['chunk_id']} 偏小（{r['n_visible_chars']} 字）："
                             f"{r.get('section_path', '')}")
        for d in empty_dropped:
            label = DROP_LABELS.get(d.get("drop_reason", "empty"), "丢弃块")
            warns.append(f"{label}（{d['n_chars_raw']} 字，{d.get('path') or '无 section'}）："
                         f"{d['text'].strip()[:40]}")
        if not any(b["kind"] == "heading" for b in blocks):
            warns.append(f"{f.name} 没有检测到标题：整篇按段落切，section_path 全为空")

    if not args.dry_run:
        jsonl_path.parent.mkdir(parents=True, exist_ok=True)
        with jsonl_path.open("w", encoding="utf-8") as fh:
            for r in all_rows:
                fh.write(json.dumps(r, ensure_ascii=False) + "\n")

    lines = [
        "═" * 74,
        "chunk_notes —— 切块报告",
        "═" * 74,
        f"文件 {len(files)} 个　块 {len(all_rows)} 个　"
        f"总字符 {sum(r['n_chars'] for r in all_rows)}　"
        f"可见字 {sum(r['n_visible_chars'] for r in all_rows)}",
        "",
    ]
    lines += report
    if warns:
        lines += ["", f"【警告 {len(warns)} 条】"] + [f"  ⚠ {w}" for w in warns[:60]]
        if len(warns) > 60:
            lines.append(f"  … 另有 {len(warns) - 60} 条，见输出目录")
    if not args.dry_run:
        lines += ["", f"块文件目录：{out_dir}", f"索引：{jsonl_path}"]
        (out_dir / "chunk-report.txt").parent.mkdir(parents=True, exist_ok=True)
        (out_dir / "chunk-report.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))
    return 0


if __name__ == "__main__":
    sys.exit(main())
