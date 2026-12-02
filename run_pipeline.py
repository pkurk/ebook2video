#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""run_pipeline.py — ebook2video 全流程（分步脚本串联，中间结果全部保留）。

示例：
    python run_pipeline.py ^
      --pdf "ebook\\古今数学思想  （第一册）.pdf" ^
      --project "projects\\古今数学思想_第一册" ^
      --start-page 6 --end-page 20 --printed-start 1 ^
      --toc-pages 1-4 --chapter "第一章 美索不达米亚的数学"
"""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

import ebook_common as ec
import llm_client
import image_gateway

STEPS = [
    ("02", "02_outline.py"),
    ("03", "03_script.py"),
    ("04", "04_storyboard.py"),
    ("05", "05_visuals.py"),
    ("06", "06_tts.py"),
    ("07", "07_render_scenes.py"),
    ("08", "08_assemble.py"),
]


def run(script: str, args: list[str]) -> None:
    ec.log(f"\n===== {script} =====")
    proc = subprocess.run([sys.executable, str(ec.ROOT / script), *args], cwd=ec.ROOT)
    if proc.returncode != 0:
        raise SystemExit(f"{script} 失败：{proc.returncode}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="ebook2video 全流程")
    parser.add_argument("--pdf", required=True)
    parser.add_argument("--project", required=True)
    parser.add_argument("--start-page", type=int, default=6)
    parser.add_argument("--end-page", type=int, default=20)
    parser.add_argument("--printed-start", type=int, default=1)
    parser.add_argument("--toc-pages", default="1-4")
    parser.add_argument("--chapter", default="")
    parser.add_argument("--book-title", default="")
    parser.add_argument("--collect-dir", default="")
    llm_client.add_arguments(parser, rewrite=True)
    image_gateway.add_arguments(parser)
    parser.add_argument("--voice", default="zh-CN-YunxiNeural")
    parser.add_argument("--dpi", type=int, default=150)
    parser.add_argument("--force-ingest", action="store_true")
    parser.add_argument("--skip-toc", action="store_true")
    args = parser.parse_args(argv)

    project = Path(args.project).expanduser()
    if not project.is_absolute():
        project = ec.ROOT / project
    dirs = ec.project_dirs(project)
    if not args.skip_toc and (args.force_ingest or not (dirs["source"] / "toc_pages.json").exists()):
        run("01b_ingest_toc.py", [args.pdf, "--project", str(project), "--pages", args.toc_pages])
    if args.force_ingest or not (dirs["source"] / "pages.json").exists():
        run("01_ingest_pdf.py", [
            args.pdf, "--project", str(project),
            "--start-page", str(args.start_page), "--end-page", str(args.end_page),
            "--printed-start", str(args.printed_start), "--dpi", str(args.dpi),
            "--book-title", args.book_title or Path(args.pdf).stem,
        ])
    chapter_args = ["--chapter", args.chapter] if args.chapter else []
    if args.book_title:
        chapter_args += ["--book-title", args.book_title]
    run("02_outline.py", [str(project), *chapter_args])
    run("03_script.py", [str(project), *llm_client.cli_args(args)])
    run("04_storyboard.py", [str(project), "--visual-style", args.visual_style])
    run("05_visuals.py", [str(project), *image_gateway.cli_args(args)])
    run("06_tts.py", [str(project), "--voice", args.voice])
    run("07_render_scenes.py", [str(project)])
    assemble_args = [str(project)]
    if args.collect_dir:
        assemble_args += ["--collect-dir", args.collect_dir]
    run("08_assemble.py", assemble_args)
    ec.log("\n[完成] 全流程结束")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
