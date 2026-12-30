---
name: "TexturaNexus"
description: "项目结构整理与内容处理技能，基于 PARA 思想（Area → Projects → files/docs）：确认 Area / Project 归属、评估领域分类是否合理、按标准结构初始化文件夹（structure）、对附属项目与散落文件聚类分类（organize）、对单个笔记内的图片与 svg 引用做归档、重命名、按版面占比或像素尺寸设定宽度与 `<img>` 统一（imgformat）、初始化文件追踪并记录文件变动（filefollow，仅 Word、PDF、Markdown、HTML 文件）；用户要求整理文件夹结构、检查或初始化项目结构、规划文件归属、整理笔记中的图片与 svg 引用，或初始化文件追踪、查询文件位置与变动记录时使用该技能"
---

# 项目结构整理助手

这个技能负责目录层面的结构与归属规划：判断文件夹在 Area / Project 层级中的位置，按标准结构建立文件夹，规划散落文件的去向。还负责单个笔记内图片与 svg 引用的整理：把本地图片归档到笔记所在目录的 `assets`，按出现顺序重命名，并按图片在原始页面上的版面占比（有 `layout.json` 时）或像素尺寸设定显示宽度，把引用统一为 `<img>` 写法；只改动图片引用，不删除文件。另外负责文件追踪：初始化 `AGENTS.md` 与 `ai/memo-file_track`，在每次文件操作前后比对并更新文件树，记录 Word、PDF、Markdown、HTML 文件的变动，供查询时汇报。

## 触发条件/使用场景

当用户需要：

- 要求整理某个文件夹的结构
- 要求检查、初始化项目文件夹结构
- 要求确认某个文件夹是 Area 主要文件夹还是 Project 附属文件夹
- 要求评估某个领域（Area）的划分是否合理
- 要求对附属项目、散落文件做聚类、分类、整理
- 要求规划某个文件夹下文件的归类去向
- 要求整理某个笔记中的图片链接，把图片归档到 `assets` 并统一为 `<img>` 写法
- 要求把笔记内粘贴的图片与 svg 链接统一为 `<img>` 写法
- 要求初始化文件追踪、创建 `AGENTS.md` 或 `ai/memo-file_track`
- 要求查询文件位置、状态或变动记录

---

## 功能与引用指引

本 Skill 的功能定义在 `references/` 目录下的独立文件中。请根据用户的具体需求，查阅对应文件并按其规范执行：

- `references/TexturaNexus-organize.md`：结构检查与初始化（structure）、内容聚类整理（organize）
- `references/TexturaNexus-filefollow.md`：文件追踪（filefollow）
- `references/TexturaNexus-imgformat.md`：图片格式化（imgformat）

### 1. 结构检查与初始化（structure）

适用于：用户要求确认文件夹的 Area / Project 归属、评估领域分类，或要求按标准结构初始化项目结构。

请查阅 `references/TexturaNexus-organize.md`，其中详细定义了：

- 项目组织方法论（PARA 思想：Area → Projects → files/docs；Area 大小划分原则；标准 Area / Project 目录结构）
- Area 与 Project 归属的确认方式（递归扫描，非 markdown 文件只记录文件名；必要时读取文件开头辅助判断）
- 领域分类评估（不合理时只给建议，不做任何修改）
- 两阶段流程（按 `<plugin_root>/shared/twophase/twophase.md`）：阶段一按标准结构直接新建文件夹，不移动任何文件；文件移动仅在用户确认后执行
- 归类意见与结构树方案的输出要求

### 2. 内容聚类整理（organize）

适用于：用户要求对主要项目下的附属项目、散落文件做聚类、分类、整理。

请查阅 `references/TexturaNexus-organize.md`，其中详细定义了：

