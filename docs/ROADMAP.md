# Roadmap

## 当前状态

- 版本 1.0.0，五个技能与两个斜杠命令已入库；OrdiNotarum 为 Git 子模块，NovumVolume、TexturaNexus、MachinaNotarum 与 RationisVolume 由父仓库直接跟踪
- 课程笔记聚类与逻辑线已落地：MachinaNotarum 阶段 3 与 RationisVolume 的 `thread` 模块
- 版面排版重构（`readable`）与单篇笔记逻辑调整（`cohere`）已落地
- 仓库级校验脚本 `scripts/check_release.py` 与文档体系（开发指南、接口配置、决策记录）已就位

## 待办

- [ ] 增强插件的自动化和各子成分之间的写作
- [ ] 考虑：可能增加隐式激活的能力（现在几乎只能显式激活），也可能不改了
- [ ] `skills/texturanexus/SKILL.md` 的 frontmatter `name` 为 `textura-nexus`，与目录名不一致，待统一
- [ ] `skills/ordinotarum/README.md` 指向的 `docs/mineru-接口配置教程.md` 已合并进 `docs/接口配置.md`，待在子模块内更新指针
