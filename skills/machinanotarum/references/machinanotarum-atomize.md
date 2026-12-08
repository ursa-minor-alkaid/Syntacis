# 原子化阶段：命题重写与 Markdown 编译

阶段 2 由 `scripts/atomize.py` 完成。每块单独请求，结果落账本，字段由代码注入。模型只负责把原文拆成 `{kind, entity, claim, quote}`，其中 `claim` 要重写，`quote` 负责逐字证据。

## 输入与输出

输入是 `<run>/chunks/chunks.jsonl`，一行一个块。用到的字段如下：

| 字段 | 用途 |
|---|---|
| `chunk_id` | 原子 ID 前缀，逐字复制 |
| `doc` | 序号分组与出处 |
| `order` | 出处块序号、`short_id` 与分组排序 |
| `section_path` / `heading` | 写进 user 消息，也写进编译标题 |
| `table_role` | `compare` 保留表格结构，`catalog` 只提炼规律 |
| `prev_context` | 以 `<context_only>` 传入，只用于补全指代 |
| `text` | 净正文，整块作为 `<extract_target>` 喂给模型 |
| `n_visible_chars` | 过短块判定；缺失时按脱壳规则本地计算 |

产出：

| 路径 | 内容 |
|---|---|
| `<run>/compiled/<序号>.md` | 主产物，按讲义序号分组的锚点 Markdown，不写 `quote` |
| `<run>/compiled/_index.md` | 全局导航索引：每讲按小节列原子数、字符数与核心实体 |
| `<run>/atoms_jsonl/<序号>.jsonl` | 可选：完整原子，逐条带 `quote` 与溯源字段，`--jsonl-dir` 开启 |
| `<run>/atomize/atomize_cache.jsonl` | 账本，一行一个块的最新结果 |
| `<run>/atomize/atomize-report.txt` | 状态计数、Token、费用、压缩比、失败块、零产出块 |

`compiled/` 与 `atoms_jsonl/` 都是专用目录。编译时本批不存在的文件会被清掉，`compiled/_index.md` 保留并重建。

## 原子契约

| 字段 | 来源 | 约束 |
|---|---|---|
| `kind` | 模型 | `fact` 定义/属性/分类/阈值；`mechanism` 机制/通路/步骤；`compare` 多维对比；`case` 实验、模型、临床案例 |
| `entity` | 模型 | 核心主语，2 到 18 字；多个对比主体用英文逗号分隔，如 `TCR-T,CAR-T` |
| `claim` | 模型 | 重写后的独立命题，补全主语，脱离上下文能读懂；不得改动分子名、标志物、药物名、百分比、剂量与年份；`compare` 直接输出精简 Markdown 表格 |
| `quote` | 模型 | 从 `extract_target` 逐字复制的 10 到 40 个可见字连续片段，只供机械校验 |
| `id` | 代码 | `<chunk_id>-aNN`，按模型返回顺序编号，全局唯一 |
| `short_id` | 代码 | `<序号>-<order+1 两位>.<原子序号>`，如 `sit6-46.1` |
| `chunk_id` / `doc` / `order` / `section_path` | 代码 | 逐字复制块索引 |
| `source` | 代码 | `[<doc> chunk#<order+1>]` |

模型多输出 `id`、`chunk_id`、`source` 这类字段时，严格 Schema 会拒绝并触发重问。

## claim 的写法

`claim` 是给人读的命题，目标读者是忙、懂行、没耐心看废话的同行。第一句直接给判断、机制或结论，条件和边界放在后面。主语要落在具体细胞、分子或过程上，动词要落实，别用「进行了」「实现了」这种空壳搭配。

重写，不摘抄。原文提供事实，`claim` 用自己的句法重建；整句照搬会让压缩失效，也会把课堂口语带进交付物。通常 20 到 60 字，一句话能说清就不写两句。`compare` 的 Markdown 表格不受这条限制。

删铺垫、重复、课堂提醒和举例，留术语、数值、条件与例外。原文说「值得注意的是」「综上所述」，直接删掉，从事实写起。原文用「不仅……更……」撑气势，改成直陈。原文堆三个近义词，留最准确的那个。命题之间的逻辑自己接上，不用「首先/其次/此外/同时」硬转场。

