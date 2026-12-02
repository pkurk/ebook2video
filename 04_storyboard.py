#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""04_storyboard.py — 讲解脚本 → 分镜 storyboard.json（视觉类型 + 时长 + 画面参数）。

本版本为第 1 章的确定性分镜：标题、时间线、六十进制、算术、代数、几何、书页、总结。
"""

from __future__ import annotations

import argparse
import re
from pathlib import Path

import ebook_common as ec
import image_gateway

VISUAL_BY_SECTION = {
    1: "title",
    2: "timeline",
    3: "number",
    4: "arithmetic",
    5: "algebra",
    6: "geometry",
    7: "book_crop",
    8: "summary",
}


def generic_spec(index: int, total: int, scene: dict, chapter: str, all_scenes: list[dict], book: str,
                 visual_style: str = "bullets") -> dict:
    title = re.sub(r"^第\s*[0-9一二三四五六七八九十百零]+\s*[章章]\s*", "", chapter).strip() or chapter
    if index == 0:
        return {"type": "title", "kicker": f"《{book}》",
                "title": title, "subtitle": scene["title"]}
    if index == total - 1:
        bullets = [item["title"] for item in all_scenes[-5:]]
        return {"type": "summary", "title": "本章小结", "bullets": bullets[:4]}
    bullets = list(scene.get("bullets") or [])
    if len(bullets) < 2:
        sentences = [s for s in re.split(r"(?<=[。！？])", scene["narration"]) if len(s) > 8]
        bullets = [s[:34] + ("…" if len(s) > 34 else "") for s in sentences[:3]]
    if len(bullets) < 2:
        bullets = [scene["title"], "从原文中提取要点", "用图示与讲解展开"]
    if visual_style in ("image", "mixed"):
        history_words = ("历史", "战争", "城市", "人物", "文明", "艺术", "建筑",
                         "国王", "宗教", "时代", "埃及", "希腊", "罗马", "文艺复兴",
                         "数学家", "学派", "金字塔", "神庙")
        choose_image = visual_style == "image" or any(
            word in (scene["title"] + scene["narration"][:120]) for word in history_words
        )
        if choose_image:
            prompt = (
                f"cinematic editorial illustration for a history-of-mathematics video, "
                f"scene: {scene['title']}; {scene['narration'][:220]}; "
                "historical accurate atmosphere, muted warm palette, no text, no letters, "
                "no formulas, no watermark, 16:9 composition"
            )
            return {"type": "image", "title": scene["title"], "prompt": prompt,
                    "bullets": bullets[:3]}
    return {"type": "bullets", "title": scene["title"], "bullets": bullets[:3]}


def spec_for(section_number: int, scene: dict, book: str) -> dict:
    kind = VISUAL_BY_SECTION.get(section_number, "book_crop")
    first_page = scene["source_pages"][0]
    if kind == "title":
        return {"type": "title", "kicker": f"《{book}》",
                "title": "美索不达米亚的数学", "subtitle": "没有零的文明，怎么计数？"}
    if kind == "timeline":
        return {"type": "timeline", "title": "从苏美尔到亚历山大", "events": [
            {"year": "前 3000", "text": "苏美尔城邦"},
            {"year": "前 1700", "text": "汉谟拉比"},
            {"year": "前 540", "text": "波斯统治"},
            {"year": "前 330", "text": "亚历山大"},
        ]}
    if kind == "number":
        return {"type": "number", "title": "六十进制：位置决定大小", "base": 60,
                "columns": ["60² = 3600", "60", "1"], "digits": ["1", "10", "1"],
                "note": "同一个记号，换一个位置，数值就完全不同。"}
    if kind == "arithmetic":
        return {"type": "arithmetic", "title": "只用两种基本记号", "cards": [
            {"symbol": "1", "text": "单位记号"},
            {"symbol": "10", "text": "十的记号"},
            {"symbol": "60", "text": "进位到六十"},
        ], "note": "加减法 = 增加或去掉记号；乘法 = 拆分后再相加。"}
    if kind == "algebra":
        return {"type": "algebra", "title": "巴比伦的代数：一套解题程序", "steps": [
            "给出一个实际问题",
            "把问题化成方程",
            "用固定步骤求未知数",
            "得到数值答案",
        ], "note": "他们不写符号公式，但掌握了一套可重复的算法。"}
    if kind == "geometry":
        return {"type": "geometry", "title": "几何：化为代数问题", "formula": "a² + b² = c²",
                "labels": ["a", "b", "c"], "note": "面积、体积按固定法则计算；图形粗糙，公式也可能有误。"}
    if kind == "summary":
        return {"type": "summary", "title": "这一章留下了什么", "bullets": [
            "六十进制与位值记数",
            "程序化的代数解题",
            "几何依赖代数与经验法则",
            "为希腊数学准备了材料",
        ]}
    if kind == "book_crop":
        return {"type": "bullets", "title": "数学用在哪些地方", "bullets": [
            "土地丈量、工程与税收",
            "商业交换与利息计算",
            "几何多为实用法则",
        ]}
    return {"type": "bullets", "title": scene["title"], "bullets": ["内容要点一", "内容要点二", "内容要点三"]}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="生成分镜")
    parser.add_argument("project")
    parser.add_argument("--chars-per-second", type=float, default=4.2)
    parser.add_argument("--min-duration", type=float, default=8.0)
    image_gateway.add_arguments(parser)
    args = parser.parse_args(argv)

    project = Path(args.project).expanduser().resolve()
    dirs = ec.project_dirs(project)
    script = ec.load_json(dirs["work"] / "script.json")
    scenes = []
    legacy = "美索不达米亚" in script["chapter"]
    for index, scene in enumerate(script["scenes"]):
        duration = max(args.min_duration, round(scene["chars"] / args.chars_per_second, 1))
        visual = (spec_for(scene["section_number"], scene, script["book"]) if legacy
                  else generic_spec(index, len(script["scenes"]), scene,
                                    script["chapter"], script["scenes"], script["book"],
                                    args.visual_style))
        scenes.append({
            **scene,
            "duration": duration,
            "subtitle": scene["narration"][:60] + ("…" if len(scene["narration"]) > 60 else ""),
            "visual": visual,
        })
    chapter_title = re.sub(r"^第\s*[0-9一二三四五六七八九十百零]+\s*[章章]\s*", "", script["chapter"]).strip()
    number_match = re.search(r"第\s*(\d+)", script["chapter"])
    number = int(number_match.group(1)) if number_match else 1
    storyboard = {
        "book": script["book"],
        "chapter": script["chapter"],
        "episode": f"EP{number:02d} {chapter_title}",
        "scenes": scenes,
        "estimated_seconds": sum(scene["duration"] for scene in scenes),
    }
    ec.save_json(dirs["work"] / "storyboard.json", storyboard)
    ec.log(f"[分镜] {len(scenes)} 场｜预计 {storyboard['estimated_seconds'] / 60:.1f} 分钟")
    for scene in scenes:
        ec.log(f"  {scene['id']} {scene['visual']['type']}｜{scene['duration']}s｜{scene['title']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
