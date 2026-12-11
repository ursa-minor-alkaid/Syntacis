# depict_images.py 接口配置：5 分钟版

配置文件由脚本生成，建议放在：

```
d:/Programming/PluginDeveloping/Syntacis/local/syntacis/config/depict.toml
```

一共改两段、设一个环境变量，就能跑。密钥永远不进这个文件。

脚本与模板：

| 用途 | 路径 |
|---|---|
| 主脚本 | `skills/novumvolume/scripts/depict_images.py` |
| 配置模板 | `skills/novumvolume/assets/depict.example.toml` |
| 模块文档 | `skills/novumvolume/references/novumvolume-depict.md` |

本教程使用 NovumVolume 的独立配置与账本。`depict` 不读取旧配置或旧账本，已有笔记需要先确认是否重新生成图片描述。

---

## 第 1 步：生成配置文件

```powershell
python "d:/Programming/PluginDeveloping/Syntacis/skills/novumvolume/scripts/depict_images.py" --init-config "d:/Programming/PluginDeveloping/Syntacis/local/syntacis/config/depict.toml"
```

目录不存在会自动新建。目标文件已存在时脚本拒绝覆盖并退出（退出码 1），需要换路径或先手动删除。

生成后的 `[api]` 段：

```toml
[api]
base_url = ""                    # 空则用 OpenAI 官方地址；中转或本地模型填完整的 /v1 地址
api_key_env = "OPENAI_API_KEY"   # 只读环境变量，配置文件里不写明文密钥
timeout = 120.0                  # 单次请求超时（秒）
max_retries = 3                  # 429 / 5xx / 超时的重试次数
backoff_base = 1.5               # 指数退避基数：第 n 次重试等 backoff_base 的 n 次方秒
backoff_cap = 30.0               # 单次退避上限（秒）
```

## 第 2 步：按服务商填

depict 与 atomize 的差别在模型：必须支持图片输入，请求才会成功。模型名不验证，填错由接口返回 400 / 404。

| 服务商 | base_url | [model] name |
|---|---|---|
| OpenAI 官方 | 留空 `""` | `gpt-4o-mini` |
| DeepSeek | `https://api.deepseek.com/v1` | `deepseek-flash` |
| 中转站 | 按其文档抄，通常以 `/v1` 结尾 | 按其文档，须为视觉模型 |
| 本地 vLLM / Ollama | `http://127.0.0.1:11434/v1` | 已加载的视觉模型名 |

以 DeepSeek 为例，`[api]` 与 `[model]` 改成：

```toml
[api]
base_url = "https://api.deepseek.com/v1"
api_key_env = "DEEPSEEK_API_KEY"
timeout = 120.0
max_retries = 3
backoff_base = 1.5
backoff_cap = 30.0

[model]
name = "deepseek-flash"
temperature = 0.2
max_output_tokens = 4096
```

两处容易踩的坑：

- 地址必须带 `/v1`，少这一段会直接 404
- `max_output_tokens` 不要压到几百。思考类模型的推理 token 也计入这个预算，预算耗尽时正文为空或半句截断，脚本会报 `模型返回空内容（finish_reason=length）`。预算填 0 表示不传该参数

## 第 3 步：改系统提示词（可选）

`[prompt]` 段的 `system` 就是每次请求发送的系统提示词，可直接改：

```toml
[prompt]
system = """
用中文简洁描述这张课件图片的内容，2~3 句话，说明图中的结构、流程或关键标注。
直接输出描述本身，不要前缀、标题、署名或任何生成来源说明。
"""
system_file = ""
```

`system_file` 填了文件路径就整份覆盖内联版本，适合多套提示词切换。留空则用内联。

提示词里保留"不要前缀、署名、生成来源标识"这类约束；描述会直接写进笔记，去掉后容易带上多余开头。

## 第 4 步：设密钥

在 PowerShell 里跑，变量名要和 `api_key_env` 一个字不差：

```powershell
$env:DEEPSEEK_API_KEY = "sk-你的密钥"
```

这只对当前窗口有效。想让以后每次开终端都在：

```powershell
[Environment]::SetEnvironmentVariable("DEEPSEEK_API_KEY","sk-你的密钥","User")
```

设完关掉终端重开一次。

## 第 5 步：确认读到了

```powershell
python -c "import os;print(bool(os.environ.get('DEEPSEEK_API_KEY')))"
```

输出 `True` 就对了。输出 `False`，要么变量名拼错，要么没重开终端。

## 第 6 步：先预览扫描

