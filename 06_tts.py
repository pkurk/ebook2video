#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""06_tts.py — 分镜旁白 → 逐场配音 + 时间轴 timing.json。

默认 edge-tts（联网），中文男声 zh-CN-YunxiNeural；也可换 Xiaoxiao。
"""

from __future__ import annotations

import argparse
import asyncio
from pathlib import Path

import ebook_common as ec


async def synth(text: str, voice: str, rate: str, mp3: Path) -> None:
    import edge_tts

    communicate = edge_tts.Communicate(text, voice, rate=rate)
    await communicate.save(str(mp3))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="逐场生成配音")
    parser.add_argument("project")
    parser.add_argument("--voice", default="zh-CN-YunxiNeural")
    parser.add_argument("--rate", default="+0%")
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--ffmpeg", default="")
    args = parser.parse_args(argv)

    project = Path(args.project).expanduser().resolve()
    dirs = ec.project_dirs(project)
    storyboard = ec.load_json(dirs["work"] / "storyboard.json")
    ffmpeg = ec.find_ffmpeg(args.ffmpeg)
    timing = []
    cursor = 0.0
    for scene in storyboard["scenes"]:
        seg_id = scene["id"]
        wav = dirs["audio"] / f"{seg_id}.wav"
        mp3 = dirs["audio"] / f"{seg_id}.mp3"
        if wav.exists() and wav.stat().st_size > 1024 and not args.force:
            duration = ec.probe_duration(ffmpeg, wav)
        else:
            asyncio.run(synth(scene["narration"], args.voice, args.rate, mp3))
            proc = ec.run([ffmpeg, "-hide_banner", "-loglevel", "error", "-y",
                           "-i", str(mp3), "-ar", "48000", "-ac", "1",
                           "-c:a", "pcm_s16le", str(wav)])
            if proc.returncode != 0 or not wav.exists():
                raise RuntimeError(f"TTS 转 wav 失败 {seg_id}: {(proc.stderr or '')[-300:]}")
            duration = ec.probe_duration(ffmpeg, wav)
        timing.append({
            "id": seg_id,
            "audio": str(wav.relative_to(project)),
            "duration": round(duration, 3),
            "start": round(cursor, 3),
            "end": round(cursor + duration, 3),
            "text": scene["narration"],
        })
        cursor += duration
        ec.log(f"[配音] {seg_id}｜{duration:.2f}s｜{scene['title']}")
    ec.save_json(dirs["work"] / "timing.json", {"total": round(cursor, 3), "scenes": timing})
    ec.log(f"[完成] 总时长 {cursor / 60:.1f} 分钟｜{dirs['audio']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
