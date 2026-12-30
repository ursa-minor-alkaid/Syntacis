# Changelog

## [2.7.0] - 2026-12-30

### Added

- NovumVolume 新增 `illustrate` 模块（`references/NovumVolume-illustrate.md` 与 `SKILL.md`）：按内容自动检索并插入配图，每点两张，经 `imgformat` 统一格式；新增检索脚本 `scripts/illustrate_images.py`，调用 Wikimedia Commons API 与 Openverse API，仅标准库、无需密钥，带硬过滤与下载，产物为 `candidates.json` 与 `images/`；工作流与总览 SVG 新增对应节点。

### Changed

- 文档同步，补齐 2.5.0 之后滞后的概览与说明：`shared/overview/overview.md` 的定位、`OrdiNotarum` 模块列与 Phase 1 登记音视频下载与转写模块（`media`）；`docs/ROADMAP.md` 的当前状态补入 `media`、`scripts/package.py` 与 `.github/workflows/release.yml` 发布链路和 MITNC-1.0 协议；三份 README 的目录树移除已不再入库的 `AGENTS.md`、补入 `LICENSE`、去掉指向本地维护文档的链接，工作流说明补入 `media`；`docs/接口配置.md` 的无需密钥脚本说明补入 `fetch_media.py`。
- OrdiNotarum 子模块的 `README.md` 把 MinerU 配置教程的指针从已合并的 `docs/mineru-接口配置教程.md` 改为 `docs/接口配置.md`，并更新徽章日期。
- `imgformat` 统一格式时保留 `title` 属性（来源记录），其余属性仍剥离；`shared/twophase/twophase.md` 的使用者清单与 `local/scripts/check_release.py` 的登记加入 `illustrate`。
- 插件版本升至 2.7.0，三份 README 的版本徽章与 `docs/ROADMAP.md` 同步更新。

### Fixed

- 工作流 SVG 的 `illustrate` 节点改为与其它可选节点一致的虚线胶囊样式，位于「删图」正下方，面板高度与 viewBox 恢复原布局；三份 README 与 `shared/overview/overview.md` 的虚线可选节点列表同步补入 `illustrate`。
- CHANGELOG 中 2.2.0、2.3.0、2.3.1、2.5.0 与 2.5.1 的发布日期与发布提交对齐（分别为 2026-12-17 与 2026-12-18）。

## [2.6.2] - 2026-12-26

### Changed

- 插件版本升至 2.6.2，三份 README 的版本徽章与 `docs/ROADMAP.md` 同步更新。
- 共享分块规范 `shared/fileops/divide&conquer.md` 由逐窗串行调度子智能体改为并行派发与统一汇总：子智能体可用时全部窗口在同一条回复内一次派出，每个窗口一个子智能体，不设每波数量上限，环境限制并发数或一轮容纳不下时按窗口顺序分波；跨窗追踪表、约定表与全局大纲改为派发前一次性备齐并供全部窗口共用，前窗尾部片段由主 agent 从原文摘取后随任务传入；失败的窗口在本波返回后合并成一波重派一次，仍失败才由主 agent 接管；全部返回后先核对回执、归并跨窗差异，再按窗口顺序拼装写回。同步更新 `OrdiNotarum-wash.md`、`OrdiNotarum-standardize.md`（子模块；子智能体改为返回按目标板块分段的片段，不再并发写入目标文件）、`NovumVolume-enrich.md`、`RationisVolume-readable.md`、`OrdiNotarum`、`NovumVolume` 与 `RationisVolume` 的 `SKILL.md` 以及 OrdiNotarum 的 README。

## [2.6.1] - 2026-12-26

### Changed

- 插件版本升至 2.6.1，三份 README 的版本徽章与 `docs/ROADMAP.md` 同步更新。
- OrdiNotarum `media` 模块的下载脚本默认改为只下载最佳音频流（跳过视频下载、合并与转码，保留原始音频如 `.m4a`）；新增 `--with-video` 按需下载最低画质视频并抽 MP3，`--audio-only` 保留为兼容别名；同步 `OrdiNotarum-media.md`、`SKILL.md`、README 与 `docs/接口配置.md`。
- `tingwu_transcribe.js` 在 MP3 帧头估算失败时改用 ffprobe 估算时长，使默认 m4a 路径也能做额度预检与 `--max-hours` 统计。

## [2.6.0] - 2026-12-25

### Added

- 新增根目录 `LICENSE`，采用 MIT + NO CLAUDE License（MITNC-1.0），版权归属 `Errui`，文本来源为 `https://github.com/the-shop/mitnc`。该协议为源码可用（source-available）协议，在 MIT 条款基础上排除 Anthropic, PBC 及 `LICENSE` 中定义的排除方。三份 README 增加协议徽章与协议说明。
- OrdiNotarum 新增媒体模块（`media`，`references/OrdiNotarum-media.md`）：使用 `scripts/fetch_media.py`（yt-dlp 与 ffmpeg）下载 B 站与 YouTube 音视频并转为音频，使用 `scripts/tingwu_transcribe.js`（Node.js 与 playwright）驱动通义听悟网页端完成转写并导出 docx；视频音频输出到 `<project_root>/archives/视频、音频资料下载/{课程名称}/`，docx 输出到 `<project_root>/archives/视频文字提取稿/`，Markdown 输出到 `<project_root>/resources/{课程名称}-视频文字提取稿/`，登录态与状态保存在 `<project_root>/local/tingwu/`。同步更新两张总览 SVG、`plugin.json` 描述与关键词、三份 README 的技能表、目录树与依赖说明、`docs/接口配置.md`。
- 新增仓库级打包脚本 `scripts/package.py`（原 `local/exports/package.py` 迁入，输出仍为 `local/exports/syntacis-<version>.zip`）与 GitHub Actions 工作流 `.github/workflows/release.yml`：推送改动 `plugin.json` 的提交时自动构建发布包并上传到标签为 `v<version>` 的 GitHub Release，Release 不存在时创建标签与发布，已存在时覆盖资产。三份 README 的目录树与分发说明同步更新。

