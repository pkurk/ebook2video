#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""ebook_common.py — ebook2video 公共工具：路径、JSON、ffmpeg、时长、SRT、日志。"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
FFMPEG_CANDIDATES = (
    ROOT / "tools" / "ffmpeg_safe" / "ffmpeg.exe",
    ROOT / "tools" / "ffmpeg" / "bin" / "ffmpeg.exe",
    Path(r"D:\DeepSeek_work\AIGC_prompt\tools\ffmpeg\bin\ffmpeg.exe"),
    Path(r"C:\AIGC_work\tools\ffmpeg\bin\ffmpeg.exe"),
    Path(r"C:\AIGC_work\tools\ffmpeg_safe\ffmpeg.exe"),
)


def find_ffmpeg(explicit: str = "") -> str:
    if explicit:
        return explicit
    env = os.environ.get("FFMPEG_BIN", "")
    if env and Path(env).exists():
        return env
    for candidate in FFMPEG_CANDIDATES:
        if candidate.exists():
            return str(candidate)
    found = shutil.which("ffmpeg")
    if found:
        return found
    raise RuntimeError("找不到 ffmpeg，可用 --ffmpeg 指定")


def run(cmd: list[str], timeout: int = 3600) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=timeout)


def probe_duration(ffmpeg: str, path: Path) -> float:
    proc = subprocess.run([ffmpeg, "-hide_banner", "-i", str(path)],
                          capture_output=True, text=True, encoding="utf-8", errors="replace")
    match = re.search(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)", proc.stderr or "")
    if not match:
        return 0.0
    h, m, s = match.groups()
    return int(h) * 3600 + int(m) * 60 + float(s)


def load_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def save_json(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def srt_time(seconds: float) -> str:
    ms = int(round(max(0.0, seconds) * 1000))
    h, rem = divmod(ms, 3600_000)
    m, rem = divmod(rem, 60_000)
    s, ms = divmod(rem, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def write_srt(items: list[dict], path: Path) -> None:
    lines = []
    for index, item in enumerate(items, start=1):
        lines += [str(index), f"{srt_time(item['start'])} --> {srt_time(item['end'])}",
                  item["text"].strip(), ""]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines), encoding="utf-8")


def project_dirs(project: Path) -> dict[str, Path]:
    dirs = {
        "root": project,
        "source": project / "source",
        "pages": project / "source" / "pages",
        "ocr": project / "source" / "ocr",
        "work": project / "work",
        "visuals": project / "assets" / "visuals",
        "audio": project / "assets" / "audio",
        "scenes": project / "assets" / "scenes",
        "output": project / "output",
    }
    for path in dirs.values():
        path.mkdir(parents=True, exist_ok=True)
    return dirs


def log(message: str) -> None:
    print(message, flush=True)


def clean_ocr_lines(lines: list[str]) -> str:
    import re as _re

    cleaned = []
    for line in lines:
        text = line.strip()
        if not text:
            continue
        cleaned.append(_re.sub(r"\s+", " ", text))
    return "\n".join(cleaned)


def ocr_page(image_path: Path) -> str:
    """RapidOCR 识别一页，按行合并。"""
    import numpy as np
    from PIL import Image
    from rapidocr_onnxruntime import RapidOCR

    image = Image.open(image_path).convert("RGB")
    result, _ = RapidOCR()(np.array(image))
    if not result:
        return ""
    items = []
    for box, text, score in result:
        ys = [point[1] for point in box]
        xs = [point[0] for point in box]
        items.append((sum(ys) / 4, sum(xs) / 4, str(text)))
    items.sort(key=lambda item: (item[0], item[1]))
    lines = []
    for y, x, text in items:
        if lines and abs(y - lines[-1][0]) < 14:
            lines[-1][1].append((x, text))
        else:
            lines.append([y, [(x, text)]])
    merged = []
    for _, parts in lines:
        parts.sort(key=lambda part: part[0])
        merged.append("".join(part[1] for part in parts))
    return clean_ocr_lines(merged)


def eprint(*args, **kwargs) -> None:
    print(*args, file=sys.stderr, **kwargs)