中文按中文语序写。少堆「的」，少用无必要的「被」，不写「这一现象体现了……」这类空壳句。不向读者解释自己正在做什么，不写「本块介绍」「下面说明」。

```text
原文：树突状细胞（DC）摄取抗原后经淋巴管迁移至引流淋巴结，将抗原肽-MHC 复合物呈递给初始 T 细胞，使其活化。
claim：树突状细胞把抗原经淋巴管带到引流淋巴结，用抗原肽-MHC 复合物激活初始 T 细胞。
```

## 编译格式

```markdown
# sit1-适应性免疫应答

## 适应性免疫 / T 淋巴细胞：活化与功能

- [sit1-09.1|mechanism|CD3 复合体] T 细胞受体信号转导依赖与之非共价结合的 CD3 复合体。
- [sit1-09.2|compare|TCR-T,CAR-T]
  | 维度 | TCR-T | CAR-T |
  |---|---|---|
  | 识别对象 | MHC-肽复合物 | 表面抗原 |
```

文档顶部写 `# <doc>`。`section_path` 变化时写 `## <section_path>`，为空时写 `## 未分组`。单行 `claim` 与 `[short_id|kind|entity]` 同一行；多行 `claim` 换行后整体缩进两格，保留表格结构。`quote` 不进入交付物。

### 文档内轻去重

默认开启，`--no-dedup` 关闭。同一 `doc` 内，`claim` 归一化后完全相同的条目保留首条。同一 `section_path` 或相邻两个块之间，`kind` 相同且较短 `claim` 被较长 `claim` 完整包含时，保留信息更全的一条；`compare` 与含表格的 `claim` 不参与包含判断。去重条数写进报告。跨讲重复留给下游。

### 全局索引

`_index.md` 每讲一节，按小节列出小节名、原子条数、`claim` 编译字符数，以及该节去重后的核心 `entity`。实体最多列 15 个，按首次出现顺序。

## 序号分组

讲义序号取文件名第一个 `-` 之前的前缀，经 `doc` 传递。一个序号只能对应一个 Markdown 源文件：

- `SIT1-适应性免疫应答.md` → `sit1.md`
- `L4-细胞骨架.md` → `l4.md`

同一前缀对应多个 `doc`（如 `l4-cytoskeleton` 与 `l4-细胞骨架`）时脚本停止并列出冲突，不静默合并。每个输入笔记都要有一个 Markdown，即使没有原子也写只含标题的空文件。

## 提示词分层

静态内容全部放 system 消息，动态内容只放 user 消息，批量请求才能命中 Prompt 缓存。

system 消息包含角色、JSON 形状、四个字段的规则、写法约束、原子性、`<context_only>` 与 `<extract_target>` 的边界、空壳死词禁令、教学事务过滤、表格保型、忠实原文与数值要求、正反例，以及 `course_name` 语境。

user 消息只有块元信息（`doc`、`section_path`、`heading`、`table_role`、块序号）、可选的 `<context_only>` 与 `<extract_target>` 原文。

需要换整套提示词时，在 `atomize.toml` 的 `[prompt]` 里填文件路径。`system` 覆盖命题化提示词，`repair` 覆盖修复提示词，填了就整份替换，不再拼接内建版本。

## 抽取边界

只从 `<extract_target>` 抽取。`<context_only>` 只用来补全代词与隐含主语，不能从中抽新原子，也不能把其中的句子复制进 `quote`。

不产出 `entity` 与 `claim` 相同、或只有名词罗列的条目。孤立的图示标签与单独的动作词直接跳过。课堂练习规则、作业与展示排期、课程更名、学时说明等非学科内容忽略；整块只有这类内容时返回空 `atoms`。

`table_role == "compare"` 时合并为一条 `kind = "compare"` 原子，`claim` 保留精简 Markdown 表格。`table_role == "catalog"` 时不逐行抄 NCT 编号、医院名与预计入组数，只提炼 1 到 2 条规律。

分子名、基因名、药物名、数字与百分比必须与原文一致。原文缺图或断句处保留 `[待核对原图]`，不脑补。

## 无原子的块

模型返回空 `atoms` 时，账本记 `empty`，`no_atom_reason` 写明原因。该笔记的 Markdown 仍会创建，只是没有条目。校验阶段对可见字数达到阈值的零产出块报 `W08`，逐个核对：原文确实无可拆内容才继续，否则改 Prompt 后重跑该块。

