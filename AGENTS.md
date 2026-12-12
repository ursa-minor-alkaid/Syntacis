# AGENTS.md

本文件是仓库级协作约束，适用于所有 AI 代理、自动化流程与协作者。技能与模块的文档骨架、命名约定与同步清单见 [docs/开发指南.md](docs/开发指南.md)。

## Git 约束

- 没有用户的明确要求，禁止自行执行任何 Git 提交（`git commit`）或推送（`git push`）操作。
- 该约束适用于所有 AI 代理、自动化流程及协作者。
- 执行 `git commit` 前，先清除或改写环境变量 `GIT_COMMITTER_NAME` 与 `GIT_COMMITTER_EMAIL`（TraeCode 会注入 `trae-solo-agent` 与 `solo-agent@trae.ai`），保证 committer 与 author 一致。
- 提交后核对 committer；已推送的提交记录了 `trae-solo-agent` 时，在用户明确确认后重写该提交，并以 `--force-with-lease` 推送。
- 不绕过钩子，不对 main / master 强推。
- `skills/ordinotarum` 是子模块：先在子模块内提交并推送，再回父仓库执行 `git add skills/ordinotarum` 更新 gitlink。

## 改动后的同步

- 改 `plugin.json` 的 `version` 时，同步三份 README 的版本徽章与 `docs/CHANGELOG.md` 的版本段。
- 增删模块、脚本、技能或仓库级文档时，按 [docs/开发指南.md](docs/开发指南.md) 第 5 节同步三份 README、两张总览 SVG 与 CHANGELOG。
- 发版前运行 `python scripts/check_release.py`，把 ERROR 清零后再提交。

## 禁止事项

- 不写入任何 AI 生成标识，包括水印、字样，以及文档属性、图片 EXIF / XMP、PDF 元数据中的来源字段。
- 不把密钥、token、明文 `api_key_env` 取值与 `.env` 写入仓库；配置文件只写环境变量名。
- 文档、提示词与示例不写本机绝对路径与个人目录。
- 不新增 `skills/`、`skills/*` 形式的忽略规则；不提交 `local/`、`.trae/`、`.codebuddy/` 下的内容。
- 中间产物、测试与临时文件放 `local/`；项目根存在 `ai/` 时放 `ai/`。

## 写作约束

- 新增或修改的文档、提示词与示例沿用各技能 SKILL.md 的文字输出风格约束：禁用「一句话总结」「先说结论」「不是……而是」一类句式，减少第二人称，非必要不用比喻与破折号，非引用内容不用 `>` 引用块。
