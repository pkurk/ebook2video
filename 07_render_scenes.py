#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""07_render_scenes.py — 视觉图 + 配音 → 每场 mp4。"""

from __future__ import annotations

import argparse
from pathlib import Path

import ebook_common as ec


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="逐场渲染视频")
    parser.add_argument("project")
    parser.add_argument("--fps", type=int, default=30)
    parser.add_argument("--tail", type=float, default=0.5, help="每场结尾留白秒数")
    parser.add_argument("--ffmpeg", default="")
    args = parser.parse_args(argv)

    project = Path(args.project).expanduser().resolve()
    dirs = ec.project_dirs(project)
    storyboard = ec.load_json(dirs["work"] / "storyboard.json")
    timing = {item["id"]: item for item in ec.load_json(dirs["work"] / "timing.json")["scenes"]}
    ffmpeg = ec.find_ffmpeg(args.ffmpeg)
    for scene in storyboard["scenes"]:
        seg_id = scene["id"]
        image = dirs["visuals"] / f"{seg_id}.png"
        audio = dirs["audio"] / f"{seg_id}.wav"
        out = dirs["scenes"] / f"{seg_id}.mp4"
        if not image.exists() or not audio.exists():
            raise RuntimeError(f"缺少素材：{seg_id}")
        duration = timing[seg_id]["duration"] + args.tail
        vf = f"scale=1920:1080:force_original_aspect_ratio=decrease,pad=1920:1080:(ow-iw)/2:(oh-ih)/2,format=yuv420p,fade=t=in:st=0:d=0.25"
        proc = ec.run([
            ffmpeg, "-hide_banner", "-loglevel", "error", "-y",
            "-loop", "1", "-framerate", str(args.fps), "-i", str(image),
            "-i", str(audio),
            "-af", f"apad=pad_dur={args.tail:.2f}",
            "-t", f"{duration:.3f}", "-vf", vf,
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "18",
            "-c:a", "aac", "-b:a", "160k", "-ar", "48000", "-ac", "2",
            "-shortest", str(out),
        ])
        if proc.returncode != 0:
            raise RuntimeError(f"渲染失败 {seg_id}: {(proc.stderr or '')[-400:]}")
        ec.log(f"[场景] {seg_id}｜{duration:.1f}s → {out.name}")
    ec.log(f"[完成] {dirs['scenes']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
