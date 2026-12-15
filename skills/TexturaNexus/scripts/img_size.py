#!/usr/bin/env python3
"""读取图片文件头中的像素尺寸，并按固定规则计算 Markdown 中的显示宽度。

用法:
    python img_size.py <图片路径> [更多图片路径...]

脚本只读文件，不修改、不移动任何内容，结果以 JSON 输出。

两种宽度来源，优先用版面占比：
1. 图片同目录存在 layout.json（由提取阶段写出，记录图片在原始页面上的宽度
   占比）时，按「占比 × 版心宽」计算，能还原图片在原始文档中的相对大小；
2. 没有版面记录时按位图原生像素计算，受版心宽与长图高度约束。
"""

import json
import os
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

# 宽度规则参数
CONTENT_WIDTH = 650   # 版心宽：A4 210mm − 左右各 18mm ≈ 657.6px @96dpi，向下取整到 10
MAX_WIDTH = CONTENT_WIDTH  # 显示宽度上限，不超过版心，避免被渲染端的 max-width 压成整页宽
MAX_HEIGHT = 1000     # 长图显示高度上限，仅用于约束宽度
MIN_WIDTH = 240       # 长图宽度下限，不超过原生宽度
LAYOUT_SCALE = 1.25   # 版面规则的观感系数：版面图缩到版心后普遍偏小，整体放大
MIN_LAYOUT_WIDTH = 250  # 版面规则宽度下限，已含观感系数（200 × 1.25）
ROUND_STEP = 10       # 显示宽度取整步长
FALLBACK_WIDTH = 400  # 尺寸无法解析时的回退宽度
LAYOUT_NAME = "layout.json"  # 版面占比文件名，与图片同目录

PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
JPEG_SOF_MARKERS = set(range(0xC0, 0xD0)) - {0xC4, 0xC8, 0xCC}
SVG_UNITS = (
    ("px", 1.0),
    ("pt", 96.0 / 72.0),
    ("pc", 16.0),
    ("mm", 96.0 / 25.4),
    ("cm", 96.0 / 2.54),
    ("in", 96.0),
    ("em", 16.0),
    ("ex", 8.0),
)


def _png_size(handle):
    handle.seek(0)
    head = handle.read(24)
    if len(head) < 24 or not head.startswith(PNG_SIGNATURE):
        raise ValueError("不是有效的 PNG 文件")
    if head[12:16] != b"IHDR":
        raise ValueError("PNG 缺少 IHDR 区块")
    width = int.from_bytes(head[16:20], "big")
    height = int.from_bytes(head[20:24], "big")
    if width <= 0 or height <= 0:
        raise ValueError("PNG 尺寸异常")
    return width, height


def _jpeg_size(handle):
    handle.seek(0)
    if handle.read(2) != b"\xff\xd8":
        raise ValueError("不是有效的 JPEG 文件")
    while True:
        byte = handle.read(1)
        if not byte:
            raise ValueError("JPEG 中未找到帧头")
        if byte != b"\xff":
            continue
        marker = handle.read(1)
        while marker == b"\xff":
            marker = handle.read(1)
        if not marker:
            raise ValueError("JPEG 中未找到帧头")
        code = marker[0]
        if code in (0xD9, 0xDA):
            raise ValueError("JPEG 中未找到帧头")
        if code == 0x01 or 0xD0 <= code <= 0xD7:
            continue
        length_data = handle.read(2)
        if len(length_data) < 2:
            raise ValueError("JPEG 段长度不完整")
        length = int.from_bytes(length_data, "big")
        if length < 2:
            raise ValueError("JPEG 段长度异常")
        if code in JPEG_SOF_MARKERS:
            data = handle.read(5)
            if len(data) < 5:
                raise ValueError("JPEG 帧头不完整")
            height = int.from_bytes(data[1:3], "big")
            width = int.from_bytes(data[3:5], "big")
            if width <= 0 or height <= 0:
                raise ValueError("JPEG 尺寸异常")
            return width, height
        handle.seek(length - 2, os.SEEK_CUR)


def _gif_size(handle):
    handle.seek(0)
    head = handle.read(10)
    if len(head) < 10 or head[:6] not in (b"GIF87a", b"GIF89a"):
        raise ValueError("不是有效的 GIF 文件")
    width = int.from_bytes(head[6:8], "little")
    height = int.from_bytes(head[8:10], "little")
    if width <= 0 or height <= 0:
        raise ValueError("GIF 尺寸异常")
    return width, height


