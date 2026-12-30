# Roadmap

## 当前状态

- 版本 2.7.0，五个技能与三个斜杠命令已入库；OrdiNotarum 为 Git 子模块，NovumVolume、TexturaNexus、MachinaNotarum 与 RationisVolume 由父仓库直接跟踪
- 课程笔记聚类已落地：MachinaNotarum 阶段 3
- 版面排版重构（`readable`）已落地
- 逻辑审读模块（`logic`）已落地：读取单篇笔记，定位逻辑缺口，检查全文与二至四级标题及点内顺序，给出新顺序与新旧编号对应，并生成清晰、易懂、细致的叙事讲解；MachinaNotarum 产物仅在用户指定时参考
- 顺序精修模块（`refine`）已落地：按三级标题切分并批量调用文本接口调整块内顺序、少量补充衔接，按固定段与清单拼回并保留一、二级标题与章节结构；覆盖原笔记前按共享备份规范备份
- 音视频下载与转写模块（`media`，OrdiNotarum 子模块内）已落地：给定 B 站或 YouTube 网址，默认只下载音频，经通义听悟网页端转写并整理为每讲一个 Markdown
- 自动配图模块（`illustrate`）已落地：按内容经 Wikimedia Commons API 与 Openverse API 检索并插入配图，每点两张，经 `imgformat` 统一格式；检索脚本 `illustrate_images.py` 仅标准库、无需密钥
- 发布链路已就位：`scripts/package.py` 本地打包，推送改动 `plugin.json` 的提交时由 `.github/workflows/release.yml` 构建发布包并上传 GitHub Release
- 协议为 MIT + NO CLAUDE License（MITNC-1.0）
- 文档体系（接口配置、项目思想）与本地维护文档（开发指南、决策记录）已就位

## 待办

- [ ] 增强插件的自动化和各子成分之间的写作
- [ ] 考虑：可能增加隐式激活的能力（现在几乎只能显式激活），也可能不改了
- [x] `skills/OrdiNotarum/README.md` 指向的 `docs/mineru-接口配置教程.md` 已合并进 `docs/接口配置.md`，待在子模块内更新指针 `2026年12月26日：已在子模块内更新`
