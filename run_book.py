#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""run_book.py — 整本书按章批量生成讲解视频。

每章一个独立项目目录，中间结果全部保留：
    projects/<book>/ch01_.../source|work|assets|output

示例（先跑第 1–2 章）：
    python run_book.py ^
      --pdf "ebook\\古今数学思想  （第一册）.pdf" ^
      --book "古今数学思想_第一册" ^
      --chapters "books\\古今数学思想_第一册\\chapters.json" ^
      --chapter-range 1-2

全量（14 章，扫描版 OCR 会比较久）：
    python run_book.py ... --chapter-range 1-14
"""

from __future__ import annotations

import argparse
import re
import shutil
import subprocess
import sys
from pathlib import Path

import ebook_common as ec
import llm_client
import image_gateway


def run(script: str, args: list[str]) -> None:
    ec.log(f"\n===== {script} =====")
    proc = subprocess.run([sys.executable, str(ec.ROOT / script), *args], cwd=ec.ROOT)
    if proc.returncode != 0:
        raise SystemExit(f"{script} 失败：{proc.returncode}")


def safe_name(text: str) -> str:
    text = re.sub(r"^第\s*\d+\s*[章章]\s*", "", text).strip()
    text = re.sub(r'[\\/:*?"<>|\s]+', "_", text)
    return text[:40] or "chapter"


def parse_range(text: str) -> tuple[int, int]:
    if "-" in text:
        a, b = text.split("-", 1)
        return int(a), int(b)
    return int(text), int(text)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="按章批量生成")
    parser.add_argument("--pdf", required=True)
    parser.add_argument("--book", required=True)
    parser.add_argument("--chapters", default="")
    parser.add_argument("--projects-root", default="projects")
    parser.add_argument("--chapter-range", default="1-14")
    parser.add_argument("--voice", default="zh-CN-YunxiNeural")
    parser.add_argument("--dpi", type=int, default=150)
    parser.add_argument("--force", action="store_true", help="已存在成片也重跑")
    parser.add_argument("--skip-toc", action="store_true")
    llm_client.add_arguments(parser, rewrite=True)
    image_gateway.add_arguments(parser)
    args = parser.parse_args(argv)

    pdf = Path(args.pdf).expanduser()
    if not pdf.is_absolute():
        pdf = ec.ROOT / pdf
    chapters_path = Path(args.chapters).expanduser() if args.chapters else ec.ROOT / "books" / args.book / "chapters.json"
    if not chapters_path.is_absolute():
        chapters_path = ec.ROOT / chapters_path
    manifest = ec.load_json(chapters_path)
    offset = int(manifest.get("printed_offset", 5))
    total_pdf = int(manifest.get("total_pdf_pages", 0))

    start_ch, end_ch = parse_range(args.chapter_range)
    root = ec.ROOT / args.projects_root / args.book
    root_dirs = ec.project_dirs(root)

    if not args.skip_toc and (args.force or not (root_dirs["source"] / "toc_pages.json").exists()):
        run("01b_ingest_toc.py", [str(pdf), "--project", str(root), "--pages", "1-4"])

    for chapter in manifest["chapters"]:
        number = int(chapter["number"])
        if not (start_ch <= number <= end_ch):
            continue
        title = chapter["title"]
        printed_start = int(chapter["printed_start"])
        printed_end = int(chapter["printed_end"])
        pdf_start = printed_start + offset
        pdf_end = printed_end + offset
        if total_pdf:
            pdf_end = min(pdf_end, total_pdf)
        project = root / f"ch{number:02d}_{safe_name(title)}"
        dirs = ec.project_dirs(project)
        existing = list((project / "output").glob("*.mp4"))
        if existing and not args.force:
            ec.log(f"[跳过] 第 {number} 章已存在：{existing[0].name}")
            continue

        # 目录 OCR 复制到章项目，供 02 校正小节标题
        toc_src = root_dirs["source"] / "toc"
        if toc_src.exists():
            shutil.copytree(toc_src, dirs["source"] / "toc", dirs_exist_ok=True)
        toc_json = root_dirs["source"] / "toc_pages.json"
        if toc_json.exists():
            shutil.copy2(toc_json, dirs["source"] / "toc_pages.json")

        ec.log(f"\n########## 第 {number} 章：{title}｜印刷页 {printed_start}-{printed_end}｜PDF {pdf_start}-{pdf_end} ##########")
        run("01_ingest_pdf.py", [
            str(pdf), "--project", str(project),
            "--start-page", str(pdf_start), "--end-page", str(pdf_end),
            "--printed-start", str(printed_start), "--dpi", str(args.dpi),
            "--book-title", manifest.get("book", args.book),
        ])
        run("02_outline.py", [str(project), "--chapter", title, "--chapter-number", str(number)])
        run("03_script.py", [str(project), *llm_client.cli_args(args)])
        run("04_storyboard.py", [str(project), "--visual-style", args.visual_style])
        run("05_visuals.py", [str(project), *image_gateway.cli_args(args)])
        run("06_tts.py", [str(project), "--voice", args.voice])
        run("07_render_scenes.py", [str(project)])
        run("08_assemble.py", [str(project), "--collect-dir", str(root / "output")])
        ec.log(f"[完成] 第 {number} 章：{project / 'output'}")

    ec.log("\n[全部完成]")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
