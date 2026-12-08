---
name: machinanotarum
description: 把已清洗的课程 Markdown/TXT 切成结构块，用脚本并发抽取只含关键词与原文短句的原子 {term,text}，按讲义序号输出原子 JSONL，并做机械原文校验与定向重抽。当用户要批量处理课件、演讲稿、课堂转写等课程笔记的原子化或校验原子时使用。只覆盖分块、原子化、校验，不做格式转换、去噪、翻译、去重、聚类、逻辑串联与成品笔记。
---

# machinanotarum 原子化流水线

## 适用范围

输入：已完成格式转换、去噪、标准化、中文翻译的 Markdown 或 TXT 课程笔记。

产出：`<run>/atoms/<序号>.jsonl`，一行一个原子，只含 `term`（关键词或术语）与 `text`（逐字原文短句），另由代码注入 `id`、`chunk_id`、`doc`、`order`、`section_path`、`source`。不产原子 Markdown、跨序号总表或卡片文件。

不处理：PPT、PDF、录音转文本、噪声清理、翻译、去重、聚类、逻辑串联、内容压缩、成品笔记。用户若要这些，说明本技能不含该阶段并停止。

## 变量

| 占位 | 含义 |
|---|---|
| `<skill>` | 本 SKILL.md 所在目录的绝对路径。所有脚本用 `<skill>/scripts/...` 调用，不依赖当前工作目录 |
| `<notes>` | 输入笔记目录，全程只读 |
| `<run>` | 运行目录，存放本次全部中间产物与结果 |

缺 `<notes>` 或 `<run>` 时先询问用户，不要自行假定路径。`<run>` 必须不存在、为空，或只含本技能此前生成的产物；出现其它文件时停止并请用户确认。

## 技能内容

```
machinanotarum/
├── SKILL.md
├── scripts/
│   ├── chunk_notes.py     结构感知切块
│   ├── atomize.py         并发原子化、账本续跑、靶向修复
│   └── validate_cards.py  原子校验与分流
├── references/
│   └── machinanotarum-atomize.md  原子契约、字段约束、修复规则
├── docs/
│   └── atomize-接口配置教程.md
├── tests/
│   ├── test_pipeline_regressions.py  分块与校验回归
│   └── test_atomize.py               原子化脚本回归
└── assets/
    ├── chunk.example.toml
    ├── atomize.example.toml
    └── validate.example.toml
```

`references/machinanotarum-atomize.md` 进入原子化阶段时读取。改动脚本后用 `python -m unittest discover -s "<skill>/tests" -p "test_*.py"` 验证，测试全部通过才继续跑流水线。

## 运行目录

```
<run>/
├── config/
│   ├── chunk.toml
│   ├── atomize.toml
│   └── validate.toml
├── chunks/                块文件与 chunks.jsonl
├── atomize/               atomize_cache.jsonl 与 atomize-report.txt
├── atoms/                 按讲义序号分组的原子 JSONL（默认紧凑格式，唯一主产物）
├── atoms_full/            可选：完整版原子（带溯源字段），仅 --full-dir 时生成
└── validation/            validate-result.json、review.md、retry.jsonl、validate-report.txt
```

脚本自身的默认输出是当前工作目录（一般即项目根）下的 `ai/machina/chunks`、`ai/machina/atomize`、`ai/machina/atoms`、`ai/machina/validation`，目录不存在时自动新建。流水线仍按下述结构显式传路径，避免与其它批次混淆。

`atoms/` 是脚本专用目录，不放手工文件。每个输入笔记对应一个 `<序号>.jsonl`；该笔记没有原子时也要产出空文件。

默认是紧凑格式，一块一行 `{"c": chunk_id, "a": [[term, text], ...]}`：第 i 个二元组对应原子 id 的 `-aNN` 编号，`doc`、`order`、`section_path`、`source` 用 `chunk_id` 回查 `chunks.jsonl` 即得。逐条带溯源字段会多付约八成字符，所以默认不写；确实需要单条原子的完整出处时，用 `--full-dir` 另存一份完整版。

## 执行顺序

四个阶段按序执行，不跳步、不换序、不并行。前一阶段门禁不通过，不进入下一阶段。

### 阶段 0 预检

