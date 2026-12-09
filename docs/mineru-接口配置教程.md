# MinerU 接口配置：5 分钟版

云端提取走 `skills/ordinotarum/scripts/mineru_api.py`，调用 MinerU 精准解析 API。只需要设一个环境变量就能跑，Token 不写进任何磁盘文件。

本地提取与清洗（`extract_pdf_pptx.py`、`extract_docx.py`、`extract_html.py`、`wash_html.py`）不读 Token，无需配置。

---

## 第 1 步：创建 Token

打开 <https://mineru.net/apiManage/docs>，进入「API 管理」页，创建一个 Token。这个 Token 只显示一次，创建后当场复制。

## 第 2 步：写入环境变量

变量名固定为 `MINERU_API_TOKEN`。Windows 在 PowerShell 里执行：

```powershell
[Environment]::SetEnvironmentVariable("MINERU_API_TOKEN", "你的token", "User")
```

这是写入用户级环境变量，一台机器配置一次，重开终端或重开 Trae 后生效。

只对当前窗口有效的临时写法：

```powershell
$env:MINERU_API_TOKEN = "你的token"
```

macOS / Linux 写入 shell 配置：

```bash
echo 'export MINERU_API_TOKEN="你的token"' >> ~/.zshrc   # 或 ~/.bashrc
```

## 第 3 步：确认读到了

```powershell
python -c "import os;print(bool(os.environ.get('MINERU_API_TOKEN')))"
```

输出 `True` 就配置成功。输出 `False`，要么变量名拼错，要么当前终端不是配置之后新开的。

## 第 4 步：跑一个文件试试

```powershell
python "d:/Programming/PluginDeveloping/Syntacis/skills/ordinotarum/scripts/mineru_api.py" "<文件路径>"
```

产物写在源文件同目录，文件名为 `{原文件名}-提取.md`。首次运行缺 `requests` 时会先询问是否安装，直接回车即装；也可以先单独预热：

```powershell
python "d:/Programming/PluginDeveloping/Syntacis/skills/ordinotarum/scripts/mineru_api.py" --install-deps
```

批量与图片可以直接把多个路径一起传进去：

```powershell
python "d:/Programming/PluginDeveloping/Syntacis/skills/ordinotarum/scripts/mineru_api.py" 第一章.pdf 第二章.pdf 架构图.png
```

## 常用选项

| 选项 | 说明 |
|---|---|
| `--model <name>` | 模型版本：`vlm`（默认，推荐）、`pipeline`、`MinerU-HTML`（仅 html 文件） |
| `--pages <范围>` | 只解析指定页码，如 `1-200`、`2,4-6`，用于超页文档分批 |
| `--no-ocr` | 关闭 OCR，默认开启；扫描件与图片建议保持开启 |
| `--no-images` | 不导出图片，默认导出并把正文引用改写为相对路径 |
| `--save-json` | 额外保存 `content_list.json` 与 `layout.json`，默认不保存 |
| `--timeout <秒>` | 等待解析结果的超时，默认 900 秒 |
| `--token <token>` | 临时指定 Token，覆盖环境变量，优先级最高 |
| `--no-auto-install` | 缺依赖库时不自动安装 |
| `--install-deps` | 只安装依赖后退出 |

Token 优先级为 `--token` 高于环境变量 `MINERU_API_TOKEN`。`--token` 会把明文留在命令历史里，只建议临时排查时使用。

## 支持的输入与限制

- 文档：`pdf`、`doc`、`docx`、`ppt`、`pptx`
- 图片：`png`、`jpg`、`jpeg`、`jp2`、`webp`、`gif`、`bmp`，直接传图片路径即为 OCR
- 单文件大小上限 200 MB，页数上限 600 页，两个上限按单个文件计，不是批量合计
- 一次可传多个文件，PDF 与图片可混用；脚本每批最多 50 个提交，官方单批上限 200 个
- 超过 600 页的文档用 `--pages` 分段提取，如先后跑 `--pages 1-600` 与 `--pages 601-1200`，再自行合并
- 同一批里存在同名文件时结果可能互相覆盖，脚本会给出提醒

## 与本地脚本的输出差异

- 正文没有 `---` 分页线：MinerU 只返回整篇 Markdown，取自结果压缩包的 `full.md`，不返回逐页文字；需要页码时加 `--save-json`，从 `content_list.json` 的 `page_idx` 取
- JSON 默认不生成：显式加 `--save-json` 时才写出 `{原文件名}-提取-content_list.json` 与 `{原文件名}-提取-layout.json`，不保存 `model.json`
- 图片默认导出：结果包中正文引用的图片写入提取稿同目录的 `assets/images/{笔记序号}-figs/`（SVG 为 `assets/svgs/{笔记序号}-svgs/`），文件名为 `{笔记序号}-{序号}.{原扩展名}`，正文引用改写为相对路径；加 `--no-images` 时不导出，引用保持 MinerU 原始相对路径
- 输出同样是 `{原文件名}-提取.md`，后续整理规则与本地脚本提取的稿件一致

## 报错对照

| 报错 | 原因 | 怎么改 |
|---|---|---|
| 退出码 3，提示未配置 Token | 环境变量没设，或名字不是 `MINERU_API_TOKEN` | 重做第 2、3 步 |
| 退出码 3，提示缺 `requests` | 依赖缺失且关闭了自动安装 | 去掉 `--no-auto-install`，或先跑 `--install-deps` |
| `401` / `403` | Token 无效、已删除或无权限 | 重新创建 Token 后覆盖环境变量 |
| 退出码 4，HTTP 5xx 或超时 | 服务端异常或解析排队过久 | 加大 `--timeout`，间隔一段时间重试 |
| 退出码 4，上传失败 | 网络中断或文件被占用 | 检查网络与文件是否被其它程序打开 |
| 页数或体积超限 | 单文件超过 600 页或 200 MB | 用 `--pages` 分段，或先压缩文件 |
| 退出码 2，结果为空 | 文档没有文字层，或 OCR 结果过差 | 扫描件保持 OCR 开启；确认源文件不是空白页 |
| 退出码 1 | 文件不存在或扩展名不支持 | 核对路径与支持的格式清单 |
