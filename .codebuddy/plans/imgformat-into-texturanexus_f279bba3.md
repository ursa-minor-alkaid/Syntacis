---
name: imgformat-into-texturanexus
overview: 把 commands/ImgFormat.md 改造为 TexturaNexus 技能的第五个功能 imgformat（新建 references/texturanexus-imgformat.md，SKILL.md 与 README 同步登记），并从根仓库 commands/ 目录移除该命令文件，同步更新插件描述、README、CHANGELOG 与子模块指针。
todos:
  - id: write-imgformat-spec
    content: 新建 references/texturanexus-imgformat.md，定义目录、命名、改写、异常与汇报规则
    status: completed
  - id: register-in-skill
    content: 在 SKILL.md 登记第 5 功能 imgformat，补充触发条件、章节要点与关键约束例外
    status: completed
    dependencies:
      - write-imgformat-spec
  - id: update-skill-readme
    content: 更新子模块 README：徽章 0.7.0、功能表第 5 行、使用小节、安全约束与完整规范
    status: completed
    dependencies:
      - write-imgformat-spec
  - id: sync-filefollow
    content: 在 filefollow 规范补充 imgformat 联动，提交并推送子模块
    status: completed
    dependencies:
      - register-in-skill
      - update-skill-readme
  - id: migrate-root
    content: 删除 commands/ImgFormat.md，更新 plugin.json、双语 README、CHANGELOG 与子模块指针并提交
    status: completed
    dependencies:
      - sync-filefollow
  - id: verify-migration
    content: 校验残留引用、编号连续性、JSON 有效性与两处仓库工作区状态
    status: completed
    dependencies:
      - migrate-root
---

## 用户需求

把 `commands/ImgFormat.md` 命令改造为 TexturaNexus 技能的第五个子功能 `imgformat`，并从根仓库 `commands/` 目录移除该命令文件。

## 产品概述

TexturaNexus 由四个功能扩展为五个功能。新增的图片格式化功能负责整理单个笔记文件内的全部图片与 svg 引用：把图片归档到笔记所在目录下的 `assets` 子目录、按出现顺序统一重命名、把引用统一改写为 `<img>` 写法，除此之外不改动笔记任何其他内容。

## 核心功能

- **图片归档**：把笔记引用的非 svg 图片移动到笔记所在目录的 `assets/images/{笔记序号}-figs/`，svg 移动到 `assets/svgs/{笔记序号}-svgs/`；目录不存在则新建，已存在则直接放入。
- **顺序重命名**：按图片在文件内出现的顺序统一命名为 `{笔记序号}-{图片序号}`，svg 与非 svg 共用一套连续序号，保留原扩展名。
- **引用统一**：所有图片与 svg 引用改写为 `<img src="相对引用路径" width = 400px>`，相对路径以笔记文件所在目录为基准。
- **零改动保证**：图片引用行之前的缩进、空格、列表符号一律不动；除图片引用本身外不删改任何内容，不删除任何文件。
- **直接执行**：用户下达指令后直接完成移动、重命名与改写，不走「先方案后确认」两阶段流程。
- **异常汇报**：目录下存在不属于该笔记的图片时只汇报，不移动、不删除；引用文件缺失、目标位置已有同名文件、远程链接或 data URI 图片时停止该条并反馈。
- **触发方式**：用户说「整理这个笔记里的图片链接」「把图片移到 assets 并改成 img 写法」等即可触发；未指定笔记文件时先询问，不自行扩大范围。

## 交付范围

- 技能侧：新增 `imgformat` 规范文件，并在技能入口与说明文档中登记为第 5 项功能。
- 仓库侧：移除 `commands/ImgFormat.md`，其余三个命令保持不变；同步插件描述、双语 README、变更记录与版本号。

## 技术栈与约束

- 纯文档型技能：TexturaNexus 无 `scripts/` 目录、无运行时依赖（根 README `## Dependencies` 已声明「TexturaNexus: no additional runtime dependencies」），本次改造不引入脚本，保持该声明有效。
- 既有模式：`SKILL.md`（入口 + 触发条件 + 功能索引 + 分章节要点 + `<important>` 关键约束 + 与其他技能的分工 + 文字风格约束）+ `references/texturanexus-*.md`（每个功能一份完整规范）。新增功能严格沿用该分层，不新建目录、不改布局。
- 参考文件既有骨架（`texturanexus-compress.md`、`texturanexus-filefollow.md`）：`# 功能名`、`## 功能定义`、`## 适用范围`、`## 前置确认`、执行规则、`## 完成后汇报`、`## 安全约束`（`<important>` 包裹）、`## 注意事项`。
- 子模块与根仓库分离：`skills/texturanexus` 是独立 Git 仓库（remote `Textura-Nexus.git`），改动先在子模块提交并推送，再在根仓库 `git add skills/texturanexus` 更新 gitlink。
- 已知风险：上一次 prune 移除的提交（子模块 `c446139`、根仓库 `f5614b8`）仍停留在本地，两次 `git push origin main` 均因无法连接 github.com 失败。本次提交会叠加在未推送提交之上，推送顺序仍为「先子模块、后根仓库」。

