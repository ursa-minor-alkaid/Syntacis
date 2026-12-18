---
name: MachinaNotarum
description: 把已清洗的课程 Markdown/TXT 切成结构块，用脚本并发抽取核心实体，编译成每讲一个带小节的 Markdown 清单，再跨讲归并同义写法并分出主题簇，全程带本地自检。当用户要批量处理课件、演讲稿、课堂转写等课程笔记的实体化与术语聚类时使用。只覆盖分块、实体抽取、编译、聚类与自检，不做格式转换、去噪、翻译、逻辑串联与成品笔记。
---

# MachinaNotarum 原子化流水线

## 适用范围

输入是已经完成格式转换、去噪、标准化与中文翻译的课程 Markdown 或 TXT。产出是 `<run>/compiled/<序号>.md`，每讲一份按小节分组的核心实体清单，以及 `<run>/clusters/` 下的全局术语索引、主题簇清单与原子映射。每条原子只有一个模型字段 `atom`（核心实体名词短语）；`id`、`chunk_id`、`doc`、`order`、`section_path` 由代码写死，留在账本里供溯源。需要完整 JSONL 时加 `--jsonl-dir` 另存。

PPT、PDF、录音转写、噪声清理、翻译、逻辑串联与成品笔记都不在范围内。用户提出这些需求时，说明本技能不含该阶段并停止。同一小节内的重复实体会被去掉，跨讲去重与主题聚类由阶段 3 完成。逻辑审读交给 `RationisVolume` 的 `logic` 模块；该模块默认只读原笔记，只在用户主动提起时才参考本技能的 `compiled/` 与 `clusters/` 产物，不写回本技能产物。

## 变量

| 占位 | 含义 |
|---|---|
| `<skill>` | 本 SKILL.md 所在目录的绝对路径。脚本一律用 `<skill>/scripts/...` 调用，不依赖当前工作目录 |
| `<project_root>` | 当前 IDE 打开的文件夹（项目根目录）；优先读取常见 Agent/AI IDE 注入的工作区变量（CodeBuddy、Claude Code、Cursor、Gemini CLI、VS Code/Copilot、JetBrains、OpenCode、Qwen Code、Trae、Pi 等），取不到时用当前工作目录；不要按技能安装位置推导 |
| `<notes>` | 输入笔记目录，全程只读；用户未声明时默认为 `<project_root>` |
| `<run>` | 运行目录，存放本次全部中间产物与结果；用户未声明时默认为 `<project_root>/ai/machina` |

除非用户明确声明了别的路径，否则直接采用上述默认值，不要因缺省而询问。`<run>` 不存在时自动创建；已存在时沿用，但只允许包含本技能此前生成的产物，出现其它文件时停下来请用户确认。`<notes>` 默认为项目根目录，分块会按 `input.glob` 递归收集；用户只想处理其中一部分时，以其指定的文件或子目录为准。

`<project_root>` 的识别顺序为：`AI_PROJECT_ROOT`、`CODEBUDDY_PROJECT_DIR`、`CLAUDE_PROJECT_DIR`、`CURSOR_CWD`、`GEMINI_PROJECT_DIR`、`VSCODE_CWD`、`IDEA_INITIAL_DIRECTORY`、`OPENCODE_PROJECT_DIR`、`QWEN_PROJECT_DIR`、`TRAE_PROJECT_DIR`、`TRAESOLO_WORKSPACE`、`PI_WORKSPACE_DIR`、`PI_PROJECT_DIR`、`WORKSPACE_FOLDER_PATHS`，最后回退当前工作目录。`WORKSPACE_FOLDER_PATHS` 有多个路径时取第一个。

## 目录与产物

```
<run>/
├── config/
│   ├── chunk.toml
│   ├── atomize.toml
│   └── cluster.toml
├── chunks/                块文件与 chunks.jsonl
├── atomize/               atomize_cache.jsonl 与 atomize-report.txt
├── compiled/              <序号>.md（阶段 2 主产物）
├── cluster/               cluster_cache.jsonl 与 cluster-report.txt
├── clusters/              terms.md、clusters.md、cluster_map.jsonl（阶段 3 主产物）
└── atoms_jsonl/           可选：完整原子 JSONL，仅 --jsonl-dir 时生成
```

