# atomize.py 接口配置：5 分钟版

配置文件在首次运行时生成，位于：

```
d:/Programming/PluginDeveloping/Syntacis/local/syntacis/config/atomize.toml
```

一共改三行、设一个环境变量，就能跑。密钥永远不进这个文件。

---

## 第 1 步：打开文件，找到 [api]

用记事本或 VS Code 打开上面那个 `atomize.toml`，开头就是这样：

```toml
[api]
base_url = ""                    # 空则用 OpenAI 官方地址；中转或本地模型填完整的 /v1 地址
api_key_env = "OPENAI_API_KEY"   # 只读环境变量，配置文件里不写明文密钥
timeout = 120.0                  # 单次请求超时（秒）
max_retries = 3                  # 429 / 5xx / 超时的重试次数
backoff_base = 1.5               # 指数退避基数：第 n 次重试等 backoff_base 的 n 次方秒
backoff_cap = 30.0               # 单次退避上限（秒）
structured_mode = "json_schema"  # json_schema（OpenAI 系）／json_object（DeepSeek 等不支持 strict 的模型）
```

## 第 2 步：按你的服务商填

| 服务商 | base_url | [model] main | structured_mode |
|---|---|---|---|
| OpenAI 官方 | 留空 `""` | `gpt-4o-mini` | `json_schema` |
| DeepSeek | `https://api.deepseek.com/v1` | `deepseek-chat` | `json_object` |
| 中转站 | 按其文档抄，通常以 `/v1` 结尾 | 按其文档 | 官方兼容填 `json_schema`，否则 `json_object` |
| 本地 vLLM / Ollama | `http://127.0.0.1:11434/v1` | 你加载的模型名 | `json_object` |

以 DeepSeek 为例，`[api]` 和 `[model]` 两段一起改成这样：

```toml
[api]
base_url = "https://api.deepseek.com/v1"
api_key_env = "DEEPSEEK_API_KEY"
timeout = 120.0
max_retries = 3
backoff_base = 1.5
backoff_cap = 30.0
structured_mode = "json_object"

[model]
main = "deepseek-chat"
retry = ""
temperature = 0.2
max_output_tokens = 2000
```

地址必须带 `/v1`，少这一段会直接 404。改完保存。

## 第 3 步：设密钥

在 PowerShell 里跑，变量名要和 `api_key_env` 一个字不差：

```powershell
$env:DEEPSEEK_API_KEY = "sk-你的密钥"
```

这只对当前窗口有效。想让以后每次开终端都在：

```powershell
[Environment]::SetEnvironmentVariable("DEEPSEEK_API_KEY","sk-你的密钥","User")
```

设完关掉终端重开一次。

## 第 4 步：确认读到了

```powershell
python -c "import os;print(bool(os.environ.get('DEEPSEEK_API_KEY')))"
```

输出 `True` 就对了。输出 `False`，要么变量名拼错，要么没重开终端。

## 第 5 步：先跑 5 块试试

```powershell
python "d:/Programming/PluginDeveloping/Syntacis/skills/machinanotarum/scripts/atomize.py" "d:/Programming/PluginDeveloping/Syntacis/local/syntacis/chunks/chunks.jsonl" --config "d:/Programming/PluginDeveloping/Syntacis/local/syntacis/config/atomize.toml" --out-dir "d:/Programming/PluginDeveloping/Syntacis/local/syntacis/atomize" --compiled-dir "d:/Programming/PluginDeveloping/Syntacis/local/syntacis/compiled" --limit 5
```

跑完看 `local/syntacis/atomize/atomize-report.txt`：失败块是 0，抽查 `compiled/` 里的 `entity` 与 `claim` 没问题，就去掉 `--limit 5` 全量跑一遍。`quote` 只留在账本里供校验，不进交付文件。

前提：`local/syntacis/chunks/chunks.jsonl` 需先用 `chunk_notes.py` 把笔记切成块生成，才有东西可抽。

## 第 6 步：校验

```powershell
python "d:/Programming/PluginDeveloping/Syntacis/skills/machinanotarum/scripts/validate_cards.py" "d:/Programming/PluginDeveloping/Syntacis/local/syntacis/atomize/atomize_cache.jsonl" --config "d:/Programming/PluginDeveloping/Syntacis/local/syntacis/config/validate.toml" --chunks "d:/Programming/PluginDeveloping/Syntacis/local/syntacis/chunks/chunks.jsonl" --out-dir "d:/Programming/PluginDeveloping/Syntacis/local/syntacis/validation"
```

ERROR 必须为 0；有 ERROR 按 `validation/retry.jsonl` 定向重抽。`E09` 表示 `quote` 取自上一块的重叠上下文，`E10` 表示空壳原子，`E11` 表示 `claim` 里的术语或数值在原文找不到，三类都要清零。

## 报错对照

| 报错 | 原因 | 怎么改 |
|---|---|---|
| `环境变量 XXX 为空` | 没设密钥，或名字和 `api_key_env` 不一致 | 第 3、4 步重做 |
| `401` / `403` | 密钥无效、没余额、没该模型权限 | 换密钥或换模型名 |
| `404` | `base_url` 少了 `/v1` 或写错域名 | 补齐完整地址 |
| `400` 提到 `json_schema` / `response_format` | 该服务商不支持严格 Schema | `structured_mode = "json_object"` |
| `429` / `5xx` | 并发太高或被限流 | 把 `[run] max_concurrency` 从 8 调到 3 |
| `序号前缀冲突` | 多个 Markdown 用了同一个 `-` 前前缀 | 重命名输入文件，保证一个序号一个文件 |
| 输出目录报错 | 路径无权限或被占用 | 默认目录会自动新建，此处仍报错多半是权限问题，换一个有写权限的 `--out-dir` / `--compiled-dir` |

想让报告里显示费用估算，顺手填 `[cost]` 的 `input_per_mtok` 和 `output_per_mtok`，单价按你的服务商抄。不填不影响跑，只是报告里显示 0。