### Changed

- 插件版本升至 2.6.0，三份 README 的版本徽章与 `docs/ROADMAP.md` 同步更新。
- 插件打包标准移除 Claude 适配，不再生成 `.claude-plugin/plugin.json`；新增 Z Code（`.zcode-plugin/plugin.json`）、Kimi Code（`.kimi-plugin/plugin.json`）与 TRAE（`.agents/plugins/marketplace.json`，复用 `.codex-plugin/plugin.json` 的 `skills` 声明）的适配。三份 README 的分发说明与 `docs/开发指南.md` 的打包约定同步更新，并写明不对 Claude 适配。

### Fixed

- OrdiNotarum `media` 模块修正：`fetch_media.py` 默认只处理网址指定的单个视频，新增 `--season` 展开合集、新增 `--audio-only` 只下音频并跳过合并与转码；ffmpeg 路径通过 `--ffmpeg-location` 传给 yt-dlp，下载后校验产物媒体流；修正 Windows 下 yt-dlp 按本地代码页输出路径导致的文件识别失败。`tingwu_transcribe.js` 的默认输入同时接受 `*.mp3` 与 `*.m4a`。`extract_docx.py` 的标题样式集合补入「大标题」，听悟导出稿的首行标题不再降为普通段落。

## [2.5.1] - 2026-12-18

### Changed

- 插件版本升至 2.5.1，三份 README 的版本徽章与 `docs/ROADMAP.md` 同步更新。
- RationisVolume 的 `refine` 默认接口改为 DeepSeek：`base_url` 默认 `https://api.deepseek.com/v1`，`api_key_env` 默认 `DEEPSEEK_API_KEY`，文本模型默认 `deepseek-flash`（DeepSeek V4.1 Flash），`temperature` 默认 `1.0`、`max_output_tokens` 默认 `32768`、`timeout` 默认 `240` 秒；脚本内建模板、配置模板、`RationisVolume-refine.md`、`docs/接口配置.md` 与三份 README 的依赖说明同步更新。
- `refine` 的默认系统提示词改为按主题归拢段落与列表项、核心内容在前、以段落和列表项为整体调序、只在主题切换处补少量过渡，原顺序已清楚时保留原顺序；拼装时统一二至四级标题前空行与相邻二级标题块之间的分隔线，代码块不参与版式调整；脚本、配置模板与参考文档同步更新。

## [2.5.0] - 2026-12-18

### Added

- 新增斜杠命令 `/NoteExplain`（`commands/NoteExplain.md`）：以领域权威讲解者身份、面向注意力与阅读存在困难的学生，用通俗细致的语言讲解用户提供的笔记或问题；三份 README 命令表、总览与工作流 SVG、共享工作流概览同步登记。

### Changed

- 插件版本升至 2.5.0，三份 README 的版本徽章与 `docs/ROADMAP.md` 同步更新。
- RationisVolume 将 `logic` 重定义为逻辑审读（`references/flat/RationisVolume-logic.md`）：一次只处理一篇笔记，输入只读，只输出逻辑缺口、顺序调整与叙事线三节；缺口逐条写位置、缺什么、一句话解释与为什么缺了；顺序检查覆盖全文、二至四级标题、标题块与点内，按 `readable` 规则给出新顺序与新旧编号对应；叙事线按清晰、易懂、细致的要求展开，禁止报菜名式罗列。删除旧的主线、分支、关系类型、六类断裂、回忆提示、来源范围与节点图；MachinaNotarum 产物改为默认不读取，仅在用户主动提起时参考。
- 同步更新 `skills/RationisVolume/SKILL.md`、`readable`、`refine`、`MachinaNotarum/SKILL.md`、`shared/fileops/fileops.md`、`shared/overview/overview.md`、`plugin.json`、三份 README、总览 SVG、工作流 SVG 与共享工作流副本、`docs/ROADMAP.md` 与 `docs/决策记录.md`。未新增模块、脚本或共享规范。

## [2.3.1] - 2026-12-18

### Added

- RationisVolume 的排版重构（`readable`，`references/flat/RationisVolume-readable.md`）新增标题编号：执行 `readable` 时默认给二至四级标题加序号，一级及五、六级不动；二级用 `汉字数字、`，三级用 `阿拉伯数字. `，四级用 `阿拉伯数字.阿拉伯数字 `，三级在每个有编号的二级标题下复位，四级首位取所属三级标题序号；替换可辨认的旧序号，缺必需父级或无法确认旧序号时保留原行并列入风险与汇报，编号在正文重构和分窗拼装完成后统一生成。用户特别说明不编号时整篇跳过；只要求加序号时仅执行编号。
- 同步更新 `skills/RationisVolume/SKILL.md` 的 frontmatter 描述、定位段、触发条件、模块选择判据、`readable` 小节摘要、关键约束与分工说明。未新增模块、脚本、共享规范或依赖。

