#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""02_outline.py — 从 OCR 页文本抽章节小节，生成讲解大纲 outline.json。

示例：
    python 02_outline.py "projects\\古今数学思想_第一册" ^
      --chapter "第一章 美索不达米亚的数学" --max-sections 8
"""

from __future__ import annotations

import argparse
import re
from pathlib import Path

import ebook_common as ec

HEAD_RE = re.compile(r"^\s*(\d{1,2})\s*[。.、]\s*(.+?)\s*$")
TRAIL_PAGE_RE = re.compile(r"[\s\.\-—]*(\d{1,3}|[ivxlcdmIVXLCDM]{1,5})\s*$")


def clean_title(text: str) -> str:
    text = re.sub(r"\s+", "", text).strip()
    text = TRAIL_PAGE_RE.sub("", text).strip(" .。、·-—,，")
    return text[:40]


def parse_toc_titles(project: Path, chapter_number: int = 1) -> dict[int, str]:
    toc_path = project / "source" / "toc_pages.json"
    if not toc_path.exists():
        return {}
    titles: dict[int, str] = {}
    active = None
    data = ec.load_json(toc_path)
    for page in data.get("pages", []):
        text = (project / page["text"]).read_text(encoding="utf-8")
        for line in text.splitlines():
            line = line.strip()
            chapter_match = re.match(r"^第\s*(\d{1,2})\s*[.．]?\s*[章童]\s*(.*)$", line)
            if chapter_match:
                active = int(chapter_match.group(1))
                if active > chapter_number:
                    return titles
                continue
            if active != chapter_number:
                continue
            match = re.match(r"^(\d{1,2})\s*[\.．、,，]\s*(.+)$", line)
            if not match:
                continue
            number = int(match.group(1))
            title = match.group(2)
            title = re.sub(r"[\.·…\s]{2,}\d{1,3}\s*$", "", title)
            title = re.sub(r"[.·…\s]+\d{1,3}\s*$", "", title).strip(" .。、·…-—")
            if title and re.search(r"[\u4e00-\u9fffA-Za-z]", title) and number not in titles:
                titles[number] = title[:40]
    return titles


def extract_sections(pages: list[dict], project: Path, max_sections: int) -> list[dict]:
    seen: dict[int, dict] = {}
    for page in pages:
        text = (project / page["text"]).read_text(encoding="utf-8")
        for line in text.splitlines():
            match = HEAD_RE.match(line.strip())
            if not match:
                continue
            number = int(match.group(1))
            title = clean_title(match.group(2))
            if not title or len(title) < 2 or not re.search(r"[\u4e00-\u9fffA-Za-z]", title):
                continue
            if number in seen:
                continue
            seen[number] = {
                "number": number,
                "title": title,
                "start_page": page["printed_page"],
                "pdf_start_page": page["pdf_page"],
            }
    sections = [seen[key] for key in sorted(seen)]
    # 去掉明显误识别：标题包含过多标点或“目录”
    sections = [s for s in sections if "目录" not in s["title"]]
    if len(sections) < 3:
        # 回退：按页均分
        count = min(max_sections, max(1, len(pages)))
        step = max(1, len(pages) // count)
        sections = []
        for index in range(count):
            chunk = pages[index * step:(index + 1) * step] if index < count - 1 else pages[index * step:]
            if not chunk:
                continue
            sections.append({
                "number": index + 1,
                "title": f"第 {index + 1} 节",
                "start_page": chunk[0]["printed_page"],
                "pdf_start_page": chunk[0]["pdf_page"],
            })
    sections = sections[:max_sections]
    for index, section in enumerate(sections):
        end = sections[index + 1]["start_page"] - 1 if index + 1 < len(sections) else pages[-1]["printed_page"]
        section["end_page"] = max(section["start_page"], end)
    return sections


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="OCR 页文本 → 章节大纲")
    parser.add_argument("project")
    parser.add_argument("--chapter", default="")
    parser.add_argument("--max-sections", type=int, default=8)
    parser.add_argument("--chapter-number", type=int, default=1)
    parser.add_argument("--book-title", default="")
    args = parser.parse_args(argv)

    project = Path(args.project).expanduser().resolve()
    dirs = ec.project_dirs(project)
    pages_data = ec.load_json(dirs["source"] / "pages.json")
    pages = pages_data["pages"]
    book_info_path = dirs["source"] / "book.json"
    book_title = args.book_title
    if not book_title and book_info_path.exists():
        book_title = ec.load_json(book_info_path).get("title", "")
    book_title = book_title or "未命名书籍"
    sections = extract_sections(pages, project, args.max_sections)
    toc_titles = parse_toc_titles(project, args.chapter_number)
    for section in sections:
        if section["number"] in toc_titles:
            section["title"] = toc_titles[section["number"]]
    chapter = args.chapter or (pages[0] and "第一章 美索不达米亚的数学") or "未命名章节"
    outline = {
        "book": book_title,
        "chapter": chapter,
        "pdf_start_page": pages[0]["pdf_page"],
        "pdf_end_page": pages[-1]["pdf_page"],
        "printed_range": [pages[0]["printed_page"], pages[-1]["printed_page"]],
        "sections": sections,
    }
    ec.save_json(dirs["work"] / "outline.json", outline)
    ec.log(f"[大纲] {chapter}｜{len(sections)} 节")
    for section in sections:
        ec.log(f"  {section['number']}. {section['title']}（印刷页 {section['start_page']}-{section['end_page']}）")
    ec.log(f"已写入：{dirs['work'] / 'outline.json'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
