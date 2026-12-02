#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""08_assemble.py — 拼接场景 + 字幕 + 可选 BGM，输出成片。"""

from __future__ import annotations

import argparse
import re
import shutil
from pathlib import Path

import ebook_common as ec


def split_subtitle(text: str, max_chars: int = 26) -> list[str]:
    chunks, current = [], ""
    for part in re.split(r"(?<=[。！？；，])", text):
        if not part:
            continue
        if len(current) + len(part) <= max_chars:
            current += part
        else:
            if current:
                chunks.append(current)
            current = part
    if current:
        chunks.append(current)
    return chunks


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="合成成片")
    parser.add_argument("project")
    parser.add_argument("--output", default="")
    parser.add_argument("--bgm", default="", help="背景音乐（可选）")
    parser.add_argument("--no-srt", action="store_true")
    parser.add_argument("--collect-dir", default="", help="把成片再复制到该书统一的 output 目录")
    parser.add_argument("--ffmpeg", default="")
    args = parser.parse_args(argv)

    project = Path(args.project).expanduser().resolve()
    dirs = ec.project_dirs(project)
    storyboard = ec.load_json(dirs["work"] / "storyboard.json")
    timing = {item["id"]: item for item in ec.load_json(dirs["work"] / "timing.json")["scenes"]}
    ffmpeg = ec.find_ffmpeg(args.ffmpeg)

    clips = []
    for scene in storyboard["scenes"]:
        clip = dirs["scenes"] / f"{scene['id']}.mp4"
        if not clip.exists():
            raise RuntimeError(f"缺少场景：{clip}")
        clips.append(clip)

    list_file = dirs["work"] / "concat.txt"
    list_file.write_text("\n".join(f"file '{p.resolve().as_posix()}'" for p in clips) + "\n",
                         encoding="utf-8")
    silent = dirs["work"] / "video_no_subs.mp4"
    proc = ec.run([ffmpeg, "-hide_banner", "-loglevel", "error", "-y",
                   "-f", "concat", "-safe", "0", "-i", str(list_file),
                   "-c", "copy", str(silent)])
    if proc.returncode != 0:
        raise RuntimeError(f"拼接失败：{(proc.stderr or '')[-400:]}")

    # 字幕时间轴按"实际场景时长"计算，避免每场 0.5s 留白造成漂移
    cursor = 0.0
    subs = []
    for scene in storyboard["scenes"]:
        clip = dirs["scenes"] / f"{scene['id']}.mp4"
        clip_dur = ec.probe_duration(ffmpeg, clip)
        audio_dur = timing[scene["id"]]["duration"]
        chunks = split_subtitle(scene["narration"])
        total_chars = max(1, sum(len(c) for c in chunks))
        local = 0.0
        for chunk in chunks:
            share = audio_dur * len(chunk) / total_chars
            subs.append({"start": cursor + local, "end": cursor + local + share, "text": chunk})
            local += share
        cursor += clip_dur
    episode = str(storyboard.get("episode") or "EP01")
    safe_episode = re.sub(r'[\\/:*?"<>|]', "_", episode)
    srt = dirs["work"] / f"{safe_episode}.srt"
    ec.write_srt(subs, srt)

    output = (Path(args.output).expanduser() if args.output
              else dirs["output"] / f"{safe_episode}.mp4")
    output.parent.mkdir(parents=True, exist_ok=True)
    cmd = [ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-i", str(silent)]
    if not args.no_srt:
        cmd += ["-i", str(srt), "-map", "0:v:0", "-map", "0:a:0", "-map", "1:s:0",
                "-c:v", "copy", "-c:a", "copy", "-c:s", "mov_text",
                "-metadata:s:s:0", "language=chi", str(output)]
    else:
        cmd += ["-c", "copy", str(output)]
    proc = ec.run(cmd)
    if proc.returncode != 0:
        raise RuntimeError(f"成片输出失败：{(proc.stderr or '')[-400:]}")
    ec.log(f"[成片] {output}｜{ec.probe_duration(ffmpeg, output) / 60:.1f} 分钟")
    if args.collect_dir:
        collect = Path(args.collect_dir).expanduser()
        collect.mkdir(parents=True, exist_ok=True)
        target = collect / output.name
        if target.resolve() == output.resolve():
            ec.log(f"[汇总] 已在统一目录：{target}")
        else:
            shutil.copy2(output, target)
            ec.log(f"[汇总] 已复制到：{target}")
    ec.log(f"[字幕] {srt}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