def _bmp_size(handle):
    handle.seek(0)
    head = handle.read(26)
    if len(head) < 26 or head[:2] != b"BM":
        raise ValueError("不是有效的 BMP 文件")
    dib_size = int.from_bytes(head[14:18], "little")
    if dib_size == 12:
        width = int.from_bytes(head[18:20], "little")
        height = int.from_bytes(head[20:22], "little")
    else:
        width = int.from_bytes(head[18:22], "little", signed=True)
        height = int.from_bytes(head[22:26], "little", signed=True)
    width, height = abs(width), abs(height)
    if width <= 0 or height <= 0:
        raise ValueError("BMP 尺寸异常")
    return width, height


def _webp_size(handle):
    handle.seek(0)
    head = handle.read(64)
    if len(head) < 30 or head[:4] != b"RIFF" or head[8:12] != b"WEBP":
        raise ValueError("不是有效的 WebP 文件")
    chunk = head[12:16]
    if chunk == b"VP8X":
        data = head[20:30]
        if len(data) < 10:
            raise ValueError("WebP VP8X 头不完整")
        width = 1 + int.from_bytes(data[4:7], "little")
        height = 1 + int.from_bytes(data[7:10], "little")
        return width, height
    if chunk == b"VP8L":
        data = head[20:25]
        if len(data) < 5 or data[0] != 0x2F:
            raise ValueError("WebP VP8L 头不完整")
        bits = int.from_bytes(data[1:5], "little")
        width = (bits & 0x3FFF) + 1
        height = ((bits >> 14) & 0x3FFF) + 1
        return width, height
    if chunk == b"VP8 ":
        data = head[20:30]
        if len(data) < 10 or data[3:6] != b"\x9d\x01\x2a":
            raise ValueError("WebP VP8 帧头不完整")
        width = int.from_bytes(data[6:8], "little") & 0x3FFF
        height = int.from_bytes(data[8:10], "little") & 0x3FFF
        return width, height
    raise ValueError("不支持的 WebP 区块")


def _tiff_size(handle):
    handle.seek(0)
    head = handle.read(8)
    if len(head) < 8:
        raise ValueError("不是有效的 TIFF 文件")
    if head[:2] == b"II":
        endian = "little"
    elif head[:2] == b"MM":
        endian = "big"
    else:
        raise ValueError("不是有效的 TIFF 文件")
    if int.from_bytes(head[2:4], endian) != 42:
        raise ValueError("不支持的 TIFF 版本")
    handle.seek(int.from_bytes(head[4:8], endian))
    count_data = handle.read(2)
    if len(count_data) < 2:
        raise ValueError("TIFF 目录不完整")
    count = int.from_bytes(count_data, endian)
    width = height = None
    for _ in range(count):
        entry = handle.read(12)
        if len(entry) < 12:
            raise ValueError("TIFF 目录项不完整")
        tag = int.from_bytes(entry[0:2], endian)
        if tag not in (256, 257):
            continue
        value_type = int.from_bytes(entry[2:4], endian)
        if value_type == 4:
            value = int.from_bytes(entry[8:12], endian)
        else:
            value = int.from_bytes(entry[8:10], endian)
        if tag == 256:
            width = value
        else:
            height = value
        if width and height:
            break
    if not width or not height:
        raise ValueError("TIFF 中未找到尺寸")
    return width, height


def _avif_size(handle):
    handle.seek(0)
    data = handle.read(1024 * 1024)
    index = data.find(b"ispe")
    while index != -1:
        if index + 16 <= len(data):
            width = int.from_bytes(data[index + 8:index + 12], "big")
            height = int.from_bytes(data[index + 12:index + 16], "big")
            if 0 < width < 100000 and 0 < height < 100000:
                return width, height
        index = data.find(b"ispe", index + 4)
    raise ValueError("AVIF 中未找到 ispe 尺寸")


def _svg_length(value):
    if value is None:
        return None
    text = value.strip().lower()
    if not text:
        return None
    for unit, factor in SVG_UNITS:
        if text.endswith(unit):
            try:
                return float(text[:-len(unit)]) * factor
            except ValueError:
                return None
    if text.endswith("%"):
        return None
    try:
        return float(text)
    except ValueError:
        return None


