# 原子化阶段：脚本批量抽原子

阶段 2 由 `scripts/atomize.py` 完成。每块独立请求，结果落账本，字段由代码注入，模型只负责把原文拆成 `{term, text}`。

## 输入输出

输入：`<run>/chunks/chunks.jsonl`，一行一个块。

用到的字段：

| 字段 | 用途 |
|---|---|
| `chunk_id` | 原子 ID 前缀，逐字复制 |
| `doc` | 序号分组与出处 |
| `order` | 出处块序号与分组排序 |
| `section_path` / `heading` | 写进 user 消息，也写进原子行 |
| `text` | 原文，整块喂给模型 |
| `n_visible_chars` | 过短块判定；缺失时按脱壳规则本地计算 |

产出：

| 路径 | 内容 |
|---|---|
| `<run>/atoms/<序号>.jsonl` | 按讲义序号分组的原子，默认紧凑格式，一块一行 |
| `<run>/atoms_full/<序号>.jsonl` | 可选：完整版，逐条带溯源字段，`--full-dir` 或 `[output] full_dir` 开启 |
| `<run>/atomize/atomize_cache.jsonl` | 账本，一行一个块的最新结果 |
| `<run>/atomize/atomize-report.txt` | 状态计数、Token、费用、失败块、零产出块 |

不产跨序号的总表，也不产每原子 Markdown 或阅读版。两个原子目录都是专用目录，编译时会把本批已不存在的 `.jsonl` 清掉，避免校验读到陈旧原子。

## 默认格式：按块紧凑

```json
{"c":"sit1-适应性免疫应答-009","a":[["CD3 复合体","信号转导依赖与之非共价结合的 CD3 复合体（γ、δ、ε 链与 ζ 链）"]]}
```

- 一块一行，`c` 是 `chunk_id`，`a` 是按原顺序排列的 `[term, text]` 二元组。
- 还原规则：`a` 里第 i 项对应原子 `id` 的 `-aNN` 编号（i 从 1 开始，两位数字）；`doc`、`order`、`section_path`、`source` 用 `c` 回查 `chunks.jsonl`。
- 逐条重复溯源字段会让产物膨胀约五倍，且全部可推导，所以默认不写。校验脚本直接读紧凑格式，会先展开再按原子校验。
- `id` 全局唯一性在编译时仍按展开后的原子检查，重复即停止。

## 完整版字段（可选）

需要单条原子自带完整出处时加 `--full-dir`。字段与来源不变：

```json
{"id":"sit1-适应性免疫应答-009-a01","term":"CD3 复合体","text":"信号转导依赖与之非共价结合的 CD3 复合体（γ、δ、ε 链与 ζ 链）","chunk_id":"sit1-适应性免疫应答-009","doc":"sit1-适应性免疫应答","order":8,"section_path":"适应性免疫应答 / T 淋巴细胞：活化与功能","source":"[sit1-适应性免疫应答 chunk#9]"}
```

| 字段 | 来源 | 约束 |
|---|---|---|
| `id` | 代码 | `<chunk_id>-aNN`，按模型返回顺序编号，全局唯一 |
| `term` | 模型 | 简短关键词或术语，优先原文写法，通常 2 到 10 个汉字 |
| `text` | 模型 | 本块原文的逐字连续可见片段，不短于 8 个可见字 |
| `chunk_id` | 代码 | 逐字复制 |
| `doc` | 代码 | 逐字复制 |
| `order` | 代码 | 逐字复制块序号 |
| `section_path` | 代码 | 逐字复制 |
| `source` | 代码 | `[<doc> chunk#<order+1>]`，模型不写出处 |

模型若输出 `id`、`chunk_id`、`source` 等多余字段，严格 Schema 会拒绝并触发重问。

## 序号分组

讲义序号取文件名第一个 `-` 之前的前缀，经 `doc` 传递。一个序号只能对应一个 Markdown 源文件：

- `SIT1-适应性免疫应答.md` → `sit1.jsonl`
- `L4-细胞骨架.md` → `l4.jsonl`

同一前缀对应多个 `doc`（如 `l4-cytoskeleton` 与 `l4-细胞骨架`）时脚本停止并列出冲突，不静默合并。每个输入笔记都必须有一个 JSONL，即使没有原子也写空文件。

## 提示词分层

静态内容全部放在 system 消息里，动态内容只放在 user 消息里，这样批量请求能命中 Prompt 缓存。

system 消息包含：角色、JSON 形状、term/text 规则、原子性约束、忽略规则、反幻觉规则、跨块重叠说明、正反例、`course_name` 语境。

user 消息只有块元信息（`doc`、`section_path`、`heading`、块序号）与原文。

需要换整套提示词时，在 `atomize.toml` 的 `[prompt]` 里填文件路径，`system` 覆盖原子化提示词，`repair` 覆盖修复提示词。填了就整份替换，不再拼接内建版本。

## 提示词铁律

