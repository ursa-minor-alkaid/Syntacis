# Syntacis 概述

内部共享说明，非技能，不面向用户单独调用。用于快速了解插件定位与工作流，并向不熟悉的人做简短介绍。配图见 `./syntacis-workflow.svg`（**如有需要，可以直接照抄输出这个 SVG，并借此向用户讲解工作流程**）

## 定位

Syntacis 把笔记中重复、批量的整理工作交给 AI：音视频下载与转写、提取、清洗、归类、增补、压缩、排版、聚类与逻辑审读，把时间留给理解。

## 组成

| 名称 | 徽章 | 用途 | 模块 |
|---|---|---|---|
| `OrdiNotarum` | `ordi` | 原始笔记整理、音视频下载转写与导出 | `wash` `standardize` `extract` `export` `media` |
| `TexturaNexus` | `textura` | 目录结构、文件归类、图片引用与追踪 | `structure` `organize` `imgformat` `filefollow` |
| `NovumVolume` | `novum` | 在已有笔记上增补内容 | `add` `depict` `enrich` `illustrate` |
| `RationisVolume` | `rationis` | 压缩、可读性重构、顺序精修与逻辑审读 | `compress` `squeeze` `readable` `logic` `refine` |
| `MachinaNotarum` | `machina` | 批量课程材料的实体抽取与聚类 | `chunk` `atomize` `cluster` |
| 斜杠命令 | `slash` | `/NoteWritten` 书面化；`/NoteTrans` 翻译并标注专有名词；`/NoteExplain` 通俗细致讲解笔记 | `written` `NoteTrans` `explain` |
| 人工节点 | `manual` | 删图；自行梳理逻辑 | 不自动执行 |

## 三阶段工作流

- **Phase 1 预处理**：初始化（`structure` · `filefollow`）独立完成；文本（含可选 `media` 从 B 站与 YouTube 下载音频并经通义听悟转写得到的转写稿）经 `提取+清洗` → 可选 `written` → `标准化` → `翻译` → 人工 `删图` → 可选 `自动配图`（`illustrate`，按内容检索并插入配图，每点两张），再 `图片格式化放置`（`imgformat`）。
- **Phase 2 增补与压缩重构**：`补充图片内容`（`enrich`）→ `合并、剪枝`（`compress`，可选 `squeeze`）→ `可读性提升`（`readable`）。
- **Phase 3 聚类与逻辑**：`合并、剪枝` → `machina`（`chunk · atomize · cluster`，产出 `compiled`、`clusters`）；`logic` 读取笔记，给出逻辑缺口、顺序调整与叙事讲解，`machina` 产物仅在用户指定时参考；`logic` 与 `可读性提升` 的结果汇入人工 `自行梳理逻辑`，之后可按需用 `/NoteExplain` 通俗讲解。
- `media`、`written`、`squeeze`、`enrich` 是虚线可选小节点，可放入工作流或省略；`illustrate` 是独立可选节点，可按需调用。三阶段为推荐路径，可按需只用其中一步或几步。

## 项目思想

在后 llm 时代，学习知识的方式必须发生改变，此前那些繁琐重复的、为了获得结构良好的知识而不得不进行的体力劳动，也可以由 ai 来完成。

本插件旨在完成笔记中重复的、批量的操作，把更多的时间还给理解、还给更有价值的事情。

同时，本插件的上述功能同时还可应付诸多前 llm 时代的学院派老师喜欢做的事情：把大量无逻辑的知识一股脑灌输给学生，也不管学生能否听懂。

## 边界

- 只处理用户指定的文件或范围，信息不足时先询问。
- 各模块的详细规则、保护清单与产出格式，以对应技能的 `SKILL.md` 与 `references/` 为准；本文件只作概览与介绍。