def _svg_size(handle):
    handle.seek(0)
    try:
        root = ET.fromstring(handle.read())
    except ET.ParseError as exc:
        raise ValueError(f"SVG 解析失败：{exc}")
    if not root.tag.endswith("svg"):
        raise ValueError("不是 SVG 根节点")
    width = _svg_length(root.get("width"))
    height = _svg_length(root.get("height"))
    view_width = view_height = None
    view_box = root.get("viewBox") or root.get("viewbox")
    if view_box:
        parts = view_box.replace(",", " ").split()
        if len(parts) == 4:
            try:
                view_width = float(parts[2])
                view_height = float(parts[3])
            except ValueError:
                view_width = view_height = None
    if width and height:
        return width, height, "svg-attr"
    if width and view_width and view_height:
        return width, width * view_height / view_width, "svg-attr"
    if height and view_width and view_height:
        return height * view_width / view_height, height, "svg-attr"
    if view_width and view_height:
        return view_width, view_height, "svg-viewbox"
    if width:
        return width, width, "svg-attr"
    if height:
        return height, height, "svg-attr"
    raise ValueError("SVG 中未找到可用的尺寸")


def _pillow_size(path):
    try:
        from PIL import Image
    except Exception:
        return None
    try:
        with Image.open(path) as image:
            return image.size
    except Exception:
        return None


def _read_size(path):
    """返回 (像素宽, 像素高, 格式, 尺寸来源)。"""
    with open(path, "rb") as handle:
        signature = handle.read(16)
        if signature.startswith(PNG_SIGNATURE):
            width, height = _png_size(handle)
            return width, height, "png", "png-ihdr"
        if signature[:2] == b"\xff\xd8":
            width, height = _jpeg_size(handle)
            return width, height, "jpeg", "jpeg-sof"
        if signature[:6] in (b"GIF87a", b"GIF89a"):
            width, height = _gif_size(handle)
            return width, height, "gif", "gif-lsd"
        if signature[:2] == b"BM":
            width, height = _bmp_size(handle)
            return width, height, "bmp", "bmp-dib"
        if signature[:4] == b"RIFF" and signature[8:12] == b"WEBP":
            width, height = _webp_size(handle)
            return width, height, "webp", "webp-header"
        if signature[:4] in (b"II*\x00", b"MM\x00*"):
            width, height = _tiff_size(handle)
            return width, height, "tiff", "tiff-ifd"
        if signature[4:8] == b"ftyp":
            brand = signature[8:12].decode("ascii", "replace").strip() or "isobmff"
            width, height = _avif_size(handle)
            return width, height, brand, "ispe"
        if path.suffix.lower() == ".svg" or signature.lstrip(b"\xef\xbb\xbf \r\n\t").startswith(b"<"):
            width, height, source = _svg_size(handle)
            return width, height, "svg", source
    raise ValueError("无法识别的图片格式")