默认 `<run>` 是 `<project_root>/ai/machina`，该目录不存在时自动创建。脚本自身仍保留相对当前工作目录的 `ai/machina/chunks`、`ai/machina/atomize`、`ai/machina/compiled`、`ai/machina/cluster`、`ai/machina/clusters` 默认值；本技能默认工作目录就是 `<project_root>`，流水线一律显式使用 `<run>` 下的路径。

`compiled/` 是脚本专用目录，不放手工文件。每个输入笔记对应一个 `<序号>.md`；该笔记没有原子时，文件仍会创建，只是只有标题。编译结果长这样：

```markdown
# sit1-适应性免疫应答

## 适应性免疫 / T 淋巴细胞：活化与功能

- CD3 复合体
- T 细胞受体信号转导
- ZAP-70

## 适应性免疫 / B 细胞：活化与功能

- BCR
- CD40L
- 类别转换
```

`section_path` 变化时才写 `## 小节`，同节原子连续排列。不再生成 `_index.md`，索引信息由各讲的 `## 小节` 结构承担。原子按块的 `order` 排序，块内保持模型返回顺序。

---

## 执行顺序

四个阶段按顺序跑，不跳步、不换序、不并行。前一阶段的门禁不过，不进入下一阶段。

### 阶段 0 预检

先确定路径：用户明确声明 `<notes>` 或 `<run>` 时以用户为准；否则取 `<notes> = <project_root>`、`<run> = <project_root>/ai/machina`。使用默认值时不再向用户确认。

1. 确认 `python --version` 为 3.11 或更高。低于 3.11 读不了 TOML，改用 `.json` 配置或请用户升级。
2. 确认 `pydantic` 与 `openai` 已安装：`python -c "import pydantic, openai"`。缺包时提示 `pip install pydantic openai` 并停止。`atomize.py` 与 `cluster_atoms.py` 的 `--init-config`、`--dry-run` 不需要 `openai`，其余模式需要。
3. 确认抽取与聚类要用的密钥环境变量已设置，默认 `OPENAI_API_KEY`，以 `atomize.toml` 与 `cluster.toml` 的 `api_key_env` 为准。只检查是否存在，不打印内容。
4. 确认 `<notes>` 存在，且至少有一个 `.md` 或 `.txt` 文件。
5. 检查文件名冲突。讲义序号取文件名第一个 `-` 之前的前缀，一个序号只能对应一个 Markdown 文件。不同子目录的同名文件、大小写差异、空格与连字符互换都可能清洗成同一个 `doc`；发现同序号多来源时先让用户改名，不要合并。
6. 创建 `<run>`（不存在时自动新建）及其下的 `config/`、`chunks/`、`atomize/`、`compiled/`、`cluster/`、`clusters/` 子目录。
7. 首次运行把 `assets/` 下 `chunk.example.toml`、`atomize.example.toml` 与 `cluster.example.toml` 复制为 `<run>/config/chunk.toml`、`<run>/config/atomize.toml`、`<run>/config/cluster.toml`。恢复运行时沿用已有配置，不覆盖用户改过的提示词与阈值。

### 阶段 1 分块

```powershell
python "<skill>/scripts/chunk_notes.py" "<notes>" --config "<run>/config/chunk.toml" --out "<run>/chunks" --jsonl "<run>/chunks/chunks.jsonl"
```

门禁：