- 扫描范围与文件内容判定流程（能根据文件名判断的尽量不读取文件）
- 整理方案的三大原则（逻辑归属、聚类、合理的文件夹嵌套）
- 目标结构树与文件移动对照表的输出要求
- 归类不确定文件的单独列出与说明
- 两阶段流程（按 `<plugin_root>/shared/twophase/twophase.md`）：阶段一只分析与出方案，文件移动仅在用户确认后执行

### 3. 文件追踪（filefollow）

适用于：用户要求初始化文件追踪、创建 `AGENTS.md` 与 `ai/memo-file_track`，或查询文件位置、状态与变动记录。

请查阅 `references/TexturaNexus-filefollow.md`，其中详细定义了：

- 初始化：在项目根创建 `ai/`、`AGENTS.md`、`ai/memo-file_track`；已有内容不覆盖，向已有 `AGENTS.md` 追加规则段须经确认
- 追踪范围仅限 Word、PDF、Markdown、HTML 文件，扩展名不区分大小写；其他类型不记录、不比较，也不出现在文件树中
- `AGENTS.md` 中的追踪规则：操作前读取 memo 文件树并与实际文件比对，差异补记入表；操作后追加操作记录，并用新文件树覆盖旧文件树
- 记录表固定表头与各字段写法，覆盖新建、修改、移动、重命名、补记
- 删除文件：删除成功后移除该文件相关的全部表格行，包括移动、重命名前后的旧记录；不新增删除行，删除失败时保留原行
- 文件树格式、扫描范围与默认排除项
- 查询汇报：只读 memo，先查文件树确认当前状态，再查记录表最后一行；两处冲突时如实说明
- 安全约束：只创建必要文件、只记录真实操作、汇报只读、不依赖 `AGENTS.md` 一定被读取

### 4. 图片格式化（imgformat）

适用于：用户要求整理单个笔记文件内的图片与 svg 引用，把图片归档到笔记所在目录的 `assets`，按出现顺序重命名，按版面占比或像素尺寸计算显示宽度，并把引用统一为 `<img>` 写法。

请查阅 `references/TexturaNexus-imgformat.md`，其中详细定义了：

- 适用范围：仅用户指定的单个 Markdown 笔记；代码块、行内代码与 frontmatter 内的引用不处理
- 目录与命名：`assets/images/{笔记序号}-figs`、`assets/svgs/{笔记序号}-svgs`；序号按出现顺序连续，svg 与非 svg 统一编号
- 直接执行：文件确定后立即读取尺寸、移动、重命名与改写，不进入两阶段确认流程
- 宽度计算：`scripts/img_size.py` 两种依据——图片同目录有 `layout.json` 时按「原版面占比 × 650 × 1.25」还原相对大小（下限 250px），否则按像素尺寸计算；统一上限 650px（A4 版心宽），长图受约 1000px 高度约束，宽度下限 240px
- 脚本调用：在技能根目录、移动前对原始路径执行 `python scripts/img_size.py <路径...>`，按 JSON 中的 `display_width` 改写；脚本不可用或解析失败时回退 400px
- 引用模板：`<img src="相对引用路径" width = {显示宽度}px>`，`width = ...px` 的空格写法逐字保留；原标签含 `title` 时保留 `title` 属性，置于 `width` 之后，内容原样保留
- 零改动范围：只替换图片引用，不动缩进、列表符号、表格结构与其他正文
- 异常处理：文件缺失、远程链接、data URI、同名冲突、不属于该笔记的图片分别如何处理与汇报
- 与 filefollow 的联动：笔记 Markdown 改写后追加 `修改` 记录；图片与 svg 不属于追踪范围

---

## 关键约束

<important>