### Changed

- 插件版本升至 2.3.1，三份 README 的版本徽章与 `docs/ROADMAP.md` 同步更新。

## [2.3.0] - 2026-12-18

### Added

- RationisVolume 新增顺序精修模块（`refine`，`references/flat/RationisVolume-refine.md`）：按三级标题 `###` 切分笔记，frontmatter、一、二级标题与无三级标题正文作为固定段保存在清单中；逐块调用 OpenAI 兼容文本接口调整内容顺序并限制新增内容，结果覆盖写回分块小文件后按固定段与清单拼回完整笔记，保留一、二级标题与章节结构。新增脚本 `scripts/refine_notes.py` 与配置模板 `assets/refine.example.toml`，沿用 depict 的配置、并发重试、账本、报告与原子写回方式；覆盖原笔记前复用共享 `backup.md` 备份与还原规则，失败或延后分块保留原文参与拼装。
- 同步更新 `SKILL.md` 的五模块说明、选择判据、关键约束与分工，`shared/fileops/backup.md` 与 `fileops.md` 的备份使用者清单，`shared/overview/overview.md`，`plugin.json`，三份 README，`docs/接口配置.md`，`docs/ROADMAP.md`，`docs/决策记录.md`，`docs/开发指南.md` 与 `local/scripts/check_release.py` 的备份使用者登记；两个总览 SVG 同步登记 `refine` 模块，工作流 SVG 保持原样。

### Changed

- 插件版本升至 2.3.0，三份 README 的版本徽章与 `docs/ROADMAP.md` 同步更新。

## [2.2.0] - 2026-12-17

### Changed

- 插件版本升至 2.2.0，三份 README 的版本徽章与 `docs/ROADMAP.md` 同步更新。
- NovumVolume 的图片描述提示词改为概括图片传递的信息与章节作用，不逐项白描图例、坐标轴与图内标注；配置模板与脚本内默认值同步更新。
- `docs/项目思想.md` 补充自上而下处理方式的边界说明，`shared/overview/overview.md` 补充按需照抄输出工作流 SVG 的提示。
- RationisVolume 的 `compress` 新增“同主题三级标题归并”：多个 `###` 可归并到一个新建 `###` 下并降为 `####`，明确允许四级标题仅此场景存在；`反规避要求` 相应改写为带例外的条款并补充禁止形式化套层；三级标题数量上限由 6 个改为 5 个，阶段一模板、阶段二校验、完成后汇报与注意事项，以及 `SKILL.md` 的摘要与关键约束同步更新。

## [2.1.0] - 2026-12-15

### Added

- 新增内部共享说明 `shared/overview/overview.md` 与工作流总览图 `shared/overview/syntacis-workflow.svg`（不含 `SKILL.md`，不面向用户单独调用），以精简篇幅汇总插件定位、五个技能与两个斜杠命令的职责、三阶段工作流及面向新手的介绍要点；打包脚本 `local/exports/package.py` 将概览文件与其余共享规范列为必需文件，尚未被 Git 跟踪时也从工作区补入；三份 README 目录树、`docs/开发指南.md` 与 `local/scripts/check_release.py` 同步更新。
- 新增英文版工作流总览图 `docs/assets/syntacis-workflow-en.svg`；中文 README 插入中文版 `docs/assets/syntacis-workflow.svg`，英文与法文 README 插入英文版，三份 README 均补充“工作流”小节与说明。

### Changed

- 插件版本升至 2.1.0，三份 README 的版本徽章与 `docs/ROADMAP.md` 同步更新。
- 五个技能名、技能目录与 reference 文件统一改为每个单词首字母大写：`machinanotarum` → `MachinaNotarum`、`novumvolume` → `NovumVolume`、`ordinotarum` → `OrdiNotarum`、`rationisvolume` → `RationisVolume`、`texturanexus`（`textura-nexus`）→ `TexturaNexus`；SKILL.md 的 frontmatter `name`、文档、SVG、脚本、配置模板与校验脚本中的引用同步更新，`TexturaNexus` 的 `name` 与目录名不一致问题一并解决。

## [2.0.0] - 2026-12-15

### Changed

