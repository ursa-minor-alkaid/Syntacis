---
name: machinanotarum
description: 把已清洗的课程 Markdown/TXT 切成结构块，用脚本并发抽取高密度命题（kind/entity/claim/quote），编译成带锚点的 Markdown 与全局导航索引，并做机械原文校验与定向重抽。当用户要批量处理课件、演讲稿、课堂转写等课程笔记的命题化或校验时使用。只覆盖分块、命题化、校验、编译，不做格式转换、去噪、翻译、聚类、逻辑串联与成品笔记。
---

# machinanotarum 原子化流水线

## 适用范围

输入是已经完成格式转换、去噪、标准化与中文翻译的课程 Markdown 或 TXT。产出是 `<run>/compiled/<序号>.md` 与 `<run>/compiled/_index.md`。每条原子在内部包含 `kind`、`entity`、`claim`、`quote`，交付的 Markdown 只写前三项；`quote` 留在 `atomize/atomize_cache.jsonl`，供校验与溯源。需要完整 JSONL 时加 `--jsonl-dir` 另存。

PPT、PDF、录音转写、噪声清理、翻译、聚类、逻辑串联与成品笔记都不在范围内。用户提出这些需求时，说明本技能不含该阶段并停止。文档内轻去重属于本阶段，跨讲去重与大纲重组交给下游。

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
│   └── validate.toml
├── chunks/                块文件与 chunks.jsonl
├── atomize/               atomize_cache.jsonl 与 atomize-report.txt
├── compiled/              <序号>.md 与 _index.md（主产物）
├── atoms_jsonl/           可选：完整原子 JSONL，仅 --jsonl-dir 时生成
└── validation/            validate-result.json、review.md、retry.jsonl、validate-report.txt
```

默认 `<run>` 是 `<project_root>/ai/machina`，该目录不存在时自动创建。脚本自身仍保留相对当前工作目录的 `ai/machina/chunks`、`ai/machina/atomize`、`ai/machina/compiled`、`ai/machina/validation` 默认值；本技能默认工作目录就是 `<project_root>`，流水线一律显式使用 `<run>` 下的路径。

`compiled/` 是脚本专用目录，不放手工文件。每个输入笔记对应一个 `<序号>.md`；该笔记没有原子时，文件仍会创建，只是只有标题。编译结果长这样：

```markdown
# sit1-适应性免疫应答

## 适应性免疫 / T 淋巴细胞：活化与功能

- [sit1-09.1|mechanism|CD3 复合体] T 细胞受体信号转导依赖与之非共价结合的 CD3 复合体。
- [sit1-09.2|compare|TCR-T,CAR-T]
  | 维度 | TCR-T | CAR-T |
  |---|---|---|
  | 识别对象 | MHC-肽复合物 | 表面抗原 |
```

`short_id` 由 `<序号>-<块号两位>.<原子序号>` 组成，用来回查块与原子顺序。`section_path` 变化时才写 `## 小节`，同节原子连续排列。多行 `claim`（对比表）缩进两格，保留 Markdown 表格。`_index.md` 按讲次与小节汇总原子数、编译字符数与核心实体，供下游跨讲去重和列大纲。

---

## 执行顺序

四个阶段按顺序跑，不跳步、不换序、不并行。前一阶段的门禁不过，不进入下一阶段。

### 阶段 0 预检

先确定路径：用户明确声明 `<notes>` 或 `<run>` 时以用户为准；否则取 `<notes> = <project_root>`、`<run> = <project_root>/ai/machina`。使用默认值时不再向用户确认。

1. 确认 `python --version` 为 3.11 或更高。低于 3.11 读不了 TOML，改用 `.json` 配置或请用户升级。
2. 确认 `pydantic` 与 `openai` 已安装：`python -c "import pydantic, openai"`。缺包时提示 `pip install pydantic openai` 并停止。`atomize.py --init-config` 与 `--dry-run` 不需要 `openai`，其余模式需要。
3. 确认抽取要用的密钥环境变量已设置，默认 `OPENAI_API_KEY`，以 `atomize.toml` 的 `api_key_env` 为准。只检查是否存在，不打印内容。
4. 确认 `<notes>` 存在，且至少有一个 `.md` 或 `.txt` 文件。
5. 检查文件名冲突。讲义序号取文件名第一个 `-` 之前的前缀，一个序号只能对应一个 Markdown 文件。不同子目录的同名文件、大小写差异、空格与连字符互换都可能清洗成同一个 `doc`；发现同序号多来源时先让用户改名，不要合并。
6. 创建 `<run>`（不存在时自动新建）及其下的 `config/`、`chunks/`、`atomize/`、`compiled/`、`validation/` 子目录。
7. 首次运行把 `assets/` 下三份模板复制为 `<run>/config/chunk.toml`、`atomize.toml`、`validate.toml`。恢复运行时沿用已有配置，不覆盖用户改过的提示词与阈值。

