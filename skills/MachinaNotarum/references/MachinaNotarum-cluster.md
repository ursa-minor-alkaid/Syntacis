# 聚类阶段：跨讲归并与主题分簇

阶段 3 由 `scripts/cluster_atoms.py` 完成。脚本只读消费 atomize 账本与块索引：精确归并、候选对生成、并查集合并、产物编译与自检由代码完成，同义判定与主题命名交给模型。atomize 账本、`compiled/` 与 `chunks/` 都不被改写。

## 输入与输出

输入：

| 路径 | 用途 |
|---|---|
| `<run>/atomize/atomize_cache.jsonl` | 位置参数。每个 `chunk_id` 取最后一行，只收集 `status == "ok"` 的 `atoms` |
| `<run>/chunks/chunks.jsonl` | `--chunks`。建 `chunk_id → {text, doc, section_path, heading}` 索引，用于候选对消歧片段与自检回查 |

原子行用到 `id`、`atom`、`chunk_id`、`doc`、`order`、`section_path`。`doc`、`order`、`section_path` 缺失时回退到块索引。原子 `id` 重复时脚本停止，避免污染下游。

产出：

| 路径 | 内容 |
|---|---|
| `<run>/clusters/terms.md` | 全局术语索引，按首次出现的讲次与块序号排列 |
| `<run>/clusters/clusters.md` | 主题簇清单，`# <课程>` + `## <簇名>` + 摘要 + 成员术语 |
| `<run>/clusters/cluster_map.jsonl` | 每个原子一行，映射到 term 与簇，供回查原文与下游消费 |
| `<run>/cluster/cluster_cache.jsonl` | 账本，一行一个批次的最新结果 |
| `<run>/cluster/cluster-report.txt` | 计数、Token、费用、自检结果、边界对、跨讲合并、失败与未判定批次 |

`clusters/` 是脚本专用目录，编译时本批不存在的 `.md` 与 `.jsonl` 会被清掉。分簇批次未全部完成时只重写 `terms.md`，不清理已有文件。

## term 与簇的定义

term 是一个概念的全部写法合并后的结果，带一个 `canonical` 与若干 `aliases`。

簇是单层、单归属的主题分组：一个 term 恰好属于一个簇，不做层级簇与多归属。簇名是名词短语，摘要是一句话。

## 精确归并

归一化（去标点、空白与符号后小写）后完全相同的写法并成一个写法组，不调接口。写法组是候选对与合并的最小单位。

写法组的代表写法取出现次数最多者，并列取归一化后字典序最小者。

## 候选对生成

避免全量两两比较：

1. 每个写法组取归一化串的字符 `merge.ngram_n` 元集合，长度不足 n 时整串作为一个 gram。
2. 用 gram 倒排表筛出至少共享一个 gram 的邻居，长度比超过 2 倍的直接排除。
3. 相似度按 Jaccard 计算；短串被长串包含时加 0.15 分，上限 1。
4. 每个写法组保留分数不低于 `merge.sim_threshold` 的前 `run.max_pairs_per_term` 个邻居，去重成无序对。
5. 按 `run.pair_batch_size` 分批。

相似度只决定哪些写法进候选，是否同一概念由模型判定。

## 两类判定

静态规则放 system 消息，批输入放 user 消息，批量请求才能命中 Prompt 缓存。`api.structured_mode` 的两种取值与 atomize 相同：`json_schema` 由接口做严格约束，`json_object` 把 Schema 嵌进 system 消息后由本地校验。

### 归并判定（merge）

输入是候选对数组，每对带 `pair_id`、相似度，以及两侧的写法、全部写法、所属讲次、所属小节与代表块原文片段（截断到 `run.context_chars`）。

输出 Schema：

```json
{"decisions": [{"pair_id": 0, "same": true, "canonical": "树突状细胞", "reason": "..."}]}
```

校验：`pair_id` 不重复且恰好覆盖本批；`same` 为 true 时 `canonical` 不能为空。

### 主题分簇（group）

输入是术语数组，每项带 `term_id`（全批统一编号）、`canonical`、别名、首次出现讲次、出现次数与小节样例。

输出 Schema：

```json
{"clusters": [{"name": "抗原提呈细胞", "summary": "...", "term_ids": [0, 1]}]}
```

校验：簇名非空、簇至少一个成员、`term_id` 不重复且恰好覆盖本批。跨批重复由「只能覆盖本批」这条约束排除。

解析、Schema 或覆盖校验失败时，脚本把错误信息追加成一条 user 消息重问，最多 `run.json_repair_attempts` 次，默认 2 次。仍失败则该批记 `failed`。

