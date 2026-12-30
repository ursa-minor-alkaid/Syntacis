---
name: "NovumVolume"
description: "向已有笔记框架或雏形中补充内容的技能：把新笔记按内容归入已有母笔记（add，支持无损与去重两种模式），为笔记中的图片批量生成描述并写回（depict），为笔记或一段文段自动检索高质量图片并在合适位置插入配图（illustrate，每点两张，插入后经 TexturaNexus imgformat 规范化），或识别笔记中略写、缩写、一笔带过的内容与残缺公式，联网搜索后补充完善并用淡粉色 `<mark>` 高亮（enrich）。用户要求向已有笔记中添加、合并内容，为笔记图片补写描述，为笔记自动检索并插入配图，或补充完善笔记、展开缩写与概念时使用；不负责原始提取、OCR 去噪、标准化、目录整理与导出。"
---

# 已有笔记增补助手

这个技能负责在已有笔记框架、雏形和整理稿上继续增加内容。它不重建笔记，也不改变既有内容的所有权：`add` 把新笔记归入已有母笔记，`depict` 只给图片补描述，`illustrate` 只检索并插入配图图片行，`enrich` 只插入补充内容并高亮，原有内容一律不改。

## 路径默认值

| 占位 | 含义 |
|---|---|
| `<project_root>` | 当前 IDE 打开的文件夹（项目根目录）；优先读取常见 Agent/AI IDE 注入的工作区变量，取不到时用当前工作目录；不要按技能目录的位置推导 |
| `<skill_root>` | 本技能的安装目录，即包含本 `SKILL.md` 的 `NovumVolume` 目录 |
| `<plugin_root>` | 插件安装根目录，即同时包含 `plugin.json` 与 `skills/` 的目录；由 `<skill_root>` 上溯两级定位 |
| `<run>` | 本技能的运行目录，默认 `<project_root>/ai/NovumVolume`；用户明确声明时以用户为准 |

除非用户明确声明别的路径，否则直接使用上述默认值，不要因缺省而询问。`<run>` 不存在时自动创建。由本技能生成的 TOML 放在 `<run>/depict.toml`；后续调用不传 `--config` 时会自动读取该文件，文件不存在才使用内建默认值。已存在的配置按覆盖写入规则覆盖。

`<project_root>` 的识别顺序为：`AI_PROJECT_ROOT`、`CODEBUDDY_PROJECT_DIR`、`CLAUDE_PROJECT_DIR`、`CURSOR_CWD`、`GEMINI_PROJECT_DIR`、`VSCODE_CWD`、`IDEA_INITIAL_DIRECTORY`、`OPENCODE_PROJECT_DIR`、`QWEN_PROJECT_DIR`、`TRAE_PROJECT_DIR`、`TRAESOLO_WORKSPACE`、`PI_WORKSPACE_DIR`、`PI_PROJECT_DIR`、`WORKSPACE_FOLDER_PATHS`，最后回退当前工作目录。`WORKSPACE_FOLDER_PATHS` 有多个路径时取第一个。

## 触发条件/使用场景

当用户需要：

- 把新的笔记（子笔记）合并到已有整理稿（母笔记）中
- 向已有笔记框架、雏形或分类体系中补充内容
- 为笔记中的图片批量添加描述、配文或讲解文字
- 对已有笔记中的图片补写说明，同时不改动正文其他内容
- 识别笔记中略写、缩写、一笔带过的概念，联网搜索后补充完善
- 把 OCR 产生的残缺或乱码公式转写为规范 LaTeX
- 为笔记或一段文段自动检索并插入配图

---

## 功能与引用指引

本 Skill 包含四个核心功能模块，分别定义在 `references/` 目录下的独立文件中。请根据用户的具体需求，查阅对应文件并按其规范执行。

- `references/NovumVolume-add.md`：向已有笔记中添加内容（add）
- `references/NovumVolume-depict.md`：图片描述（depict）
- `references/NovumVolume-enrich.md`：笔记补充完善（enrich）
- `references/NovumVolume-illustrate.md`：自动配图（illustrate）

### 1. 向已有笔记中添加内容（add）

