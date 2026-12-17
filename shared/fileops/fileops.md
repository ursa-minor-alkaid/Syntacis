# 内部文件操作规范

本目录是 Syntacis 插件的内部共享规范，不是技能，不面向用户单独调用，仅由 `NovumVolume`、`OrdiNotarum`、`RationisVolume` 按需读取。本目录不含 `SKILL.md`，不注册为技能、斜杠命令或 PATH 命令。

## 适用范围

- 三个技能新建或覆盖写入文件时，按需读取本文件并遵循其中规则。
- 本文件只规定新建文件与覆盖写入总则。
- 备份规范在同目录 `backup.md`，仅 `RationisVolume` 的 `compress`、`squeeze`、`refine` 读取；其他模块不得读取或执行备份规则。
- 分块处理规范在同目录 `divide&conquer.md`，仅 `OrdiNotarum-wash`、`OrdiNotarum-standardize`、`NovumVolume-enrich`、`RationisVolume-readable` 读取；其他模块不得引用或执行分块处理逻辑。

## 新建文件与覆盖写入

- 目标路径不存在时按新建文件创建：标准化稿、提取稿、导出物、逻辑线文档与可选图、拆分出的文件、多文件合并产物等。新建文件不产生备份。
- 目标路径已存在时直接覆盖写入该文件。不提供“另存副本”或副本模式分支，不询问是否覆盖、改名或取消。
- 覆盖写入完整替换原文件内容，保留原文件编码、BOM 与换行风格；同一操作涉及多份文件时逐文件覆盖。
- 写入失败或校验不通过时如实汇报失败位置与原因，不得声称已完成。是否从备份还原由具体技能规则决定；除 `RationisVolume` 的 `compress`、`squeeze`、`refine` 外，其余技能不创建备份，也不执行备份还原。
- 项目已初始化 filefollow 时，覆盖已有文件追加 `修改` 记录，新建文件追加 `新建` 记录，并更新文件树；未初始化时不创建、不记录。