需要换整套提示词时，在 `cluster.toml` 的 `[prompt]` 里填 `system` 文件路径，填了就整份替换，不再拼接内建版本。覆盖文件需要自带输出形状，`json_object` 模式下的 Schema 仍由脚本追加。

## 合并应用

`same` 为 true 的对用并查集合并，每个连通分量一个 term。`canonical` 取模型给出的写法中出现次数最多者；模型给的写法都不在分量里时退回分量内出现次数最多者。其余写法进入 `aliases`，按出现次数降序、归一化字典序升序排列。

失败批次与未判定批次里的对按不同写法处理，不合并。

## 账本与断点续跑

每行一个批次，包含 `batch_id`、`kind`、`schema`、`status`、`input_fingerprint`、`payload`、`result`、`model`、`prompt_tokens`、`completion_tokens`、`latency_ms`、`attempts`、`error`、`updated_at`。同一个 `batch_id` 取最后一行。

`batch_id` 由批输入决定，格式为 `{kind}-{批输入 sha1 前 12 位}`。`input_fingerprint` 由 `CLUSTER_SCHEMA_VERSION`、`kind`、批输入与 system 提示词共同计算，任一项变化都会重跑该批。

| `status` | 含义 | 下次是否重跑 |
|---|---|---|
| `ok` | 判定通过覆盖校验 | 指纹没变就跳过 |
| `failed` | 调用或校验失败 | 重跑 |

复用账本结果前会重新校验一次，旧格式或不合规的结果按没有处理。`--force` 是整批重来；只重判个别批次用 `--force --only <batch_id>`，可以重复给多个批次。`--limit N` 的额度由归并与分簇两个阶段共用。

分簇批次没有全部拿到结果时，脚本只重写 `terms.md`，`clusters.md` 与 `cluster_map.jsonl` 保持原样，退出码为 1。

## 产物渲染

`terms.md`：

```markdown
# 术语索引

共 2 个术语，按首次出现的讲次与块序号排列。

## sit1-适应性免疫应答

- 树突状细胞（别名：DC） · 出现 5 次 · 簇：抗原提呈细胞
- 淋巴引流 · 出现 1 次 · 簇：淋巴组织
```

`clusters.md`：

```markdown
# 免疫学

## 抗原提呈细胞

摄取、加工并呈递抗原的细胞

- 树突状细胞（别名：DC）
- 巨噬细胞
```

`cluster_map.jsonl` 每行一个原子：

```json
{"atom_id": "sit1-001-a01", "term_id": "t0001", "canonical": "树突状细胞", "cluster_id": "c01", "cluster_name": "抗原提呈细胞", "doc": "sit1-适应性免疫应答", "section_path": "适应性免疫 / 抗原提呈", "chunk_id": "sit1-001"}
```

`term_id` 与 `cluster_id` 按本次运行顺序编号，重跑后可能变化；稳定标识是 `canonical` 与 `cluster_name`。

## 本地自检

编译后由 `self_check` 跑一遍，结果写进报告，不改变退出码：

| 项 | 判定 |
|---|---|
| 原子未映射 | `ok` 原子没有映射到任何 term，或原子文本为空 |
| 簇归属异常 | term 未归入任何簇、出现在多个簇，或簇引用了不存在的 term |
| 形状异常 | `canonical` 或别名为空；归一化长度超过 `cluster.term_max_chars`；含换行、顿号、`\|`、方括号或句末标点 |
| 专有名词无出处 | `canonical` 与别名里的英文与数值在该 term 所属任一块原文中都找不到 |
| 计数不一致 | 原子数不等于精确合并减少数、LLM 合并减少数与最终 term 数之和；映射记录数不等于原子数 |
| 阈值边界候选对 | 相似度落在 `merge.sim_threshold` ±0.05 内的对，附判定状态 |
| 跨讲合并术语 | 涉及两个及以上 `doc` 的 term，附讲次清单 |

专有名词检查只核 `[A-Za-z][A-Za-z0-9\-\.']*` 与 `\d+(?:\.\d+)?%?` 两类 token，中文写法不参与。

## 完成前自检

- `cluster-report.txt` 的失败批次为 0，分簇已完成。
- `cluster_map.jsonl` 的行数等于 `ok` 原子数，每个 term 恰好归属一个簇。
- 抽查 10 条合并，优先看跨讲合并与英文、缩写写法。
- 抽查簇命名与成员是否一致，簇名是否空泛。
- 随机抽 5 条 `cluster_map.jsonl` 记录回查块原文，确认 `chunk_id` 与 `section_path` 对得上。
- 阈值边界候选对逐条看过，确认没有漏掉同义写法。