### 阶段 1 分块

```powershell
python "<skill>/scripts/chunk_notes.py" "<notes>" --config "<run>/config/chunk.toml" --out "<run>/chunks" --jsonl "<run>/chunks/chunks.jsonl"
```

门禁：

- `chunks.jsonl` 存在，每行可解析，`chunk_id` 全局唯一。
- 每块带 `n_chars`（原始字符数）与 `n_visible_chars`（脱掉 HTML 标签后的可见字符数）。HTML 标签原样留在块文本里，只在计算长度与切句时忽略。
- 每块正文 `text` 是零重叠净正文。上一块末尾的重叠句单独放在 `prev_context`，只用来补全指代。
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

脚本对每个块单独发请求，并发受控，结果写进账本。`id`、`short_id`、`chunk_id`、`doc`、`order`、`section_path`、`source` 由代码写死，模型给的值不收。`prev_context` 以 `<context_only>` 传入，只用来补全主语；`quote` 必须出自 `<extract_target>`。先加 `--limit 5` 试跑，确认 `entity` 够短、`claim` 读起来像人话、`quote` 是逐字原文、对比表合并成一条 `compare` 原子，再全量。

常用参数：

| 参数 | 用途 |
|---|---|
| `--limit N` | 只处理前 N 个未完成块，调 Prompt 用 |
| `--only <chunk_id>` | 只处理指定块，可重复；配合 `--force` 做定点重抽 |
| `--force` | 忽略账本，整批重跑 |
| `--concurrency N` | 覆盖配置里的并发数 |
| `--compiled-dir <dir>` | 锚点 Markdown 输出目录，默认 `ai/machina/compiled` |
| `--jsonl-dir <dir>` | 额外写出完整 JSONL，含 quote 与溯源字段 |
| `--no-dedup` | 关闭文档内轻去重，调试用 |
| `--dry-run` | 只打印待处理块数、序号文件与配置摘要，不调接口 |

产出是 `<run>/compiled/<序号>.md`、`<run>/compiled/_index.md`、`<run>/atomize/atomize_cache.jsonl` 与 `<run>/atomize/atomize-report.txt`。账本完整的批次重跑同一条命令即可重建产物，不会重新调接口。

门禁：

- `atomize-report.txt` 的失败块为 0。有失败块先按报告里的错误摘要处理，再重跑同一条命令。
- 每个序号前缀只对应一个 `doc`。同前缀多 `doc` 时脚本会停下并列出冲突，不写任何产物。
- 原子 `id` 全局唯一，每个 `chunk_id` 都能在 `chunks.jsonl` 里找到。
- `compiled/` 的 `.md` 数量等于输入笔记数加 1（`_index.md`）；每个文件可读，且不含 `quote`。
- 零产出块逐个看一遍。原文确实没有可拆内容（图片、流程提示词）才继续；否则改 Prompt，用 `--force --only <chunk_id>` 重抽该块。
- 报告里的压缩比按 `compiled_chars / source_visible_chars` 计算。数值接近 1 或更高时，先看 `claim` 是不是还在整句抄原文。

提示词分层、字段约束、账本语义、零产出与修复规则见 [machinanotarum-atomize.md](references/machinanotarum-atomize.md)。

### 阶段 3 校验与定向重抽

```powershell
python "<skill>/scripts/validate_cards.py" "<run>/atomize/atomize_cache.jsonl" `
    --config "<run>/config/validate.toml" `
    --chunks "<run>/chunks/chunks.jsonl" `
    --out-dir "<run>/validation"
```

校验脚本直接读账本，展开 `status == "ok"` 的原子，并带上 `status == "empty"` 的零产出原因。也可以指向完整 JSONL 目录。

产出四个文件：`retry.jsonl` 是按块聚合的重抽清单，`review.md` 给人看并附原文对照，`validate-report.txt` 是汇总，`validate-result.json` 里每条问题都带 `atom_id` 与 `chunk_id`。

门禁：

- ERROR 必须归零。`E09` 跨区误抽、`E10` 空壳死词、`E11` 实体或数值无出处都属于 ERROR。
- ERROR 非零时只重跑 `retry.jsonl` 列出的块，走阶段 2 的脚本，不要手改 Markdown：

```powershell
python "<skill>/scripts/atomize.py" "<run>/chunks/chunks.jsonl" `
    --config "<run>/config/atomize.toml" --out-dir "<run>/atomize" --compiled-dir "<run>/compiled" `
    --retry "<run>/validation/retry.jsonl" --validate-result "<run>/validation/validate-result.json"