1. 只拆本块明确讲过的内容。模型认为属于常识但原文没写的，一律不写。
2. 块首尾可能混入相邻块的重叠句子。专注拆本块讲完整的内容，不必担心重复；漏抽比重复严重。
3. 一个原子只对应一个断言、一个术语或一个关系。并列多个机制、步骤或对比项时拆成多条。
4. `term` 只表达一个概念，优先用原文术语。不要写“某某的完整机制”这类长描述，也不要把并列概念塞进一个 term。
5. `text` 必须是原文里真实存在的连续可见片段。去掉 HTML 标签后仍要能原样搜到；改写、补字、跨段拼接都不允许。
6. 原文里的 `<mark>` 等标签只取标签之间的文字，标签本身不写进 `text`。
7. `<img>`、纯图片、页眉页脚、课程流程提示词不产原子；图片内容不许猜。
8. 原文缺口不补。公式看不清就只抄能抄的部分，不凭常识补全。

正例（term 已按短粒度示范）：

```json
{"atoms":[{"term":"树突状细胞","text":"树突状细胞（dendritic cell, DC）摄取抗原后经淋巴管迁移至引流淋巴结，将抗原肽-MHC 复合物呈递给初始 T 细胞，使其活化。"},{"term":"淋巴引流依赖","text":"没有淋巴引流的组织不通过这条路径启动适应性免疫应答。"}],"no_atom_reason":""}
```

反例：`term` 写成“树突状细胞摄取抗原后迁移并活化T细胞的完整机制”；`text` 写成“DC 会把抗原带到淋巴结，然后激活 T 细胞”；把多个环节合成一个原子。

## 无原子的块

模型返回空 `atoms` 时，账本记 `empty`，`no_atom_reason` 写明原因。该笔记的 JSONL 仍会创建，只是没有对应行。校验阶段对可见字数达到阈值的零产出块报 `W08`，逐个核对：原文确实无可拆内容才继续，否则改 Prompt 后对该块重跑。

`no_atom_reason` 非空但 `atoms` 也非空属于模型自相矛盾，脚本按有原子处理，不额外拦截。

## 结构化输出与重问

`api.structured_mode` 有两种取值。

| 取值 | 用法 |
|---|---|
| `json_schema` | 默认。把 Pydantic 生成的 Schema 交给接口做严格约束，多余字段与错误类型会被直接拒绝 |
| `json_object` | 用于不支持严格 Schema 的中转或本地模型。Schema 嵌进 system 消息，由本地 Pydantic 校验 |

两种模式都走本地校验。解析失败或字段不合规时，脚本把校验错误追加成一条 user 消息重问，最多 `run.json_repair_attempts` 次（默认 2）。仍失败则该块记 `failed`，错误原文进报告。

## 账本与断点续跑

每行一个块，包含 `chunk_id`、`status`、`atoms`、`no_atom_reason`、`model`、`prompt_tokens`、`completion_tokens`、`latency_ms`、`attempts`、`text_sha1`、`error`、`updated_at`。读取时同一个 `chunk_id` 取最后一行。

| `status` | 含义 | 下次是否重跑 |
|---|---|---|
| `ok` | 正常出原子 | 块文本没变就跳过 |
| `empty` | 已判定无可拆内容 | 块文本没变就跳过 |
| `skipped_too_short` | 可见字数低于 `run.min_visible_chars` | 块文本没变就跳过 |
| `failed` | 调用或校验失败 | 重跑 |

`text_sha1` 存的是块文本指纹。重新切块导致文本变化时，该块自动重跑，不需要 `--force`。`--force` 是整批重来；只想重抽个别块，用 `--force --only <chunk_id>`，可以重复给多个块。

## 修复

修复模式只处理 `validation/retry.jsonl` 列出的块：

```powershell
python atomize.py chunks/chunks.jsonl --config atomize.toml --out-dir atomize --atoms-dir atoms --retry validation/retry.jsonl --validate-result validation/validate-result.json
```

- 先读 `retry.jsonl` 拿坏原子 ID、错误码与提示，再读 `validate-result.json` 拿字段名和详情（例如「最接近的原文」）。
- 修复 Prompt 带上块原文、该块当前原子 JSON、逐条问题。
- 模型要输出该块的完整原子数组。脚本重新编号后覆盖账本，所以不会产生重复原子或 ID 漂移。
- 修复要求只改被点名的字段，其余逐字保留；不许删除未报错的原子；不许新增原文没有的内容。
- 修复返回空原子视为失败，保留账本里的旧原子，报告里单列。
- `model.retry` 为空时复用 `model.main`。

闭环模式把这一步自动串起来：原子化完成后执行 `--validate-cmd`，按 `--validate-result` 的 ERROR 数决定是否再修一轮，直到归零或达到 `--max-retry-rounds`。

## 完成前自检

进入校验阶段之前逐项确认：

- `atomize-report.txt` 的失败块为 0。
- `atoms/` 的 `.jsonl` 数量等于输入笔记数，每个文件可解析。
- 原子 `id` 没有重复，每个 `chunk_id` 都能在 `chunks.jsonl` 里找到。
- 每个序号前缀只对应一个 `doc`。
- 零产出块清单逐条看过，原因写得具体。
- 抽查 5 到 10 条原子：term 是否够短、text 是否逐字原文、是否混入图片或流程提示词。
- 单块原子数超过 `run.max_atoms_warn` 的块，抽几条看是否拆得过碎。