- 插件版本升至 2.0.0，三份 README 的版本徽章与 `docs/ROADMAP.md` 同步更新。
- 打包合并为单个多清单插件包：`local/exports/package.py` 在归档顶层保留 Agent Plugins 1.0 布局，并生成 Claude Code、Qoder、Cursor、CodeBuddy、Antigravity 与 Codex 的客户端清单，删除独立生成 CodeBuddy 市场包的脚本；三份 README 的分发说明与 `docs/开发指南.md` 的打包约定同步更新。
- 统一 `NovumVolume`、`OrdiNotarum`、`RationisVolume` 的写入、备份与分块规范：新增内部共享模块 `shared/fileops/fileops.md`、`backup.md` 与 `divide&conquer.md`（不含 `SKILL.md`，不面向用户单独调用）；已有文件一律覆盖写入、不另存副本，仅 `RationisVolume` 的 `compress`、`squeeze` 保留备份；分块改为 LLM 按约 6000 至 7000 字/词估算并按章节边界切分，不使用脚本，只由 `wash`、`standardize`、`enrich`、`readable` 调用；删除 `NovumVolume` 的 depict 备份并将配置初始化改为覆盖写入；同步更新三个技能文档、`docs/接口配置.md`、三份 README 目录树与校验脚本。
- 新增内部共享规范 `shared/twophase/twophase.md`（不含 `SKILL.md`，不面向用户单独调用），将 `RationisVolume` 的 `compress`、`squeeze`、`readable`、`NovumVolume` 的去重 `add`、`TexturaNexus` 的 `structure` 与 `organize` 共有的“先汇报方案、确认后执行”两阶段逻辑抽为通用规范；各模块保留自身方案字段、保护清单、执行与校验规则并改为引用共享规范，`structure` 的阶段一新建文件夹保留为声明例外；同步更新三个技能文档、三份 README 目录树、`docs/开发指南.md`、`docs/决策记录.md` 与校验脚本。

## [1.3.0] - 2026-12-14

### Added

- RationisVolume 新增逻辑线模块（`logic`，`references/flat/RationisVolume-logic.md`）：读取一篇或多篇笔记，按需使用 MachinaNotarum 的 `compiled/` 与 `clusters/` 产物，整理有原文依据的主线与分支；定位逻辑断裂并说明需要补充的内容，不替原文补写答案；检查二级至四级标题的讲解顺序并给出建议顺序与理由；生成少量回忆提示。可视化优先调用 `ars-graphica`，不可用时使用其他能绘制静态节点连线的技能，均不可用时静默跳过。产出独立逻辑线文档，不修改输入笔记。SKILL.md 的模块清单、选择判据、关键约束与分工，`readable` 的不适用项，`MachinaNotarum` 的交接说明，`plugin.json`、三份 README、两张总览 SVG、ROADMAP 与决策记录同步更新。

### Removed

- RationisVolume 删除逻辑调整模块（`cohere`）及其 `references/up/RationisVolume-cohere.md`，SKILL.md 的模块清单、选择判据、关键约束与分工引用同步移除；`readable` 与 `NovumVolume` 中指向 `cohere` 的引用同步改写，`plugin.json` 描述与关键词、三份 README 的技能描述与目录树、中英文总览 SVG 与 `docs/ROADMAP.md` 同步更新。
- RationisVolume 删除逻辑线模块（`thread`，`references/flat/RationisVolume-thread.md`），SKILL.md 的模块清单、选择判据、关键约束与分工、`cohere` 与 `readable` 的不适用清单同步移除该模块引用。

### Changed

- 插件版本升至 1.3.0，三份 README 的版本徽章与 `docs/ROADMAP.md` 同步更新。
- RationisVolume 当前模块为四个（`compress`、`squeeze`、`readable`、`logic`），`plugin.json` 描述、三份 README 的技能描述与目录树、中英文总览 SVG 与 `docs/ROADMAP.md` 同步更新。
- RationisVolume 的 `readable` 移除 `<mark>` 的豁免与保护；允许图片重排，重排以图片紧下方 `<mark>` 图注的内容为准，图注包括所有颜色的 `<mark>` 且正文允许拆分、改写，图片与该图注需要移动时一起移动，无图注的图片不得重排；`SKILL.md` 的模块说明同步调整。
- 排版重构（`readable`）补充视觉实字数口径与术语密集豁免登记、无现成父项时的中性分组与错层修正、双主体与纯分组父项的条首加粗规则、按有效正文量计算的新增表格动态配额，以及已排版良好 / 明显摘要的暂停询问边界；`SKILL.md` 的模块说明同步调整。

## [1.1.1] - 2026-12-14

### Changed

- 插件版本升至 1.1.1，三份 README 的版本徽章与 `docs/ROADMAP.md` 同步更新。
- RationisVolume 的 `compress` 与 `squeeze` 移除 `<mark>` 作为默认保护对象的约定，涉及默认不处理清单、保护清单、方案与汇报项、写入后核对和安全约束；`SKILL.md` 的模块说明同步调整。
- `squeeze` 安全约束删除“不新增原文没有的事实、数据、引用”一条，后续条款重新编号。

## [1.1.0] - 2026-12-14

### Changed

- 插件版本升至 1.1.0，三份 README 的版本徽章与 `docs/ROADMAP.md` 同步更新。
- 精巧压缩（`compress`）调整适用范围与功能定义的表述颗粒度，突出信息过载与核心机制；重排标题硬约束、空话剔除、保护清单与安全约束，补充章节分隔。
- 排版重构（`readable`）把主要处理动作改为编号清单，将输出方式与备份章节前移，表格上限调整为通常 3 个、最多 5 个，并重排安全约束与章节分隔。

## [1.0.1] - 2026-12-12

### Changed

