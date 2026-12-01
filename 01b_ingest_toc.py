#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""01b_ingest_toc.py — 单独 OCR 目录页，供 02_outline 校正小节标题。

示例：
    python 01b_ingest_toc.py "ebook\\古今数学思想  （第一册）.pdf" ^
      --project "projects\\古今数学思想_第一册" --pages "1-4"
"""

from __future__ import annotations

import argparse
from pathlib import Path

import ebook_common as ec


def parse_pages(text: str, total: int) -> list[int]:
    pages: list[int] = []
    for part in text.split(","):
        part = part.strip()
        if not part:
            continue
        if "-" in part:
            a, b = part.split("-", 1)
            pages.extend(range(int(a), int(b) + 1))
        else:
            pages.append(int(part))
    return [p for p in pages if 1 <= p <= total]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="OCR 目录页")
    parser.add_argument("pdf")
    parser.add_argument("--project", required=True)
    parser.add_argument("--pages", default="1-4")
    parser.add_argument("--dpi", type=int, default=200)
    args = parser.parse_args(argv)

    import pymupdf

    pdf = Path(args.pdf).expanduser().resolve()
    project = Path(args.project).expanduser().resolve()
    dirs = ec.project_dirs(project)
    toc_dir = dirs["source"] / "toc"
    toc_dir.mkdir(parents=True, exist_ok=True)
    doc = pymupdf.open(pdf)
    pages = parse_pages(args.pages, doc.page_count)
    entries = []
    for page_number in pages:
        image_path = toc_dir / f"page_{page_number:04d}.png"
        pix = doc[page_number - 1].get_pixmap(dpi=args.dpi)
        pix.save(str(image_path))
        text = ec.ocr_page(image_path)
        text_path = toc_dir / f"page_{page_number:04d}.txt"
        text_path.write_text(text, encoding="utf-8")
        entries.append({
            "pdf_page": page_number,
            "image": str(image_path.relative_to(project)),
            "text": str(text_path.relative_to(project)),
        })
        ec.log(f"[目录] PDF {page_number}：{len(text)} 字")
    doc.close()
    ec.save_json(dirs["source"] / "toc_pages.json", {"pages": entries})
    ec.log(f"已写入：{dirs['source'] / 'toc_pages.json'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