1. 确认 `python --version` 为 3.11 或更高。低于 3.11 时 TOML 读不了，改用 `.json` 配置或请用户升级。
2. 确认 `pydantic` 与 `openai` 已安装：`python -c "import pydantic, openai"`。缺任一包时提示 `pip install pydantic openai` 并停止。`atomize.py --init-config` 与 `--dry-run` 不需要 `openai`，其余模式需要。
3. 确认抽取要用的密钥环境变量已设置（默认 `OPENAI_API_KEY`，以 `atomize.toml` 的 `api_key_env` 为准），只检查是否存在，不打印内容。
4. 确认 `<notes>` 存在且至少有一个 `.md` 或 `.txt` 文件。
5. 检查文件名冲突：讲义序号取文件名第一个 `-` 之前的前缀，一个序号只能对应一个 Markdown 文件。不同子目录下的同名文件、大小写差异或空格/连字符互换都可能清洗成同一个 `doc`；发现同序号多来源时先让用户改名，不要合并。
6. 创建运行目录与 `config/`、`chunks/`、`atomize/`、`atoms/`、`validation/` 子目录。
7. 首次运行把 `assets/` 下三份模板复制为 `<run>/config/chunk.toml`、`atomize.toml`、`validate.toml`。恢复运行时沿用已有配置，不覆盖用户改过的提示词与阈值。

### 阶段 1 分块

```powershell
python "<skill>/scripts/chunk_notes.py" "<notes>" --config "<run>/config/chunk.toml" --out "<run>/chunks" --jsonl "<run>/chunks/chunks.jsonl"
```

门禁：

- `chunks.jsonl` 存在且每行可解析，`chunk_id` 全局唯一。
- 每块带 `n_chars`（原始字符数）与 `n_visible_chars`（脱掉 HTML 标签后的可见字符数）。HTML 标签原样留在块文本里，只在计算长度、重叠与句切时忽略。
- 超长表格按 `oversized_table_mode` 处理：`split`（默认）、`keep`、`drop`。
- 表格不独立成块：引导句、表格、解释段与表注装在同一块。含表格的块不受 `target_chars` 与 `max_chars` 约束，只按小节和标题封块。
- 记下 `chunk-report.txt` 里的小块、无正文块、超长表格丢弃警告。被丢弃的内容不允许用模型常识补写。

### 阶段 2 原子化

```powershell
python "<skill>/scripts/atomize.py" "<run>/chunks/chunks.jsonl" `
    --config "<run>/config/atomize.toml" `
    --out-dir "<run>/atomize" --atoms-dir "<run>/atoms"
```

脚本对每个块独立请求、并发受控，结果写进账本。`id`、`chunk_id`、`doc`、`order`、`section_path`、`source` 由代码注入，不接受模型给的值。首次先用 `--limit 5` 试跑，确认 term 够短、text 是逐字原文、没有图片内容，再全量。

常用参数：

| 参数 | 用途 |
|---|---|
| `--limit N` | 只处理前 N 个未完成块，调 Prompt 用 |
| `--only <chunk_id>` | 只处理指定块，可重复；配合 `--force` 做定点重抽 |
| `--force` | 忽略账本，整批重跑 |
| `--concurrency N` | 覆盖配置里的并发数 |
| `--atoms-dir <dir>` | 紧凑原子输出目录，默认 `ai/machina/atoms` |
| `--full-dir <dir>` | 额外写出完整版原子（带 `id`、`doc`、`section_path`、`source`），一般不需要；也可在配置 `[output] full_dir` 里设 |
| `--dry-run` | 只打印待处理块数、序号文件与配置摘要，不调接口 |

产出：`<run>/atoms/<序号>.jsonl`（紧凑格式）、`<run>/atomize/atomize_cache.jsonl`、`<run>/atomize/atomize-report.txt`；带 `--full-dir` 时另有完整版目录。账本已完整的批次重跑同一命令即可重建产物，不重新调接口。

门禁：

- `atomize-report.txt` 里失败块为 0。有失败块先按报告里的错误摘要处理，再重跑同一命令。
- 每个序号前缀只对应一个 `doc`；同前缀多 `doc` 时脚本会停止并列出，不写任何原子文件。
- 原子 `id` 全局唯一，每个 `chunk_id` 都能在 `chunks.jsonl` 里找到。
- `atoms/` 的 `.jsonl` 文件数等于本批输入笔记数；每个文件的每行可解析。
- 零产出块逐个核一眼：原文确实没有可拆内容（如图片、流程提示词）才继续，否则改 Prompt 后加 `--force --only <chunk_id>` 重抽该块。

提示词分层、字段约束、账本语义、零产出与修复规则见 [machinanotarum-atomize.md](references/machinanotarum-atomize.md)。

### 阶段 3 校验与定向重抽

```powershell
python "<skill>/scripts/validate_cards.py" "<run>/atoms" `
    --config "<run>/config/validate.toml" `
    --chunks "<run>/chunks/chunks.jsonl" `
    --cache "<run>/atomize/atomize_cache.jsonl" `
    --out-dir "<run>/validation"
```

产出：`retry.jsonl`（按块聚合的重抽清单）、`review.md`（人读清单，含原文对照）、`validate-report.txt`、`validate-result.json`（每条问题都带 `atom_id` 与 `chunk_id`）。

门禁：

- ERROR 必须归零才能交付。
- ERROR 非零时只重跑 `retry.jsonl` 列出的块，走阶段 2 的脚本，不要改原子文件：