## 实现方案

### 1. 功能定位与命名

- 功能名 `imgformat`，规范文件 `references/texturanexus-imgformat.md`，与 `organize` / `compress` / `filefollow` 同构。
- 在 `SKILL.md` 与 README 中登记为第 5 项，编号接在 filefollow 之后，不重排既有 1–4 编号。

### 2. 关键决策与理由

- **直接执行（用户已确认）**：与技能其余四个功能的两阶段流程不同。必须在 `SKILL.md` 关键约束与 README 安全约束中写出显式例外，覆盖三条既有约束：「文件移动必须经用户明确确认后执行」「不重命名文件和文件夹（除非方案中明确写出且用户已确认）」「除此之外不删除文件，不改写任何业务文件的内容」。例外范围严格限定为「该笔记引用的图片与 svg 文件及其引用行」，其余内容仍受原约束保护。
- **目录基准为笔记所在目录（用户已确认）**：原命令写的是 `/assets/images/` 这类绝对写法，改为以笔记文件所在文件夹为基准建立 `assets/images`、`assets/svgs`，因此引用中的相对路径即 `assets/images/{笔记序号}-figs/{笔记序号}-{n}.png`，无需跨层级 `../` 计算，降低路径出错概率。
- **生态命名对齐**：`skills/ordinotarum/scripts/wash_html.py` 已产出 `assets/images/{前缀}-figs/` 与 `assets/svgs/{前缀}-svgs/`，本次沿用同一约定，两个技能的产物可互相识别。
- **引用写法逐字保留**：`ordinotarum-export.md` L165 表明导出链路识别 `<img src=... width=400px>` 的 `width` 属性，因此改写模板保留原命令的 `width = 400px` 空格写法，不做「规范化」改写。
- **补齐原命令未规定的边界**（原命令仅 5 条，边界缺失会导致执行时随意发挥）：
- 笔记序号：取笔记文件名第一个 `-` 之前的内容；文件名不含 `-` 时取不含扩展名的完整文件名。
- 序号：从 1 开始，按文件内出现顺序，svg 与非 svg 统一连贯；保留原扩展名。
- 引用识别范围：Markdown 图片语法、已有 `<img>` 标签、粘贴产生的本地图片链接；代码块、行内代码、YAML frontmatter 内的引用不改写。
- 远程 `http(s)` 与 `data:` 图片：不移动、不重命名，只统一引用写法并汇报。
- 引用文件缺失：停止该条并汇报，不创建占位文件。
- 目标位置已存在同名文件：沿用技能既有约束，暂停并反馈，不覆盖、不改名。
- 幂等：重复执行时已符合目录与命名的图片不重复移动，仅确保引用写法统一。
- **filefollow 联动**：图片与 svg 不属于 Word/PDF/Markdown/HTML 四类追踪范围，移动与重命名不产生 memo 记录；被改写引用的笔记 Markdown 属于追踪范围，项目已初始化 filefollow 时追加一条 `修改` 记录并更新文件树。

### 3. 扫描与执行性能

单文件处理，复杂度与笔记内图片引用数线性相关；只读取该笔记文件与被引用的图片路径，不做全项目递归扫描，不扩展到未指定文件。

## 架构与目录结构

