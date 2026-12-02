#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""collect_outputs.py — 把各章 output/*.mp4 汇总到书目录下的统一 output。

示例：
    python collect_outputs.py "projects\\古今数学思想_第一册"
    python collect_outputs.py "projects\\数学沉思录_..." --move
"""

from __future__ import annotations

import argparse
import shutil
from pathlib import Path

import ebook_common as ec


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="汇总各章成片")
    parser.add_argument("project", help="书目录，例如 projects/某本书")
    parser.add_argument("--move", action="store_true", help="复制后删除各章原文件（默认只复制）")
    args = parser.parse_args(argv)

    project = Path(args.project).expanduser().resolve()
    if not project.is_dir():
        ec.eprint(f"[错误] 找不到目录：{project}")
        return 2
    target = project / "output"
    target.mkdir(parents=True, exist_ok=True)
    clips = sorted(project.glob("ch*/output/*.mp4"))
    if not clips:
        ec.eprint("[提示] 没有找到 ch*/output/*.mp4")
        return 0
    for clip in clips:
        out = target / clip.name
        if out.exists() and out.resolve() != clip.resolve():
            out = target / f"{clip.parent.parent.name}_{clip.name}"
        shutil.copy2(clip, out)
        ec.log(f"[汇总] {clip.relative_to(project)} → {out.relative_to(project)}")
        if args.move:
            clip.unlink(missing_ok=True)
    ec.log(f"[完成] {len(clips)} 个成片 → {target}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