- 插件版本升至 1.0.1，三份 README 的版本徽章与 `docs/ROADMAP.md` 同步更新。
- RationisVolume 的 `references/` 按模块性质拆入三个子目录：`down/` 放 `compress` 与 `squeeze`，`flat/` 放 `thread` 与 `readable`，`up/` 放 `cohere`；SKILL.md 的模块清单与各模块引用指路、三份 README 的目录树同步更新。
- NovumVolume 的图片描述提示词改为简洁、易懂、非口语化，描述长度调整为 1~3 句；`enrich` 规则收紧措辞，去掉括号与破折号衔接的示例，保留原有内容零改动与不确定的略写宁可不补充的要求。

### Removed

- 删除 `scripts/check_release.py`，三份 README 的目录树、`AGENTS.md` 的发版步骤与 `docs/ROADMAP.md` 的状态说明同步移除对应引用。

## [1.0.0] - 2026-12-12

### Added

- RationisVolume 新增排版重构模块（`readable`，`references/RationisVolume-readable.md`）：承接原 `local/readable.md` 的版面可读性规范，拆文字墙、列表化、嵌套缩进、克制使用表格与条首加粗；无损，不删信息，不动标题层级与章节顺序；补规模判定与切窗、强制两阶段、覆盖前备份与 filefollow 联动。
- RationisVolume 新增逻辑调整模块（`cohere`，`references/RationisVolume-cohere.md`）：移植原 `local/novacodium/references/novacodium-cohere.md` 的笔记逻辑调整规范，保留七类逻辑断裂、四类段落级问题、三级定位、200 行切窗与子智能体降级流程，新增强制两阶段、覆盖前备份与 filefollow 联动；新增内容沿用淡粉色 `<mark>`，删除逐条汇报。
- `docs/开发指南.md` 作为本地维护文档保留：仓库结构与跟踪方式、SKILL.md 与 reference 骨架、命名约定、改动后的同步清单、发版步骤、校验脚本、脚本与测试位置、子模块更新流程与禁忌；该文件由 `.gitignore` 排除，不随插件分发。
- 新增 `scripts/check_release.py`：只读、仅标准库的发版前一致性校验，覆盖 `plugin.json` 版本、三份 README 版本徽章、CHANGELOG 版本段、reference 双向引用与命名、总览 SVG 的模块登记、SKILL.md 的 `name` 与目录名、文档中的本机绝对路径；存在 ERROR 时退出码为 1。
- 新增 `docs/接口配置.md`：合并原 atomize、depict、MinerU 三份接口教程，路径统一改占位符，删除个人课程路径，并补 cluster 配置的指引。
- `docs/决策记录.md` 作为本地维护文档保留：一行一条记录长期影响仓库结构与维护方式的取舍；该文件由 `.gitignore` 排除，不随插件分发。

### Changed

- 插件版本升至 1.0.0，三份 README 的版本徽章、技能描述与目录树同步更新，`plugin.json` 的描述与关键词同步。
- RationisVolume 定位改写为五个模块：`compress` 与 `squeeze` 有损删减，`readable` 无损排版，`cohere` 允许改写调序与新增承接且删除须逐条汇报，`thread` 无损只产出新文档；模块选择判据、关键约束与技能分工同步补充。
- NovumVolume 的高亮约定改为淡粉色 `lightpink` 由 `enrich` 与 `RationisVolume-cohere` 共用，浅绿 `#e6f4ea` 仍只属于 `depict`；分工段补充 `cohere` 与 `enrich` 的边界。
- 中英文总览图登记 `readable` 与 `cohere` 模块。
- 删除 `docs/atomize-接口配置教程.md`、`docs/depict-接口配置教程.md`、`docs/mineru-接口配置教程.md`，内容并入 `docs/接口配置.md`。
- `docs/项目思想.md` 去掉「临时」标题并保留入库，三份 README 增加主旨与维护文档的指向。
- `docs/ROADMAP.md` 补当前状态与待办，含 TexturaNexus 名称不一致与子模块教程指针两处遗留。
- 根 `AGENTS.md` 扩展 Git 约束、改动后的同步清单、禁止事项与写作约束，并从 `.gitignore` 移出纳入版本控制。

## [0.4.0] - 2026-12-12

### Added

- MachinaNotarum 新增阶段 3 聚类（`scripts/cluster_atoms.py`）：只读消费 atomize 账本与 `chunks.jsonl`，先按归一化精确归并，再用字符 n-gram 相似度筛候选对，调用接口判定同义写法，并查集合并后调用接口做主题分簇与命名；产物为 `clusters/terms.md`、`clusters/clusters.md`、`clusters/cluster_map.jsonl`，账本为 `cluster/cluster_cache.jsonl`，报告为 `cluster/cluster-report.txt`。
- 新增 `assets/cluster.example.toml` 与 `references/MachinaNotarum-cluster.md`，登记聚类的输入输出契约、候选对规则、两类判定的 Schema、账本语义与自检项。
- RationisVolume 新增逻辑线模块（`thread`，`references/RationisVolume-thread.md`）：消费 MachinaNotarum 的聚类产物与讲义原文，按课程级骨架与讲内逻辑线两级处理，产出单份 `{课程名}-逻辑主线.md`，进度写 `<run>/logic/progress.md`。

### Changed