适用于：用户要求将新的笔记（子笔记）合并到已有整理好的笔记（母笔记）中。提供两种模式：无损add 将子笔记全部归入母笔记、母/子内容零删改；去重add 先通读母笔记、剔除子笔记中与其重复的部分，生成合并计划经用户确认后再执行。用户只要求 add 而未指定模式时，必须先询问使用哪种模式，不得自行选择。

请查阅 `references/NovumVolume-add.md`，其中详细定义了：

- 模式选择规则（未说明无损add / 去重add 时先询问用户）
- 两种模式通用的母笔记与子笔记归类规则（按内容匹配到对应母笔记，可归入多个母笔记）
- 无损add 的执行要求（复制子笔记全部内容并根据母笔记格式调整）
- 去重add 的两阶段流程（按 `<plugin_root>/shared/twophase/twophase.md`：阶段一生成合并计划并汇报，不修改任何文件；阶段二用户确认后才执行）与重复判定标准（以语义为准）
- 用户汇报义务（操作完成后需向用户详细说明修改内容，去重add 另需说明剔除的重复内容）

### 2. 图片描述（depict）

适用于：用户要求为笔记中的图片批量添加描述，例如“提取出的课件图片没有配文，给每张图补上讲解”。

请查阅 `references/NovumVolume-depict.md`，其中详细定义了：

- 描述脚本（`scripts/depict_images.py`：扫描 `<img src>` 与 `![alt](src)` 两种语法，批量调用 OpenAI 兼容视觉接口生成 2~3 句描述，写回图片行紧下方；只插入描述，不改动既有内容；默认用浅绿底 `<mark>` 包裹，公式定界统一为 `$...$`）
- TOML 配置（`--init-config "<run>/depict.toml"` 生成或覆盖模板，见 `assets/depict.example.toml`；`[api]` base_url 与密钥环境变量、`[model]` 视觉模型、`[prompt]` system 系统提示词可直接修改、`[run]` 并发与上下文片段、`[output]` 账本/报告目录）
- 建议流程（先 `--dry-run` 核对扫描结果，再 `--limit 2` 试跑检查质量，最后全量；密钥只读环境变量不落盘）
- 去重与上下文（按图片内容哈希去重，同图只调一次 API；随图发送最近标题链与前后文片段）
- 幂等与账本（jsonl 账本断点续跑；重跑跳过已写描述；图片或提示词变更时原位替换；人工修改保护；原子写回、保留 BOM 与换行风格）
- 失败处理（API 失败、图片缺失、超大文件如实上报，不得编造描述）与退出码

调用脚本时使用 `<skill_root>` 的绝对路径，并在目标项目根目录执行，以保持 `[output] dir` 的既有相对路径语义：

```bash
python "<skill_root>/scripts/depict_images.py" --init-config "<project_root>/ai/NovumVolume/depict.toml"
python "<skill_root>/scripts/depict_images.py" <笔记.md 或目录> [更多...]
python "<skill_root>/scripts/depict_images.py" <笔记.md 或目录> --dry-run
```

### 3. 笔记补充完善（enrich）

适用于：用户要求对指定笔记做补充完善，例如“这份笔记里缩写和概念都没展开，帮我补全”。只增加内容，不删改原有文字。

请查阅 `references/NovumVolume-enrich.md`，其中详细定义了：

- 略写部分的六类识别标准（缩写/简写、一笔带过的概念、省略的内容、上下文指代、残缺或乱码公式、黄色高亮部分）
- 处理流程（先通读并形成补充清单，再按来源分流：术语、概念、人物联网检索，上下文指代用本篇内容，公式结合上下文推断并必要时联网确认；补充内容 1~3 句，紧跟原处自然衔接）
- 淡粉色高亮规范（新增内容一律用 `<mark style="background-color: lightpink;">` 包裹，原有内容不包裹；已有 `<mark>` 标记的内容不重复补充）
- 公式的 LaTeX 转写规范（行内 `$...$`、独立成行的 `$$...$$`；转写结果紧跟原公式并用淡粉色 `<mark>` 包裹，原公式保留原样；无法推断原意的不强行转写）
- 规模判定与分块处理（按正文体量估算，约 6000 至 7000 字/词为一个分割单位；超过时按章节边界切分并引用 `<plugin_root>/shared/fileops/divide&conquer.md`，全部窗口并行派出子智能体、失败重派与降级、派发前备齐跨窗追踪表、全部返回后归并并按窗口顺序拼装写回，均按共享规范执行）
- 修改与保存规范（在原文件上直接补充，不另存新文件；覆盖写入按 `<plugin_root>/shared/fileops/fileops.md`，不创建备份；不得删除或修改任何原有内容，含错别字）
- 注意事项（搜索优先权威来源，不确定的内容宁可不补或加“据网络资料”限定语；避免过度补充；完成后汇报补充内容、信息来源与未能补充的部分；全篇无明显略写时如实反馈）