def _rounded(value):
    return int((value + ROUND_STEP / 2.0) // ROUND_STEP) * ROUND_STEP


# 同一目录的 layout.json 只读一次，批量处理时避免重复 IO
_LAYOUT_CACHE = {}


def _layout_frac(path):
    """取图片在原始页面上的宽度占比；同目录无 layout.json 或无该图记录时返回 None。"""
    directory = path.parent
    if directory not in _LAYOUT_CACHE:
        mapping = {}
        layout_path = directory / LAYOUT_NAME
        if layout_path.is_file():
            try:
                data = json.loads(layout_path.read_text(encoding="utf-8"))
            except Exception:
                data = {}
            images = data.get("images") if isinstance(data, dict) else None
            for name, entry in (images or {}).items():
                if not isinstance(entry, dict):
                    continue
                frac = entry.get("page_frac")
                # 占比必须在 (0, 1] 内，越界视为脏数据
                if isinstance(frac, (int, float)) and not isinstance(frac, bool) and 0 < frac <= 1:
                    mapping[name] = float(frac)
        _LAYOUT_CACHE[directory] = mapping
    return _LAYOUT_CACHE[directory].get(path.name)


def compute_layout_width(page_frac, pixel_width=None):
    """按原始页面的宽度占比计算显示宽度；占比无效时返回 None。

    占比乘以版心宽后再乘 LAYOUT_SCALE，让版面图在正文里不至于过小；上限仍是
    版心宽，下限已含该系数，最终不放大到超过原生像素。
    """
    try:
        frac = float(page_frac)
    except (TypeError, ValueError):
        return None
    if not 0 < frac <= 1:
        return None
    base = frac * CONTENT_WIDTH * LAYOUT_SCALE
    base = max(base, float(MIN_LAYOUT_WIDTH))  # 下限：极小的分图也保留可读宽度
    base = min(base, float(MAX_WIDTH))         # 上限：不超过版心
    if pixel_width:
        base = min(base, float(pixel_width))   # 不放大到超过原生像素
    display = max(_rounded(base), 1)
    if pixel_width:
        display = min(display, int(pixel_width))
    return display


def compute_width(pixel_width, pixel_height):
    """按原生像素计算显示宽度（无版面数据时使用），返回 (宽度, 规则)。"""
    if not pixel_width or not pixel_height:
        return FALLBACK_WIDTH, "fallback"
    width_cap = min(float(pixel_width), MAX_WIDTH)
    height_cap = MAX_HEIGHT * pixel_width / pixel_height
    width_floor = min(float(pixel_width), MIN_WIDTH)
    base = min(width_cap, height_cap)
    if base < width_floor:
        base, rule = width_floor, "floor"
    elif height_cap < width_cap:
        base, rule = height_cap, "height-limit"
    elif pixel_width > MAX_WIDTH:
        base, rule = width_cap, "max-width"
    else:
        base, rule = float(pixel_width), "native"
    display = min(max(_rounded(base), 1), int(pixel_width))
    return display, rule


def collect(raw):
    if raw.lower().startswith(("http://", "https://", "data:")):
        return {
            "path": raw,
            "exists": False,
            "format": None,
            "size_source": None,
            "error": "远程链接或 data URI，无法读取尺寸",
            "pixel_width": None,
            "pixel_height": None,
            "display_width": None,
            "rule": "missing",
            "page_frac": None,
            "layout_source": None,
        }

    path = Path(raw).expanduser().resolve()
    record = {
        "path": str(path),
        "exists": path.exists(),
        "format": path.suffix.lower().lstrip(".") or None,
        "size_source": None,
        "error": None,
        "pixel_width": None,
        "pixel_height": None,
        "display_width": None,
        "rule": "missing",
        "page_frac": None,
        "layout_source": None,
    }
    if not path.exists():
        record["error"] = "文件不存在"
        return record
    if not path.is_file():
        record["error"] = "不是文件"
        return record

    try:
        width, height, image_format, source = _read_size(path)
    except Exception as exc:
        size = None
        if path.suffix.lower() != ".svg":
            size = _pillow_size(path)
        if size:
            width, height = size
            image_format = path.suffix.lower().lstrip(".") or "unknown"
            source = "pillow"
        else:
            record["error"] = str(exc)
            record["display_width"] = FALLBACK_WIDTH
            record["rule"] = "fallback"
            return record

    pixel_width = int(round(width))
    pixel_height = int(round(height))

    # 优先用版面占比：能还原图片在原始文档中的相对大小
    frac = _layout_frac(path)
    if frac is not None:
        display = compute_layout_width(frac, pixel_width)
        if display is not None:
            record.update({
                "format": image_format,
                "size_source": source,
                "pixel_width": pixel_width,
                "pixel_height": pixel_height,
                "display_width": display,
                "rule": "layout",
                "page_frac": round(frac, 4),
                "layout_source": str(path.parent / LAYOUT_NAME),
            })
            return record

    display, rule = compute_width(pixel_width, pixel_height)
    record.update({
        "format": image_format,
        "size_source": source,
        "pixel_width": pixel_width,
        "pixel_height": pixel_height,
        "display_width": display,
        "rule": rule,
    })
    return record


def main():
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    if len(sys.argv) < 2:
        print(json.dumps(
            {"error": "用法: python img_size.py <图片路径> [更多图片路径...]"},
            ensure_ascii=False,
            indent=2,
        ))
        return 2
    images = [collect(arg) for arg in sys.argv[1:]]
    result = {
        "count": len(images),
        "config": {
            "content_width": CONTENT_WIDTH,
            "max_width": MAX_WIDTH,
            "max_height": MAX_HEIGHT,
            "min_width": MIN_WIDTH,
            "min_layout_width": MIN_LAYOUT_WIDTH,
            "layout_scale": LAYOUT_SCALE,
            "round_step": ROUND_STEP,
            "fallback_width": FALLBACK_WIDTH,
            "layout_file": LAYOUT_NAME,
        },
        "images": images,
    }
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if all(item["rule"] not in ("missing", "fallback") for item in images) else 1


if __name__ == "__main__":
    sys.exit(main())