- 插件版本升至 0.4.0，三份 README 的版本徽章、技能描述、目录树与依赖说明同步更新，`plugin.json` 的描述与关键词同步。
- MachinaNotarum 边界改写：跨讲去重与主题聚类改由阶段 3 完成，逻辑串联与成品笔记仍不在范围内并指向 RationisVolume。
- RationisVolume 定位改写：`compress` 与 `squeeze` 做有损删减，`thread` 无损且只产出新文档；模块选择判据、关键约束与技能分工同步补充。
- 中英文总览图登记 `cluster` 与 `thread` 模块，数据流第三阶段补入聚类与逻辑线。

## [0.3.3] - 2026-12-12

### Added

- `compress` 新增“无意义空话的剔除标准”：界定正确的废话与宏观套话、报幕式过渡语、无增量的同义反复、空洞的修饰垫话四类空话，给出反面检验判定法，并明确核心论断、逻辑桥梁、边界限定与置信度声明、纠偏澄清不得误删；确凿空话在第二步生成终稿时直接清理，不写入拟删清单。

### Changed

- 插件版本升至 0.3.3，三份 README 的版本徽章与 RationisVolume 描述同步更新。

## [0.3.2] - 2026-12-12

### Changed

- 插件版本升至 0.3.2，三份 README 的版本徽章同步更新。
- imgformat 的版面规则加入观感系数 1.25：显示宽度由「占比 × 650」改为「占比 × 650 × 1.25」，下限由 200px 提到 250px（200 × 1.25），上限仍是版心宽 650px。此前严格按版面占比缩到版心，版面图在正文里普遍偏小。

## [0.3.1] - 2026-12-12

### Changed

- 插件版本升至 0.3.1，三份 README 的版本徽章同步更新。
- OrdiNotarum 子模块明确去噪与规范化阶段禁止翻译，需要翻译时交由 `/NoteTrans` 命令处理。

### Fixed

- imgformat 的显示宽度上限由 800px 改为 650px（A4 版心宽：纸宽 210mm 减去左右页边距各 18mm 得 174mm ≈ 657.6 CSS px @96dpi，向下取整到 10）。此前的 800px 超过版心，赋了该宽度的图片会被渲染端的 `img{max-width:100%}` 压成整页宽，导致幻灯片里的小分图在笔记中占满一页。
- 新增版面占比作为宽度的第一依据：PDF/PPT 提取时记录每张图在原始页面上的宽度占比（安置宽 ÷ 页宽、形状宽 ÷ 幻灯片宽），由 `img_assets.py` 的 `ImageSink` 合并写入图片目录的 `layout.json`；`img_size.py` 发现该文件时按「占比 × 650」计算宽度（下限 200px、上限 650px、不超过原生像素），`rule` 记为 `layout`。无版面数据时仍按像素规则计算，上限同为 650px。
- `extract_pdf_pptx.py` 新增 `--backfill-layout <源 PDF> <图片目录>` 维护模式：用字节哈希匹配已落盘的图片，只为命中的图补写 `layout.json`，不改动任何图片，供旧提取稿补齐版面数据。

## [0.3.0] - 2026-12-11

### Added

- 新增 RationisVolume 技能（`skills/RationisVolume`），定位为以人类可读性为中心的笔记压缩，入口登记两个模块：精巧压缩（`compress`，`references/RationisVolume-compress.md`）与机械压缩（`squeeze`，`references/RationisVolume-squeeze.md`）。
- `compress` 承接原 `local/compress.md` 规范并补齐缺失细节：`##` 不超过 4 个、每个 `##` 下 `###` 不超过 6 个、四条剪枝判据、保护清单、强制两步法；默认覆盖原文件，覆盖前备份到 `ai/RationisVolume/backup/`，校验失败时用备份还原。
- `squeeze` 承接原 `/NotePress` 规范：保留适用范围硬约束、三档压缩强度与两阶段流程，输出方式改为默认覆盖原文件，副本模式输出 `-压缩版.md`。

### Changed

- 插件版本升至 0.3.0，三份 README 的版本徽章与技能数同步为五个技能。
- 插件描述、三份 README、总览图与打包清单同步登记 RationisVolume，并补充“无额外运行时依赖”。
- 覆盖写不再向原文件插入 frontmatter 或“压缩说明”章节；拆分与多文件合并只产出新文件，原文件保留。
- 两个模块统一增加覆盖前备份与原文件变化核对；filefollow 联动调整为覆盖记 `修改`、新建记 `新建`。

### Removed

- 删除 `commands/NotePress.md`，其规范迁入 `references/RationisVolume-squeeze.md`，不保留命令转发入口。
- 删除 `local/compress.md`，其规范迁入 `references/RationisVolume-compress.md`。

## [0.2.2] - 2026-12-11

### Changed

- 插件版本升至 0.2.2，三份 README 的版本徽章同步更新。
- MachinaNotarum 的 atomize 阶段改为抽取核心实体：模型输出端只剩 `atom` 一个字段，删除 `kind`、`quote`、`claim`；`id`、`chunk_id`、`doc`、`order`、`section_path` 仍由代码注入。
- 终产物改为每讲一份 `compiled/<序号>.md` 实体清单（`# doc` + `## 小节` + `- atom`），不再生成 `_index.md`。
- 校验由独立阶段改为编译期本地自检，结果写入 `atomize-report.txt`（形状、chunk 归属、专有名词与数值出处、零产出块、单块原子数）；报告指标由压缩比改为密度。
- 账本指纹并入 `ATOM_SCHEMA_VERSION` 并新增 `schema` 字段，旧四字段账本自动失效并整批重跑。
- `atomize.toml` 移除 `model.retry` 与 `prompt.repair`，新增 `run.atom_min_chars` 与 `run.atom_max_chars`；`assets/` 只保留 `chunk.example.toml` 与 `atomize.example.toml`。
- 三份 README、`docs/atomize-接口配置教程.md` 与中英文总览图的技能描述同步为实体抽取与自检。