### 4. 自动配图（illustrate）

适用于：用户要求为指定笔记或一段文段自动检索并插入配图，例如“这份笔记太抽象了，帮我在合适的地方配几张图”。只插入图片行，不改动原有文字。

请查阅 `references/NovumVolume-illustrate.md`，其中详细定义了：

- 输入与配图点判定（支持多个 Markdown 文件或单段文段；文段先原样写入 `<run>/illustrate/` 下临时 Markdown 再处理；按抽象概念、流程与结构、对比、公式或数据、纯文字长段五类判据挑选最需要配图的位置，全篇无明显需要时如实反馈不硬塞）
- 检索脚本（`scripts/illustrate_images.py`：从 Wikimedia Commons 与 Openverse 检索，做格式、最小宽度、AI 生成关键词与 URL 去重硬过滤后下载；产物 `candidates.json` 与 `images/`；脚本只做检索+硬过滤+下载+元数据落盘，语义与观感筛选由 agent 用 Read 读图完成）
- 读图筛选与每点两张（逐张打开候选图判断是否切题、清晰、非明显 AI 生成、非低清、图中文字仅中文或英文；每个配图点最终插入两张，多余图由用户自行删除，不足两张或不插入时如实汇报）
- 插入规则（只插入 `<img src="相对路径" title="来源：站点 · 作者">` 图片行，上下各留空行；位置取小节首段之后或小节末尾；不写图注；不使用 `lightpink` 与 `#e6f4ea`）
- 两阶段与单阶段判定（多文件或体量超过约 7000 字/词时按 `<plugin_root>/shared/twophase/twophase.md` 执行，阶段一只出方案不下载不写文件；单文件且不超阈值时单阶段直接执行）
- imgformat 联动、幂等账本（`<run>/illustrate/ledger.jsonl`）与失败如实上报（不插入占位、不编造图片）

调用脚本时使用 `<skill_root>` 的绝对路径，并在目标项目根目录执行：

```bash
python "<skill_root>/scripts/illustrate_images.py" "<检索词1>" "<检索词2>" --out "<run>/illustrate/<笔记名-时间戳>" --dry-run
python "<skill_root>/scripts/illustrate_images.py" "<检索词1>" "<检索词2>" --out "<run>/illustrate/<笔记名-时间戳>" --per-point 8 --min-width 800 --source all
```

---

## 关键约束

<important>

