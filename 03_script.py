#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""03_script.py — 大纲 + OCR 文本 → 中文讲解脚本 script.json / script.md。

默认是"忠实抽取"模式：从每节正文抽取 2–4 句，做轻量改写与转场，
不自由发挥，保证内容可回溯到原书页码。
"""

from __future__ import annotations

import argparse
import re
from pathlib import Path

import ebook_common as ec


def clean_text(text: str) -> str:
    text = text.replace("．", "。").replace("，", "，").replace("；", "；")
    text = re.sub(r"(?<=[\u4e00-\u9fff])\.(?=[\u4e00-\u9fff])", "。", text)
    text = re.sub(r"[ \t]+", "", text)
    text = re.sub(r"\n+", "\n", text)
    return text


def page_paragraphs(project: Path, page: dict, skip_titles: set[str],
                    section_number: int, first_page: bool) -> list[str]:
    raw = (project / page["text"]).read_text(encoding="utf-8")
    raw_lines = raw.splitlines()
    has_heading = first_page and any(
        re.match(rf"^{section_number}\s*[。.、]\s*", line.strip()) for line in raw_lines
    )
    lines = []
    started = (not first_page) or (not has_heading)
    for line in raw_lines:
        text = clean_text(line.strip())
        if not text:
            continue
        if not started:
            if re.match(rf"^{section_number}\s*[。.、]\s*", text):
                started = True
            continue
        if re.fullmatch(r"[\dIVXLCDMivxlcdm\.\-—\s]+", text):
            continue
        if "第1章" in text and "美索" in text:
            continue
        if "美索不达米亚的数学" in text and len(text) < 30:
            continue
        if text in skip_titles:
            continue
        if re.match(r"^\d{1,2}\s*[。.、]\s*", text) and len(text) < 45:
            continue
        lines.append(text)
    joined = "".join(lines)
    paragraphs = re.split(r"(?<=[。！？])", joined)
    return [p.strip() for p in paragraphs if len(p.strip()) >= 8]


def pick_sentences(paragraphs: list[str], limit: int = 260) -> str:
    selected: list[str] = []
    total = 0
    for sentence in paragraphs:
        if total + len(sentence) > limit and selected:
            break
        selected.append(sentence)
        total += len(sentence)
        if total >= limit * 0.75:
            break
    return "".join(selected)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="生成讲解脚本")
    parser.add_argument("project")
    parser.add_argument("--limit-chars", type=int, default=240, help="单场旁白上限字数")
    args = parser.parse_args(argv)

    project = Path(args.project).expanduser().resolve()
    dirs = ec.project_dirs(project)
    outline = ec.load_json(dirs["work"] / "outline.json")
    pages_data = ec.load_json(dirs["source"] / "pages.json")
    pages = pages_data["pages"]
    by_printed = {page["printed_page"]: page for page in pages}
    skip_titles = {section["title"] for section in outline["sections"]}

    scenes = []
    for index, section in enumerate(outline["sections"]):
        paragraphs: list[str] = []
        for printed in range(section["start_page"], section["end_page"] + 1):
            page = by_printed.get(printed)
            if page:
                paragraphs.extend(page_paragraphs(
                    project, page, skip_titles, section["number"],
                    printed == section["start_page"],
                ))
        body = pick_sentences(paragraphs, args.limit_chars).strip()
        if not body:
            ec.log(f"[跳过] 第 {section['number']} 节没有可用正文：{section['title']}")
            continue
        chapter = outline["chapter"]
        label_match = re.match(r"^(第\s*[0-9一二三四五六七八九十百零]+\s*[章章])", chapter)
        chapter_label = label_match.group(1) if label_match else chapter
        chapter_title = re.sub(r"^第\s*[0-9一二三四五六七八九十百零]+\s*[章章]\s*", "", chapter).strip()
        if index == 0:
            book_title = outline.get("book") or "本书"
            narration = f"《{book_title}》，{chapter_label}，{chapter_title}。{body}"
        elif index == len(outline["sections"]) - 1:
            narration = f"{body}这一章就讲到这里，下一章继续。"
        else:
            narration = body
        narration = re.sub(r"\s+", "", narration)
        narration = narration.replace("？。", "？").replace("。。", "。").replace("，。", "。")
        scenes.append({
            "id": f"S{index + 1:02d}",
            "section_number": section["number"],
            "title": section["title"],
            "narration": narration,
            "source_pages": [section["start_page"], section["end_page"]],
            "chars": len(narration),
        })

    if not scenes:
        raise SystemExit("没有可用的讲解正文（OCR/EPUB 文本为空）")
    script = {
        "book": outline["book"],
        "chapter": outline["chapter"],
        "scenes": scenes,
        "total_chars": sum(scene["chars"] for scene in scenes),
    }
    ec.save_json(dirs["work"] / "script.json", script)
    md = [f"# {outline['chapter']}｜讲解脚本", ""]
    for scene in scenes:
        md += [f"## {scene['id']} {scene['title']}", "",
               f"> 原书页：{scene['source_pages'][0]}–{scene['source_pages'][1]}｜{scene['chars']} 字", "",
               scene["narration"], ""]
    (dirs["work"] / "script.md").write_text("\n".join(md), encoding="utf-8")
    ec.log(f"[脚本] {len(scenes)} 场｜共 {script['total_chars']} 字")
    for scene in scenes:
        ec.log(f"  {scene['id']} {scene['title']}｜{scene['chars']} 字")
    ec.log(f"已写入：{dirs['work'] / 'script.json'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
