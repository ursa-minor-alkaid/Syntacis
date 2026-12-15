# Roadmap

## 当前状态

- 版本 1.3.0，五个技能与两个斜杠命令已入库；OrdiNotarum 为 Git 子模块，NovumVolume、TexturaNexus、MachinaNotarum 与 RationisVolume 由父仓库直接跟踪
- 课程笔记聚类已落地：MachinaNotarum 阶段 3
- 版面排版重构（`readable`）已落地
- 逻辑线模块（`logic`）已落地：整理有依据的主线与分支，定位逻辑断裂与待补内容，给出讲解顺序建议，并在可视化技能可用时生成节点图
- 文档体系（接口配置、项目思想）与本地维护文档（开发指南、决策记录）已就位

## 待办

- [ ] 增强插件的自动化和各子成分之间的写作
- [ ] 考虑：可能增加隐式激活的能力（现在几乎只能显式激活），也可能不改了
- [ ] `skills/texturanexus/SKILL.md` 的 frontmatter `name` 为 `textura-nexus`，与目录名不一致，待统一
- [ ] `skills/ordinotarum/README.md` 指向的 `docs/mineru-接口配置教程.md` 已合并进 `docs/接口配置.md`，待在子模块内更新指针
