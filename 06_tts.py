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
    parser.add_argument("--retries", type=int, default=3)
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
        text = (scene.get("narration") or "").strip()
        if not text:
            ec.log(f"[跳过] {seg_id} 旁白为空，生成静音占位")
            ec.run([ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-f", "lavfi",
                    "-i", "anullsrc=r=48000:cl=mono", "-t", "1.5",
                    "-c:a", "pcm_s16le", str(wav)])
            duration = ec.probe_duration(ffmpeg, wav)
        elif wav.exists() and wav.stat().st_size > 4096 and not args.force:
            duration = ec.probe_duration(ffmpeg, wav)
        else:
            ok = False
            for attempt in range(1, args.retries + 1):
                try:
                    asyncio.run(synth(text, args.voice, args.rate, mp3))
                    if not mp3.exists() or mp3.stat().st_size < 2048:
                        raise RuntimeError("返回的 mp3 为空或过小")
                    proc = ec.run([ffmpeg, "-hide_banner", "-loglevel", "error", "-y",
                                   "-i", str(mp3), "-ar", "48000", "-ac", "1",
                                   "-c:a", "pcm_s16le", str(wav)])
                    if proc.returncode == 0 and wav.exists() and wav.stat().st_size > 4096:
                        ok = True
                        break
                    raise RuntimeError((proc.stderr or "wav 为空")[-200:])
                except Exception as exc:  # noqa: BLE001
                    ec.log(f"[重试] {seg_id} 第 {attempt} 次失败：{exc}")
                    mp3.unlink(missing_ok=True)
                    wav.unlink(missing_ok=True)
            if not ok:
                ec.log(f"[警告] {seg_id} TTS 多次失败，生成静音占位")
                ec.run([ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-f", "lavfi",
                        "-i", "anullsrc=r=48000:cl=mono", "-t",
                        f"{max(1.5, len(text) / 4.2):.2f}", "-c:a", "pcm_s16le", str(wav)])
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