### Removed

- 删除 `scripts/validate_cards.py` 与 `assets/validate.example.toml`，以及 atomize 的 `--retry`、`--validate-result`、`--validate-cmd`、`--max-retry-rounds` 参数与修复链路。
- 删除 `compiled/_index.md` 全局索引与「文档内轻去重」的包含关系判定，去重改为同一小节内完全相同才丢弃。

## [0.2.0] - 2026-12-11

### Added

- 新增 NovumVolume 技能（`skills/NovumVolume`），承接向已有笔记框架、雏形中增补内容的职责：`add` 负责把子笔记归入母笔记，`depict` 负责批量生成图片描述并写回。
- 新增笔记补充完善（enrich）至 NovumVolume，规范文件为 `references/NovumVolume-enrich.md`：识别略写、缩写、一笔带过的内容与残缺公式，联网检索后补充并用淡粉色 `<mark>` 高亮，原有内容零改动；SKILL.md 入口、插件描述、三份 README 与总览图同步登记。

### Changed

- 插件版本升至 0.2.0，三份 README 的版本徽章同步更新。
- OrdiNotarum 的 `add` 与 `caption` 迁出，模块由六个调整为四个；`caption` 更名为 `depict`，默认配置改为 `ai/NovumVolume/depict.toml`，账本与报告改为 `depict_cache.jsonl` 与 `depict-report.txt`。
- 插件描述、三份 README、总览图与接口教程同步为四个技能，并更新 NovumVolume 的依赖说明。
- 原 `caption` 本地测试迁至根目录 `local/tests/NovumVolume/depict`，仓库内 `caption.toml` 统一更名为 `depict.toml`。

### Removed

- 删除 OrdiNotarum 中 `caption_images.py`、`caption.example.toml`、`OrdiNotarum-add.md` 与 `OrdiNotarum-caption.md`，不保留旧命令转发入口。
- 新 `depict` 不读取旧 `caption` 配置或旧账本；已有笔记重新运行前需确认是否接受重新生成图片描述。

## [0.1.5] - 2026-12-11

### Changed

- 插件版本升至 0.1.5，三份 README 的版本徽章同步更新。
- OrdiNotarum 子模块统一本地提取与 MinerU 的图片落盘规则：新增 `scripts/img_assets.py` 按笔记序号编号、去重并写入 `assets/`；移除专用 HTML 清洗脚本 `wash_html.py`，HTML 仅做逐页提取，整理与核对交由 `OrdiNotarum-wash`。
- 中英文总览图与 MinerU 接口教程同步改为提取稿加 `assets/` 的产物表述。

## [0.1.3] - 2026-12-11

### Changed

- TexturaNexus 结束 Git 子模块身份，改为由父仓库直接跟踪；`.gitmodules` 仅保留 OrdiNotarum 一段，克隆与发布不再需要初始化第二个子模块。
- 删除 `skills/TexturaNexus/README.md` 与 `skills/TexturaNexus/.gitignore`：功能说明由该技能的 `SKILL.md` 与 `references/` 承载，忽略规则并入根 `.gitignore`（按技能锚定 `local/`、`.screenshots/` 与历史安装包暂存目录），打包产物段落新增 `*.zip`。
- 插件版本升至 0.1.3，三份 README 的简介、目录树注释与子模块更新说明同步修订，版本徽章同步更新。

## [0.1.2] - 2026-12-09

### Changed

- 插件版本升至 0.1.2，三份 README 的版本徽章同步更新；去噪产物改为按原文件名命名，总览图同步修正。

## [0.1.1] - 2026-12-09

### Changed

- 插件版本升至 0.1.1，三份 README 的版本徽章同步更新；说明文档迁移至 `docs/`，新增路线图与总览图。

## [0.1.0] - 2026-12-09

### Changed

- 插件版本升至 0.1.0，并同步更新三份 README 的版本徽章。

## [0.0.8] - 2026-12-09

### Added

- 新增斜杠命令 `commands/NotePress.md`，由 TexturaNexus 的 compress 功能迁出，完整规范内联，行为与原技能功能一致。
- 新增根目录 `docs/`，收纳 `atomize-接口配置教程.md` 与 `mineru-接口配置教程.md`，原 `skills/MachinaNotarum/docs/` 不再保留。

### Changed