```text
Syntacis/                                   # 根仓库
├── commands/
│   ├── EnrichEnhancer.md                   # 保持不变
│   ├── NoteTrans.md                        # 保持不变
│   ├── NoteWritten.md                      # 保持不变
│   └── ImgFormat.md                        # [DELETE] 命令定义迁移为技能功能后移除，不再保留
├── skills/texturanexus/                    # 子模块 Textura-Nexus
│   ├── SKILL.md                            # [MODIFY] frontmatter description 增加 imgformat 触发语；开头段落补一句职责；触发条件新增 2 条；功能索引新增 references/texturanexus-imgformat.md；新增「### 5. 图片格式化（imgformat）」章节并列出规范要点；关键约束新增 imgformat 执行与例外条目（含对「移动须确认」「不重命名」「不改写业务文件」的显式例外、异常停止规则、filefollow 联动）；「与其他技能的分工」补充 imgformat 只改写图片引用、不做内容改动
│   ├── README.md                           # [MODIFY] 徽章升至 version-0.7.0 / update-2026.12.07；简介补充图片格式化；功能表新增第 5 行（功能、说明、定义文件）；「使用」新增「格式化笔记中的图片引用」小节，说明触发语句、目录与命名结果、异常汇报；安全约束新增 imgformat 直接执行、只处理指定单文件、只改写图片引用、异常停止等条目并声明例外；完整规范新增 imgformat 文件条目
│   └── references/
│       ├── texturanexus-imgformat.md       # [NEW] imgformat 完整规范。章节：功能定义；适用范围（仅用户指定的单个笔记文件；识别的引用写法；不改写代码块/行内代码/frontmatter）；前置确认（必须指定笔记文件，未指定先询问，不扩大范围）；目录与命名规则（笔记所在目录为基准、assets/images/{笔记序号}-figs、assets/svgs/{笔记序号}-svgs、笔记序号取值与无 `-` 回退、连续序号、保留扩展名、已存在同名暂停）；执行规则（单阶段直接执行、按出现顺序移动→重命名→改写、引用模板 `<img src="相对引用路径" width = 400px>`、不动缩进与列表符号、幂等）；异常与边界（缺失文件、远程与 data URI、同名冲突、目录内无关图片只汇报、跨目录引用）；完成后汇报（移动与重命名对照表、改写数量、未处理项及原因、无关图片清单）；与 filefollow 的关系；安全约束（`<important>`）；注意事项
│       ├── texturanexus-filefollow.md      # [MODIFY] 「## 与其他功能的关系」新增一条：imgformat 改写笔记 Markdown 引用后，若项目已初始化 filefollow，追加一条 `修改` 记录并更新文件树；图片与 svg 不属于四类追踪范围，不记录、不进入文件树
│       ├── texturanexus-organize.md        # 不改动
│       └── texturanexus-compress.md        # 不改动
├── plugin.json                             # [MODIFY] version 升至 0.0.4；description 增加图片格式化表述
├── README.md                               # [MODIFY] 技能表 TexturaNexus 用途补充 image reference formatting
├── README.zh-CN.md                         # [MODIFY] 技能表 TexturaNexus 用途补充图片引用格式化
└── CHANGELOG.md                            # [MODIFY] 新增 [0.0.4] - 2026-12-07：Added 记录 TexturaNexus 新增 imgformat；Changed 记录子模块升至 0.7.0 与命令迁移；Removed 记录 commands/ImgFormat.md 已迁移为技能功能
```

根 README 的 `## Layout` / `## 目录` 代码块未列出 `commands/`，无需改动；`CHANGELOG.md` 中 `## [0.0.2]` 的历史条目保持原样。

## 关键规范片段（imgformat 执行规则要点）

```text
目录基准：笔记文件所在目录
非 svg → assets/images/{笔记序号}-figs/{笔记序号}-{n}.{原扩展名}
svg    → assets/svgs/{笔记序号}-svgs/{笔记序号}-{n}.svg
笔记序号：文件名第一个 "-" 之前的内容；无 "-" 时取不含扩展名的完整文件名
序号：从 1 开始，按文件内出现顺序，svg 与非 svg 统一连贯
引用改写：<img src="相对引用路径" width = 400px>
```

## 执行注意事项

- 改动顺序：先子模块（新增规范 + 三处文档同步）提交并推送，再根仓库删除命令文件、更新描述与 CHANGELOG、`git add skills/texturanexus` 更新 gitlink 后提交。
- 版本号：TexturaNexus 0.6.0 → 0.7.0，根插件 0.0.3 → 0.0.4，与既有递增约定一致。
- 文本风格：新写内容遵守 `SKILL.md` 的文字输出风格约束（禁用「一句话总结」「先说结论」「不是……而是」，减少第二人称，非必要不用破折号）。
- 校验：`git -C skills/texturanexus grep -n -i -E "imgformat|ImgFormat"` 确认引用一致且无旧命令残留；`Test-Path commands/ImgFormat.md` 为 False 且 `commands/` 仍保留 3 个文件；`Select-String -Path skills/texturanexus/SKILL.md -Pattern '^### '` 与 README 功能表编号为 1–5 连续；`plugin.json` 以 UTF-8 读取后 `ConvertFrom-Json` 通过；两处 `git status` 干净。
- 生效方式：技能以 zip 打包上传客户端，命令文件移除与新功能生效都需重新打包或重装技能包。