- add 未指定无损add 或去重add 时必须先询问，不得自行选择模式后直接执行。
- 写入规则按 `<plugin_root>/shared/fileops/fileops.md`：目标已存在时覆盖写入，不提供另存副本分支，不创建备份。
- 仅 `enrich` 在正文体量超过约 7000 字/词时调用 `<plugin_root>/shared/fileops/divide&conquer.md` 分块处理，由主 agent 用 LLM 判断切分，不调用脚本、不从章节内部截断；`add`、`depict` 与 `illustrate` 不调用分块处理逻辑。
- 无损add 不因内容重复而省略；去重add 只省略不复制，不得删除子笔记源文件内容。
- 去重add 按 `<plugin_root>/shared/twophase/twophase.md` 执行两阶段流程：阶段一只生成合并计划，不创建、不修改任何文件；只有用户确认后才执行。无损add、depict 与 enrich 不走两阶段流程，也不读取该规范；illustrate 按下方规则在多文件或超体量时走两阶段流程。
- 不得删改母笔记原有内容，也不得删改子笔记源文件；只允许按母笔记格式调整新增内容的格式与位置。
- 无合适母笔记的内容不得擅自写入，必须向用户列出未归类部分、原因与建议分类。
- depict 只插入图片描述或原位替换本脚本先前生成的描述；不得改动标题、正文、图注和其他既有内容。
- depict 不逐张手工编造描述。API 失败、图片缺失或文件超大时如实上报，不得声称已完成。
- 密钥只从环境变量读取，不写入 TOML 或笔记。
- enrich 只做补充：原有内容零改动（含错别字），只允许插入 `<mark style="background-color: lightpink;">` 包裹的新增内容；在原文件上直接补充，不另存新文件，不创建备份。
- enrich 的补充内容按共享 `divide&conquer` 规范分窗并行处理时，追踪表在派发前备齐并供全部窗口共用；跨窗重复的补充在汇总时去掉，术语与写法保持一致；拼装前不改写原文件，全部窗口返回并归并后一次性覆盖写回。
- enrich 的新增内容必须携带 `style="background-color: lightpink;"`，渲染为淡粉色；已有 `<mark>` 标记的内容不重复包裹。
- 淡粉色 `lightpink` 是插件新增内容的统一标记，由 `enrich` 使用；浅绿 `#e6f4ea` 只属于 `depict`。两者不得混用，各自以对应 reference 为准。
- enrich 不强行补充：常见常识与显而易见的内容不补；搜索不可靠的内容宁可不补，或使用“据网络资料”等限定语；全篇无明显略写时如实反馈。
- enrich 只处理用户指定的文件；完成后须汇报补充了哪些部分、信息来源、未能补充的部分及原因。
- illustrate 在文件数多于一个，或正文体量超过约 7000 字/词时按 `<plugin_root>/shared/twophase/twophase.md` 走两阶段流程：阶段一只输出配图点、检索词与预计插入位置方案并暂停，不下载、不创建、不修改任何文件；单文件且不超阈值时单阶段直接执行。
- illustrate 只插入图片行，不删改任何原有文字；图片行上下各留空行，位置取小节首段之后或小节末尾；不写图注（图注归 depict），不使用 `lightpink` 与 `#e6f4ea`；来源与作者写进 `<img>` 的 `title`（`title="来源：站点 · 作者"`）。
- illustrate 入选图必须由 agent 用 Read 读图筛选，每个配图点插入两张合格图，多余候选由用户自行删除；网络不可用、无合格候选或下载失败时如实上报，不插入占位、不编造图片。
- illustrate 插入后必须对每份改动笔记调用 TexturaNexus 的 `imgformat` 完成归档与宽度计算并保留 `title`；既有图片序号与文件名可能被联动重命名，须在汇报中列出。

</important>

---

## 与其他技能的分工

- 原始笔记的 OCR 去噪、规范化整理、内容提取和 PDF/Word 导出由 `OrdiNotarum` 负责。
- 文件夹结构、文件聚类、图片引用归档与宽高格式化由 `TexturaNexus` 负责；`imgformat` 只处理引用和文件，不生成图片内容描述。`illustrate` 插入图片行后由 `TexturaNexus` 的 `imgformat` 归档图片到 `assets/images/{笔记序号}-figs/`、计算显示宽度并改写引用（保留 `title`）。
- 本技能只做“在已有笔记上增补”：`add` 负责内容归入，`depict` 负责图片描述，`illustrate` 负责检索并插入配图图片行，`enrich` 负责补充完善略写内容，不重建或重排整篇笔记，也不调整笔记的逻辑与结构；`enrich` 只补略写与缩写、不改结构。

---

## 文字输出风格全局约束

**修改或写入新内容**时（不写入和修改时，要求遵循各个功能模块的规范），要求：

<important>

- 禁止使用以下句式或类似的句式：
  - `一句话/一句话总结`
  - `先说结论`
  - `不是……而是`
- 禁止过度口语化，禁止反复累赘
- 减少第二人称（如“你”、“你的”、“你的”等）的使用
- 用语清晰，非必要不使用比喻
- 非必要不使用破折号 `——`，需要使用破折号的地方考虑能否使用别的符号代替
- 不是引用的部分不要使用引用代码块 `>`

</important>