```powershell
python "<skill>/scripts/atomize.py" "<run>/chunks/chunks.jsonl" `
    --config "<run>/config/atomize.toml" --out-dir "<run>/atomize" --atoms-dir "<run>/atoms" `
    --retry "<run>/validation/retry.jsonl" --validate-result "<run>/validation/validate-result.json"
```

- 修复完重新跑阶段 3。同一块最多两轮；仍有 ERROR 时默认停止，把 `review.md` 交给用户，不要带着幻觉短句交付。
- 也可以让阶段 2 直接闭环：

```powershell
python "<skill>/scripts/atomize.py" "<run>/chunks/chunks.jsonl" `
    --config "<run>/config/atomize.toml" --out-dir "<run>/atomize" --atoms-dir "<run>/atoms" `
    --validate-cmd 'python "<skill>/scripts/validate_cards.py" "<run>/atoms" --config "<run>/config/validate.toml" --chunks "<run>/chunks/chunks.jsonl" --cache "<run>/atomize/atomize_cache.jsonl" --out-dir "<run>/validation"' `
    --validate-result "<run>/validation/validate-result.json" --max-retry-rounds 2
```

- WARN 逐项处理：W07 短句过短（换更完整的原文句段）、W08 块零产出（确认原文确无内容，否则 `--force --only <chunk_id>` 重抽）、W09 短句被改写（只复制原文）。E07 原文无出处与 E08 引错块属于 ERROR，必须重抽。
- 没有读到任何原子时仍生成报告；所有长块会报 W08，据此核对输入与分块结果。

### 阶段 4 交付

交付时报告这些数字，全部取自各阶段产物，不靠估算：

| 指标 | 来源 |
|---|---|
| 输入笔记数 | 阶段 1 报告 |
| 块数、丢弃块数 | `chunks/chunk-report.txt` |
| 原子数、零产出块数、失败块数、Token 与估算费用 | `atomize/atomize-report.txt` |
| ERROR/WARN 数、干净原子数 | `validation/validate-result.json` |
| 各序号原子文件 | `atoms/*.jsonl` |

同时说明仍存在的风险：term 粒度可能偏粗或偏碎、图片内容按规则忽略、下游聚类与逻辑串联尚未实现（重复项由下游统一处理）。

## 断点续跑

每个阶段都以磁盘产物为准判断是否已完成，不靠对话记忆。

- 阶段 1 重跑会覆盖 `chunks/`，必须在阶段 2 开始前一次跑完。
- 阶段 2 按账本跳过已完成块。块文本变了会自动重跑该块，想整批重来加 `--force`；账本损坏行跳过并在报告里计数。修复模式只碰 `retry.jsonl` 列出的块，其余块不动。
- 阶段 3 是幂等脚本调用，重跑即重算。`atoms/` 每次由账本全量重建，并清掉本批已不存在的序号文件。
- 恢复时先读已有配置和账本，不重建、不覆盖用户修改的提示词。

## 失败处理

| 情况 | 处理 |
|---|---|
| 序号前缀对应多个 doc | 列出冲突文件，请用户重命名后重跑阶段 1 与阶段 2 |
| 缺 `openai` 或 `pydantic` | 提示 `pip install pydantic openai` 后停止，不降级成手工抽取 |
| 密钥环境变量为空 | 提示变量名后停止，不要让用户在配置文件里写明文密钥 |
| 401 / 403 | 密钥无效或没有模型权限，换密钥或换模型后重跑 |
| 429 / 5xx / 超时 | 脚本已按指数退避重试；仍大面积失败就调小 `run.max_concurrency` 再跑 |
| 模型输出过不了 Schema | 脚本会带报错重问两次；仍失败看 `atomize-report.txt` 的失败块，检查是否多输出了 `id`、`chunk_id` 等字段 |
| 账本损坏 | 报告里会给出损坏行数，脚本已跳过；需要时删掉 `atomize/atomize_cache.jsonl` 重跑 |
| 修复轮次用尽仍有 ERROR | 停止，交付 `validation/review.md` 与 `retry.jsonl` |
| 输出目录非空且含非本技能文件 | 与用户确认是覆盖还是换目录，不擅自删除已有产物 |

## 边界

- 原子只含 `term` 与 `text`；不写定义、展开、自测题、GAP、图片说明。
- `text` 必须是本块原文的逐字连续片段，不改写、不压缩、不补字。
- 忽略 `<img>` 与纯图片内容，不猜图里的知识。
- 阶段 2 的原子只由 `atomize.py` 产出，不手工编辑 `atoms/`；要改行为就改配置或 Prompt，改完重跑该批块。
- 不做去重、聚类、逻辑串联，不生成章节或成品笔记。
- 不修改 `scripts/` 下的算法脚本；需要换行为时改配置或提示词。
