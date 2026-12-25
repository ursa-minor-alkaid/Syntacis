# AGENTS.md

本文件是仓库级协作约束，适用于所有 AI 代理、自动化流程与协作者。技能与模块的文档骨架、命名约定与同步清单见 [docs/开发指南.md](docs/开发指南.md)。

## Git 约束

- Agent 可自行判断时机执行 `git commit`；推送（`git push`）仍需用户明确要求。
- 该约束适用于所有 AI 代理、自动化流程及协作者。
- `git tag`、`git merge`、`git rebase`、`git reset --hard`、`git clean -fd` 等写历史或丢弃工作区内容的命令仍需用户明确要求；执行前说明影响范围并取得确认。
- 执行 `git commit` 前，先清除或改写环境变量 `GIT_COMMITTER_NAME` 与 `GIT_COMMITTER_EMAIL`（TraeCode 会注入 `trae-solo-agent` 与 `solo-agent@trae.ai`），保证 committer 与 author 一致。
- 提交单位是一个逻辑完整、可独立通过检查、可单独回退的增量；每完成一个可验证的子任务提交一次，不等整个任务结束才提交，也不按单个文件、单次小编辑或每轮工具调用提交。
- 提交前跑完仓库既定的测试、lint 与格式化命令，任何一项失败都不提交；功能改动与格式化、生成物、调试代码分开提交。
- 提交信息标题用祈使句并简短说明做了什么，正文说明原因；格式沿用仓库既有提交历史，采用 Conventional Commits 时使用 `feat`、`fix`、`docs`、`refactor`、`test`、`chore`。
- 提交后核对 committer；已推送的提交记录了 `trae-solo-agent` 时，在用户明确确认后重写该提交，并以 `--force-with-lease` 推送。
- 不绕过钩子，不跳过 CI，不对 main / master 强推。
- 只推当前工作分支，不直接推 main / master。
- 推送前在本地跑过与 CI 相同的检查，确认 `git status` 与 `git log --oneline @{u}..HEAD` 的内容与预期一致，不推未完成或无法通过检查的提交。
- 按阶段推送：一个任务完成或 PR 准备接受 review 时推送；进行中的改动留在本地，或推独立分支并开 draft PR。
- 强制推送仅限自己的分支，并使用 `--force-with-lease`。
- 推送后报告远端分支与 CI 状态；CI 失败时先修复再推，不留失败的 main。
- `git push` 因网络错误（连接超时、连接被重置等）失败时改用本机代理重试：优先复用 `git config` 中已有的 `http.proxy` / `https.proxy`，否则在本次命令临时指定，例如 `git -c http.proxy=http://127.0.0.1:7890 -c https.proxy=http://127.0.0.1:7890 push`，或设置 `HTTPS_PROXY` 环境变量。
- 变更经 PR 合入，CI 通过后按风险决定 review 深度：低风险改动可由 agent review 加 CI 放行，高风险改动保留人工 review。
- 一个 PR 只做一件事；改动过大时拆成多个小 PR 或 stacked PR；main / master 保持随时可发布。
- `skills/OrdiNotarum` 是子模块：先在子模块内提交并推送，再回父仓库执行 `git add skills/OrdiNotarum` 更新 gitlink。
- 如实报告执行过的提交与推送及其结果；检查失败、钩子拦截或需要用户决策时，说明现状并停下。

## 改动后的同步

- 改 `plugin.json` 的 `version` 时，同步三份 README 的版本徽章与 `docs/CHANGELOG.md` 的版本段。
- 增删模块、脚本、技能或仓库级文档时，按 [docs/开发指南.md](docs/开发指南.md) 第 5 节同步三份 README、两张总览 SVG 与 CHANGELOG。
- 发版前核对版本号、三份 README 的版本徽章、CHANGELOG 首段与引用路径。

## 禁止事项

- 不写入任何 AI 生成标识，包括水印、字样、提交信息中的 `Co-authored-by` trailer，以及文档属性、图片 EXIF / XMP、PDF 元数据中的来源字段。
- 不把密钥、token、明文 `api_key_env` 取值与 `.env` 写入仓库；配置文件只写环境变量名。
- 文档、提示词与示例不写本机绝对路径与个人目录。
- 不新增 `skills/`、`skills/*` 形式的忽略规则；不提交 `local/`、`.trae/`、`.codebuddy/` 下的内容。
- 中间产物、测试与临时文件放 `local/`；项目根存在 `ai/` 时放 `ai/`。

## 写作约束

- 新增或修改的文档、提示词与示例沿用各技能 SKILL.md 的文字输出风格约束：禁用「一句话总结」「先说结论」「不是……而是」一类句式，减少第二人称，非必要不用比喻与破折号，非引用内容不用 `>` 引用块。