- 允许的操作：新建文件夹、移动文件；imgformat 按用户指令移动、重命名笔记引用的图片与 svg，并改写对应的图片引用行；filefollow 初始化时新建 `AGENTS.md` 与 `ai/memo-file_track`，并在已初始化项目中追加记录、更新文件树；用户明确要求删除某个文件时，可以删除该文件，并由 filefollow 在成功后清理其全部记录。除此之外不删除文件，不改写任何业务文件的内容
- filefollow 初始化只创建 `ai/` 文件夹、`AGENTS.md`、`ai/memo-file_track`；不覆盖、不删除已有内容；向已有 `AGENTS.md` 追加规则段须经用户确认
- filefollow 只追踪 Word、PDF、Markdown、HTML 文件，扩展名不区分大小写；其他类型不记录、不比较、不出现在文件树中
- filefollow 只记录实际发生的文件操作与操作前比对发现的差异，不补写、不推测；仅新建文件夹不记录
- filefollow 的查询汇报只读 `ai/memo-file_track`，不修改文件；文件树与记录表冲突时如实说明
- 用户明确要求删除文件且删除成功后，filefollow 移除该文件相关的全部表格行，不保留删除记录；删除失败时保留原行
- filefollow 不主动删除业务文件，只清理 memo 记录；业务文件的删除由用户明确请求触发
- 项目已初始化 filefollow 时，本技能对 Word、PDF、Markdown、HTML 文件执行移动、重命名、内容修改或新建后，须按 memo 规则追加记录并更新文件树；其他类型不记录
- `AGENTS.md` 是跨工具约定，不能保证所有 agent 软件读取；本技能在已初始化项目中主动执行记录，不完全依赖该文件被读取
- 不重命名文件和文件夹；imgformat 对图片与 svg 的重命名按规范直接执行，不受此条限制
- `structure` 与 `organize` 按 `<plugin_root>/shared/twophase/twophase.md` 执行两阶段流程：标准结构文件夹在阶段一直接新建，无需等待确认（属阶段一例外）；文件移动必须经用户明确确认后执行，确认前不得移动任何文件；imgformat 的图片移动与重命名在用户指定笔记文件后直接执行，无需逐项确认，也不读取该规范
- imgformat 只处理用户指定的单个 Markdown 笔记及其本地图片引用；不处理代码块、行内代码、frontmatter 内的引用，不扩展扫描范围
- imgformat 只改写图片引用行并移动、重命名图片与 svg；不删除文件，不改写正文、标题、列表、表格结构与格式
- imgformat 的显示宽度必须来自 `scripts/img_size.py` 的输出，不得固定为 400px，也不得目测；脚本缺失或解析失败时回退 400px 并汇报
- imgformat 遇到引用文件缺失、同名冲突、路径无法确定时停止该条并反馈，不覆盖、不猜测、不创建占位文件
- imgformat 处理完成后，若项目已初始化 filefollow，为被改写的 Markdown 文件追加 `修改` 记录并更新文件树；图片与 svg 不记录、不出现在文件树
- structure 自动新建的范围仅限于标准结构所要求的文件夹；超出标准结构的调整（拆分、合并、新建其他文件夹）须先出方案并经用户确认；filefollow 的初始化范围仅限于 `ai/`、`AGENTS.md`、`ai/memo-file_track`
- Area 领域分类的评估结论与调整建议仅供参考，不得据此执行拆分、合并、改名等实际改动
- 目标位置已存在同名文件时，暂停并向用户反馈，不得擅自覆盖或改名

</important>

---

## 与其他技能的分工

本技能处理目录结构、文件位置、单个笔记内的图片与 svg 引用整理，以及文件追踪记录的维护。笔记的初始化整理、规范化与内容提取、导出等操作由 `OrdiNotarum` 负责；向已有笔记中合并内容与为图片生成内容描述由 `NovumVolume` 负责；文献速读、精读、protocol、预习资料由 `resenote-organizer` 负责。`OrdiNotarum-standardize` 只调整顺序和结构，不删内容；imgformat 只整理图片引用与对应文件，不改写正文，也不做图片内容的编辑、压缩与格式转换。filefollow 只维护追踪记录与文件树，不移动、不删除、不改写业务文件；实际文件操作完成后按 filefollow 规则记录。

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