`--dry-run` 不调接口、不写笔记、不需要密钥，只统计能识别到多少图片引用、有多少路径找不到：

```powershell
python "d:/Programming/PluginDeveloping/Syntacis/skills/novumvolume/scripts/depict_images.py" "D:/Ln200-数理科学/Ln240-生科/Ln244-硕博本学期课程/4-Cell Biology/L1-膜运输 test.md" --config "d:/Programming/PluginDeveloping/Syntacis/local/syntacis/config/depict.toml" --dry-run
```

输出末尾的 `引用总数 / 缺失 / 超大` 三项要看清。`缺失` 不为 0 说明笔记里的图片路径按笔记所在目录解析不到，先修路径再跑。

图片路径的基准是笔记文件所在目录，与运行命令时的当前目录无关。`[output]` 的 `dir` 才是相对当前目录，所以命令统一在项目根目录执行。

## 第 7 步：试跑两张

```powershell
python "d:/Programming/PluginDeveloping/Syntacis/skills/novumvolume/scripts/depict_images.py" "D:/Ln200-数理科学/Ln240-生科/Ln244-硕博本学期课程/4-Cell Biology/L1-膜运输 test.md" --config "d:/Programming/PluginDeveloping/Syntacis/local/syntacis/config/depict.toml" --limit 2
```

打开笔记，看图片下方那段描述是否符合预期：句数、术语、语言风格。满意后去掉 `--limit 2` 全量跑。

写回形态默认为 `<mark style="background-color:#e6f4ea">描述</mark>`，即浅绿底高亮。不要高亮就把 `[output] highlight` 设为 `false`；改底色改 `highlight_color`。切换开关后重跑只重新渲染已有描述，不会重复调用接口。

## 第 8 步：看产物

`[output] dir` 默认是 `ai/novumvolume/depict/`（相对当前目录）。跑完有三类文件：

| 文件 | 内容 |
|---|---|
| `depict-report.txt` | 本次报告：逐篇的写回 / 跳过 / 缺失 / 失败计数与 token 用量 |
| `depict_cache.jsonl` | 账本：图片哈希、提示词指纹、已写描述，断点续跑与防重复写回靠它 |
| `backup/{名}-{时间戳}.md` | 修改前的原笔记备份 |

重跑同一批笔记会全部识别为已写并跳过，不产生费用。要重新生成用 `--force`，旧描述原地替换；手工改过的描述不会被覆盖，`--force` 时新描述另起一段插在其上方。改了 `[prompt] system` 或换模型会自动重新生成，因为提示词指纹变了。

## 报错对照

| 报错 | 原因 | 怎么改 |
|---|---|---|
| `环境变量 XXX 为空` | 没设密钥，或名字和 `api_key_env` 不一致 | 第 4、5 步重做 |
| `401` / `403` | 密钥无效、没余额、账号没有该模型权限 | 换密钥或换模型名 |
| `404` | `base_url` 少了 `/v1` 或写错域名 | 补齐完整地址 |
| `400` 提到 `image_url` / `image` | 模型不支持图片输入 | 换视觉模型 |
| `模型返回空内容（finish_reason=length）` | `max_output_tokens` 被推理 token 耗尽 | 调到 4096 或更大 |
| `输出被截断（finish_reason=length）` | 同上 | 同上 |
| `429` / `5xx` | 并发太高或被限流 | 把 `[run] max_concurrency` 从 4 调到 2 |
| `缺少依赖 openai` | 没装 SDK，且自动安装被拒绝 | `pip install openai` |
| `读取 TOML 配置需要 Python 3.11+` | 解释器过旧，缺少 `tomllib` | 换 Python 3.11 以上 |
| `配置文件解析失败` | TOML 语法错，如引号未闭合 | 按报错行号修，或删掉重新 `--init-config` |
| `[缺失]` 条目 | 笔记里的图片相对路径解析不到 | 检查图片是否在该路径下 |
| `[超大]` 条目 | 图片超过 15 MB | 压缩后重跑，脚本不会自行缩放 |
| `[人工修改] 跳过` | 图片下方文本与账本记录不一致 | 确认是手工改过；需要重生成就 `--force` |

退出码：`0` 全部成功；`1` 用法错误或输入不存在；`2` 有图片失败或缺失；`3` 缺依赖、没密钥或 Python 过旧；`4` 配置文件错误。部分失败不中断其他图片，失败项在报告里逐条列出。

`[run] context_chars` 控制随图发送的笔记上下文长度（默认 300 字符，取图片前后的正文加最近标题链），设 0 为只发图片。上下文能让模型用对术语，代价是每个请求多一点 token。