- `chunks.jsonl` 存在，每行可解析，`chunk_id` 全局唯一。
- 每块带 `n_chars`（原始字符数）与 `n_visible_chars`（脱掉 HTML 标签后的可见字符数）。HTML 标签原样留在块文本里，只在计算长度与切句时忽略。
- 每块正文 `text` 是零重叠净正文。上一块末尾的重叠句单独放在 `prev_context`，不参与抽取。
- 每块带 `table_role`，取值为 `catalog`（清单型长表）、`compare`（对比表）或 `none`。
- 超长表格按 `oversized_table_mode` 处理，默认 `split`，另有 `keep` 与 `drop`。清单型长表在 `catalog_table_max_chars` 以内整块保留。
- 表格不独立成块。引导句、表格、解释段与表注装在同一块；含表格的块不受 `target_chars` 与 `max_chars` 约束，只按小节和标题封块。
- 看一遍 `chunk-report.txt` 里的小块、无正文块、超长表格丢弃警告与目录表数量。被丢弃的内容不许用模型常识补写。

### 阶段 2 原子化

```powershell
python "<skill>/scripts/atomize.py" "<run>/chunks/chunks.jsonl" `
    --config "<run>/config/atomize.toml" `
    --out-dir "<run>/atomize" --compiled-dir "<run>/compiled"
```

脚本对每个块单独发请求，并发受控，结果写进账本。模型只产出 `atom`，其余字段由代码写死。一条 atom 是一个核心实体名词短语，允许概括性概念标签，但英文术语、分子名、基因名、药物名与数值必须沿用原文写法。先加 `--limit 5` 试跑，确认 atom 是名词短语、一条只含一个实体、并列主体已拆条，再全量。

常用参数：

| 参数 | 用途 |
|---|---|
| `--limit N` | 只处理前 N 个未完成块，调 Prompt 用 |
| `--only <chunk_id>` | 只处理指定块，可重复；配合 `--force` 做定点重抽 |
| `--force` | 忽略账本，整批重跑 |
| `--concurrency N` | 覆盖配置里的并发数 |
| `--compiled-dir <dir>` | 核心实体清单输出目录，默认 `ai/machina/compiled` |
| `--jsonl-dir <dir>` | 额外写出完整 JSONL，含 id 与溯源字段 |
| `--no-dedup` | 关闭小节内去重，调试用 |
| `--dry-run` | 只打印待处理块数、序号文件与配置摘要，不调接口 |

产出是 `<run>/compiled/<序号>.md`、`<run>/atomize/atomize_cache.jsonl` 与 `<run>/atomize/atomize-report.txt`。账本完整的批次重跑同一条命令即可重建产物，不会重新调接口。

门禁：

- `atomize-report.txt` 的失败块为 0。有失败块先按报告里的错误摘要处理，再重跑同一条命令。
- 每个序号前缀只对应一个 `doc`。同前缀多 `doc` 时脚本会停下并列出冲突，不写任何产物。
- 原子 `id` 全局唯一，每个 `chunk_id` 都能在 `chunks.jsonl` 里找到。
- `compiled/` 的 `.md` 数量等于输入笔记数；每个文件可读，形如 `# doc` + `## 小节` + `- atom`。
- 报告自检段逐条看：形状异常、chunk 归属异常、专有名词无出处、单块原子偏多。
- 零产出块逐个看一遍。原文确实没有可抽内容（图片、流程提示词）才继续；否则改 Prompt，用 `--force --only <chunk_id>` 重抽该块。
- 报告里的密度按 `原子数 / (原文可见字符数 / 1000)` 计算。数值异常低时先确认不是大量块零产出；异常高时先看是不是把同一实体拆得过碎。

提示词分层、字段约束、账本语义、零产出与自检规则见 [MachinaNotarum-atomize.md](references/MachinaNotarum-atomize.md)。

### 阶段 3 聚类

```powershell
python "<skill>/scripts/cluster_atoms.py" "<run>/atomize/atomize_cache.jsonl" `
    --chunks "<run>/chunks/chunks.jsonl" `
    --config "<run>/config/cluster.toml" `
    --out-dir "<run>/cluster" --clusters-dir "<run>/clusters"