```

- 修完重跑阶段 3。同一块最多两轮；仍有 ERROR 时停下来，把 `review.md` 交给用户，不要带着幻觉命题交付。
- 也可以让阶段 2 自动修到归零：

```powershell
python "<skill>/scripts/atomize.py" "<run>/chunks/chunks.jsonl" `
    --config "<run>/config/atomize.toml" --out-dir "<run>/atomize" --compiled-dir "<run>/compiled" `
    --validate-cmd 'python "<skill>/scripts/validate_cards.py" "<run>/atomize/atomize_cache.jsonl" --config "<run>/config/validate.toml" --chunks "<run>/chunks/chunks.jsonl" --out-dir "<run>/validation"' `
    --validate-result "<run>/validation/validate-result.json" --max-retry-rounds 2
```

- WARN 逐项处理。W07 证据片段过短，换更完整的原文句段；W08 块零产出，确认原文确无内容，否则 `--force --only <chunk_id>` 重抽；W09 证据被改写，只复制原文；W10 对比表疑似碎裂，改成一条 `compare` 原子。
- 一条原子都没读到时仍会生成报告，所有长块会报 W08，据此核对输入与分块结果。

### 阶段 4 交付

交付时报告下面这些数字，全部取自各阶段产物，不靠估算：

| 指标 | 来源 |
|---|---|
| 输入笔记数 | 阶段 1 报告 |
| 块数、丢弃块数、目录表块数 | `chunks/chunk-report.txt` |
| 原子数、去重条数、零产出块数、失败块数、Token 与估算费用 | `atomize/atomize-report.txt` |
| 压缩比、编译后字符数 | `atomize/atomize-report.txt` |
| ERROR/WARN 数、干净原子数 | `validation/validate-result.json` |
| 各序号 Markdown 与索引 | `compiled/*.md` |

还要说清遗留风险：`entity` 粒度可能偏粗或偏碎，图片内容按规则忽略，文档内去重可能误合并措辞相近的命题，跨讲聚类与逻辑串联尚未实现。

---

## 断点续跑

每个阶段都看磁盘产物判断是否完成，不靠对话记忆。

阶段 1 重跑会覆盖 `chunks/`，必须在阶段 2 开始前一次跑完。阶段 2 按账本跳过已完成块；块指纹由 `text`、`prev_context`、`table_role` 共同计算，任一项变化都会重跑该块，整批重来加 `--force`，账本损坏行跳过并在报告里计数，修复模式只碰 `retry.jsonl` 列出的块。阶段 3 是幂等脚本调用，重跑即重算；`compiled/` 每次由账本全量重建，本批不存在的序号文件会被清掉，`_index.md` 同步重建。恢复时先读已有配置和账本，不重建配置，也不覆盖用户改过的提示词。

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
| E09 跨区误抽 | 该条 `quote` 来自 `prev_context`。删除原子，或从本块正文重新取证 |
| E10 空壳死词 | 删除，或把 `entity` 与 `claim` 合并成有谓语的完整断言 |
| E11 实体或数值无出处 | 把分子名、标志物、药物名、百分比、剂量、年份改回原文写法；原文没有就删 |
| 修复轮次用尽仍有 ERROR | 停止，交付 `validation/review.md` 与 `retry.jsonl` |
| `<run>`（默认 `<project_root>/ai/machina`）非空且含非本技能文件 | 与用户确认覆盖还是换目录，不擅自删除已有产物 |

## 边界

原子只写 `kind`、`entity`、`claim`、`quote` 四项，不写定义展开、自测题、GAP 或图片说明。`claim` 可以压缩口语、合并碎句，术语、数值、条件与例外必须留住；分子名、标志物、药物名、百分比、剂量与年份不得改动或捏造。`quote` 必须是本块正文的逐字连续片段，只用于机械校验，不进入交付 Markdown。`<img>` 与纯图片内容忽略，不猜图里的知识。原子只由 `atomize.py` 产出，不手工改 `compiled/`；要换行为就改配置或 Prompt，改完重跑该批块。跨讲去重、聚类、逻辑串联与成品笔记不在本技能范围内。`scripts/` 下的算法脚本不改；需要换行为时改配置或提示词。