`no_atom_reason` 非空但 `atoms` 也非空属于模型自相矛盾，脚本按有原子处理，不额外拦截。

## 结构化输出与重问

`api.structured_mode` 有两种取值：

| 取值 | 用法 |
|---|---|
| `json_schema` | 默认。Pydantic 生成的 Schema 交给接口做严格约束，多余字段与错误类型会被直接拒绝 |
| `json_object` | 用于不支持严格 Schema 的中转或本地模型。Schema 嵌进 system 消息，由本地 Pydantic 校验 |

两种模式都走本地校验。解析失败或字段不合规时，脚本把校验错误追加成一条 user 消息重问，最多 `run.json_repair_attempts` 次，默认 2 次。仍失败则该块记 `failed`，错误原文进报告。

## 账本与断点续跑

每行一个块，包含 `chunk_id`、`status`、`atoms`、`no_atom_reason`、`model`、`prompt_tokens`、`completion_tokens`、`latency_ms`、`attempts`、`text_sha1`、`fingerprint`、`error`、`updated_at`。同一个 `chunk_id` 取最后一行。

`fingerprint` 由 `text`、`prev_context`、`table_role` 共同计算，任一项变化都会触发该块重跑。

| `status` | 含义 | 下次是否重跑 |
|---|---|---|
| `ok` | 正常出原子 | 指纹没变就跳过 |
| `empty` | 已判定无可拆内容 | 指纹没变就跳过 |
| `skipped_too_short` | 可见字数低于 `run.min_visible_chars` | 指纹没变就跳过 |
| `failed` | 调用或校验失败 | 重跑 |

`--force` 是整批重来。只重抽个别块，用 `--force --only <chunk_id>`，可以重复给多个块。

## 修复

修复模式只处理 `validation/retry.jsonl` 列出的块：

```powershell
python atomize.py chunks/chunks.jsonl --config atomize.toml --out-dir atomize --compiled-dir compiled --retry validation/retry.jsonl --validate-result validation/validate-result.json
```

脚本先读 `retry.jsonl` 拿坏原子 ID、错误码与提示，再读 `validate-result.json`，关联所有 `ERROR` 的 `field` 与 `detail`，包括 `E11` 未命中的实体清单。修复 Prompt 带上块原文、`<context_only>`、该块当前原子 JSON 与逐条问题。

模型输出该块的完整原子数组，脚本重新编号后覆盖账本，不会产生重复原子或 ID 漂移。修复只改被点名的字段，其余逐字保留；不删未报错的原子；不新增原文没有的内容；`claim` 仍按同样的写法重写，不退回套话。修复返回空原子视为失败，保留账本里的旧原子，报告里单列。`model.retry` 为空时复用 `model.main`。

自动修复把这一步串起来：命题化完成后执行 `--validate-cmd`，按 `--validate-result` 的 ERROR 数决定是否再修一轮，直到归零或达到 `--max-retry-rounds`。`E09`、`E10`、`E11` 的字段与详情同样会带进修复 Prompt。

## 压缩比

报告里的压缩比按 `compiled_chars / source_visible_chars` 计算，目标区间约为 35% 到 55%。明显高于 0.7 时，先看 `claim` 是否仍在整句抄原文；明显低于 0.3 时，先确认不是大量块零产出，再看 `claim` 是否漏掉关键事实。

编译字符包含锚点与小节标题，原子短、小节多时这部分开销占比会升高。判断压缩效果时可以同时看 `claim` 正文总字符与原文可见字符的比值，避免把结构开销算成内容膨胀。

## 完成前自检

- `atomize-report.txt` 的失败块为 0。
- `compiled/` 的序号 Markdown 数量等于输入笔记数，`_index.md` 存在。
- 原子 `id` 没有重复，每个 `chunk_id` 都能在 `chunks.jsonl` 里找到。
- 每个序号前缀只对应一个 `doc`。
- 零产出块清单逐条看过，原因写得具体。
- 抽查 5 到 10 条原子：`entity` 够短，`claim` 独立可读且像人话，`quote` 是逐字原文，对比表只有一条 `compare`。
- 单块原子数超过 `run.max_atoms_warn` 的块，抽几条看是否拆得过碎。