```

脚本只读 atomize 账本与块索引，不回写、不改 `compiled/`。归一化后完全相同的写法先精确归并，再按字符 n-gram 相似度筛出候选对，调用接口判定是否同一概念，用并查集合并后把全部术语分进主题簇并命名。先加 `--dry-run` 看候选对规模与批次数，再加 `--limit 1` 试跑一批，确认判定与簇命名符合预期后全量。

常用参数：

| 参数 | 用途 |
|---|---|
| `--chunks <path>` | 块索引路径，必填 |
| `--limit N` | 本次只处理前 N 个未完成批次，归并与分簇共用额度 |
| `--only <batch_id>` | 只处理指定批次，可重复；配合 `--force` 做定点重判 |
| `--force` | 忽略账本，整批重跑 |
| `--concurrency N` | 覆盖配置里的并发数 |
| `--clusters-dir <dir>` | 主产物目录，默认 `ai/machina/clusters` |
| `--no-merge` | 跳过 LLM 归并，只做精确归并，调试用 |
| `--dry-run` | 只打印候选对规模、批次数与产物路径，不调接口、不写文件 |

产出是 `<run>/clusters/terms.md`、`<run>/clusters/clusters.md`、`<run>/clusters/cluster_map.jsonl`、`<run>/cluster/cluster_cache.jsonl` 与 `<run>/cluster/cluster-report.txt`。账本完整的批次重跑同一条命令即可重建产物，不会重新调接口。

门禁：

- `cluster-report.txt` 的失败批次为 0，未判定批次为 0，分簇已完成。
- `cluster_map.jsonl` 的行数等于阶段 2 的 `ok` 原子数；每个 term 恰好归属一个簇。
- 报告自检段逐条看：原子未映射、簇归属异常、形状异常、专有名词无出处、计数不一致。
- 阈值边界候选对逐条看过，确认没有漏掉同义写法。
- 抽查 10 条合并，优先看跨讲合并与英文、缩写写法。
- 抽查簇命名与成员一致性，簇名不得空泛。
- 随机抽 5 条 `cluster_map.jsonl` 记录回查块原文。

精确归并、候选对生成、两类判定的 Schema、账本语义与自检项见 [MachinaNotarum-cluster.md](references/MachinaNotarum-cluster.md)。

### 阶段 4 交付

交付时报告下面这些数字，全部取自各阶段产物，不靠估算：

| 指标 | 来源 |
|---|---|
| 输入笔记数 | 阶段 1 报告 |
| 块数、丢弃块数、目录表块数 | `chunks/chunk-report.txt` |
| 原子数、小节内去重条数、零产出块数、失败块数、Token 与估算费用 | `atomize/atomize-report.txt` |
| 密度（每千字原子数）、自检异常数 | `atomize/atomize-report.txt` |
| 各序号 Markdown 清单 | `compiled/*.md` |
| 精确归并组数、最终术语数、候选对数、判为同一的对数、主题簇数 | `cluster/cluster-report.txt` |
| 跨讲合并术语数、阈值边界对数、失败与未判定批次、Token 与估算费用 | `cluster/cluster-report.txt` |
| 全局术语索引、主题簇清单、原子映射 | `clusters/terms.md`、`clusters/clusters.md`、`clusters/cluster_map.jsonl` |

还要说清遗留风险：atom 粒度可能偏粗或偏碎，概括标签不逐字对应原文，图片内容按规则忽略，同一小节去重可能误合并措辞相同的实体，相似度阈值可能漏掉写法差异大的同义术语，簇为单层单归属。产物只提供实体清单与主题分组，不包含逻辑关系；用户主动提起时，这些产物可供 `RationisVolume` 的 `logic` 模块统一术语与核对覆盖，但不能充当逻辑缺口或顺序判断的证据；`logic` 默认只读原笔记。

---

## 断点续跑

每个阶段都看磁盘产物判断是否完成，不靠对话记忆。

阶段 1 重跑会覆盖 `chunks/`，必须在阶段 2 开始前一次跑完。阶段 2 按账本跳过已完成块；块指纹由 schema 版本、`text`、`prev_context`、`table_role` 共同计算，任一项变化都会重跑该块。账本里记录了 `schema` 字段，旧版本账本（四字段原子）会自动失效并整批重跑，不需要手工删账本。整批重来加 `--force`，账本损坏行跳过并在报告里计数。`compiled/` 每次由账本全量重建，本批不存在的序号文件会被清掉。恢复时先读已有配置和账本，不重建配置，也不覆盖用户改过的提示词。

阶段 3 按批次账本跳过已判定批次；批次指纹由 schema 版本、批输入与 system 提示词共同计算，任一项变化都会重跑该批。`--limit` 的额度由归并与分簇两个阶段共用。`clusters/` 每次全量重建，本批不存在的 `.md` 与 `.jsonl` 会被清掉；分簇批次未全部完成时只重写 `terms.md`，`clusters.md` 与 `cluster_map.jsonl` 保持原样。

## 失败处理

| 情况 | 处理 |
|---|---|
| 序号前缀对应多个 doc | 列出冲突文件，请用户重命名后重跑阶段 1 与阶段 2 |
| 缺 `openai` 或 `pydantic` | 提示 `pip install pydantic openai` 后停止，不降级成手工抽取 |
| 密钥环境变量为空 | 提示变量名后停止，不要让用户在配置文件里写明文密钥 |
| 401 / 403 | 密钥无效或没有模型权限，换密钥或换模型后重跑 |
| 429 / 5xx / 超时 | 脚本按指数退避重试；仍大面积失败就调小 `run.max_concurrency` 再跑 |
| 模型输出过不了 Schema | 脚本带报错重问两次；仍失败看 `atomize-report.txt` 的失败块，检查模型是否多输出了 `id`、`chunk_id` 等字段 |
| 账本损坏 | 报告会给出损坏行数，脚本已跳过；需要时删掉 `atomize/atomize_cache.jsonl` 重跑 |
| 自检报专有名词无出处 | 该 atom 可能被模型改写，核对原文后 `--force --only <chunk_id>` 重抽该块 |
| 自检报形状异常 | atom 过长、带分隔符或句末标点，改提示词或重抽该块 |
| 聚类批次失败 | 报告列出失败批次与错误摘要；处理后重跑同一条命令，失败批次自动重判 |
| 分簇未完成 | 只重写 `terms.md`；补齐未判定批次后重跑同一条命令 |
| 聚类自检报原子未映射或计数不一致 | atomize 账本可能被改动过，核对账本后重跑阶段 3 |
| 聚类自检报专有名词无出处 | canonical 或别名可能被模型改写，`--force --only <batch_id>` 重判该批 |
| 相似度阈值漏掉同义写法 | 调低 `merge.sim_threshold` 或调大 `run.max_pairs_per_term` 后 `--force` 重跑 |
| 簇名空泛或成员不一致 | 改提示词后 `--force --only <batch_id>` 重判该批 |
| `<run>`（默认 `<project_root>/ai/machina`）非空且含非本技能文件 | 与用户确认覆盖还是换目录，不擅自删除已有产物 |

## 边界

原子只有 `atom` 一个模型字段，写名词短语，不写定义展开、断言句、自测题、GAP 或图片说明。英文术语、分子名、基因名、药物名与数值必须与原文一致，不得捏造。`<img>` 与纯图片内容忽略，不猜图里的知识。原子只由 `atomize.py` 产出，不手工改 `compiled/`；`clusters/` 同样只由 `cluster_atoms.py` 产出，不手工改。要换行为就改配置或 Prompt，改完重跑该批块或该批次。跨讲去重与主题聚类由阶段 3 完成。逻辑串联与成品笔记不在本技能范围内；需要逻辑审读时由 `RationisVolume` 的 `logic` 负责，该模块默认只读原笔记，只在用户主动提起时参考本技能产物，不写回 `compiled/` 或 `clusters/`。`scripts/` 下的算法脚本不改；需要换行为时改配置或提示词。