- 更新 TexturaNexus 子模块至 0.8.0：移除 compress 功能及 `references/TexturaNexus-compress.md`，功能重排为 structure、organize、filefollow、imgformat；imgformat 的显示宽度改由 `scripts/img_size.py` 读取图片像素尺寸计算（小图不放大、上限 800px、长图受高度约束、解析失败回退 400px），不再固定 400px；filefollow 中压缩版联动规则改为通用的新建 Markdown 记录规则。
- 更新 OrdiNotarum 子模块：MinerU 提取默认把结果包中正文引用的图片落盘到 `assets` 并改写引用，`--no-images` 关闭；图片配文写回默认用浅绿 `<mark>` 高亮，公式定界统一为 `$...$`。
- MachinaNotarum 报告按本轮成功块统计块均原子数；校验比对符号时忽略 `$`，兼容 `T$^{14}$` 一类写法。
- 插件描述与双语 README 不再包含压缩功能表述，目录树补入 `commands/` 与根目录 `docs/` 并新增命令说明，版本升至 0.0.8。

### Removed

- TexturaNexus 的 `references/TexturaNexus-compress.md` 已迁移为 `/NotePress` 命令，不再作为技能功能保留。

## [0.0.7] - 2026-12-08

### Added

- 新增 MachinaNotarum 技能（`skills/MachinaNotarum`），由本地 machina 原子化流水线复制纳入，直接置于本仓库（非子模块）：结构感知切块、并发原子化、机械原文校验与定向重抽。

### Changed

- 技能内所有 machina 名称统一为 MachinaNotarum；接口教程中的旧工作区绝对路径迁移至本项目路径（脚本指向 `skills/MachinaNotarum/scripts/`，运行目录示例指向 `local/syntacis/`）。
- 插件描述、双语 README 与技能数量同步为三个技能，版本升至 0.0.7。
- `.gitignore` 技能目录策略注释更新：子模块与直接跟踪目录并存；`skills/MachinaNotarum/tests` 不入库。

## [0.0.6] - 2026-12-08

### Removed

- 暂停 NovaCodium 开发：从父仓库移除 `skills/novacodium/` 的追踪，文件保留在本地 `local/novacodium/`，该目录已被 `.gitignore` 忽略。

### Changed

- 插件描述、双语 README 与技能数量同步为两个技能（OrdiNotarum、TexturaNexus）。
- OrdiNotarum 与 TexturaNexus 移除指向 `novacodium` 的分工说明，补充完善与逻辑调整暂未提供。
- OrdiNotarum 子模块：噪音清理（wash）新增 300 行分段与子智能体串行处理、跨窗实体与术语追踪、按窗拼装写回的防行号漂移机制，并接管文内指代消歧（仅用本篇前文实体，禁止联网与外部补全）；`novacodium-cohere` 相应剥离逐句代词消歧，聚焦章节与段落间的逻辑承接与铺垫补充。

## [0.0.5] - 2026-12-07

### Added

- 新增 NovaCodium 技能（`skills/novacodium`），直接置于本仓库，包含补充完善（enrich）与逻辑调整（cohere）两个功能。
- 原 OrdiNotarum 的补充完善功能迁入 NovaCodium，规范文件为 `references/novacodium-enrich.md`，约束不变（原有内容零改动、新增内容淡粉色高亮）。
- 新增笔记逻辑调整功能（cohere）：诊断逻辑断裂、补齐承接与铺垫、调整结构与列表形态，允许改写与调序；新增内容仍用淡粉色高亮，所有删除须逐条汇报。

### Changed

- 更新 OrdiNotarum 子模块至 2.1.0：移除补充完善功能，功能编号重排为 1–5，并补充指向 NovaCodium 的分工说明。
- 更新 TexturaNexus 子模块至 0.7.1：修正 `ordinote-organizer` 等旧技能名引用，补充完善与逻辑调整指向 NovaCodium。
- 插件描述与双语 README 同步 NovaCodium，技能数量更新为 3。

### Removed

- `commands/ParaSmooth.md` 与 `commands/EnrichEnhancer.md` 已整合为 NovaCodium 的逻辑调整功能（cohere），不再作为独立命令保留。
- OrdiNotarum 移除 `references/OrdiNotarum-enrich.md` 与对应的技能入口、功能表与工作流节点。

## [0.0.4] - 2026-12-07

### Added

- TexturaNexus 新增图片格式化（imgformat）功能：归档图片与 svg、按出现顺序重命名，并统一改写为 `<img>` 引用。

### Changed

- 更新 TexturaNexus 子模块至 0.7.0。

### Removed

- `commands/ImgFormat.md` 已迁移为 TexturaNexus 的 imgformat 功能，不再作为独立命令保留。

## [0.0.3] - 2026-12-07

### Changed

- 更新 TexturaNexus 子模块至 0.6.0。

### Removed

- 移除 TexturaNexus 的内容去重（prune）功能，删除 `references/TexturaNexus-prune.md`，并清理技能入口、约束、功能表与交叉引用。
- 插件描述与技能清单不再包含去重相关表述。

## [0.0.2] - 2026-12-07

### Added

- 纳入笔记处理命令定义（`commands/`）。
- 以 Git 子模块方式纳入 TexturaNexus 技能（`skills/TexturaNexus`），保留其独立仓库与完整历史。
- 更新插件描述、技能清单、目录结构与子模块更新说明。

## [0.0.1] - 2026-12-07

### Added

- 新建 Syntacis 插件骨架，采用 Agent Plugins 1.0 布局。
- 以 Git 子模块方式纳入 OrdiNotarum 技能（`skills/OrdiNotarum`），保留其独立仓库与完整历史。
