# Changelog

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

- 移除 TexturaNexus 的内容去重（prune）功能，删除 `references/texturanexus-prune.md`，并清理技能入口、约束、功能表与交叉引用。
- 插件描述与技能清单不再包含去重相关表述。

## [0.0.2] - 2026-12-07

### Added

- 纳入笔记处理命令定义（`commands/`）。
- 以 Git 子模块方式纳入 TexturaNexus 技能（`skills/texturanexus`），保留其独立仓库与完整历史。
- 更新插件描述、技能清单、目录结构与子模块更新说明。

## [0.0.1] - 2026-12-07

### Added

- 新建 Syntacis 插件骨架，采用 Agent Plugins 1.0 布局。
- 以 Git 子模块方式纳入 OrdiNotarum 技能（`skills/ordinotarum`），保留其独立仓库与完整历史。
