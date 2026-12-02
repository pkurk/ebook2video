#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""01_ingest_pdf.py — 扫描版 PDF → 页图 + OCR 文本（保留每页中间结果）。

示例：
    python 01_ingest_pdf.py "ebook\\古今数学思想  （第一册）.pdf" ^
      --project "projects\\古今数学思想_第一册" ^
      --start-page 6 --end-page 20 --printed-start 1 --dpi 150
"""

from __future__ import annotations

import argparse
import json
import re
import time
from pathlib import Path

import ebook_common as ec


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="PDF 页图 + OCR 文本")
    parser.add_argument("pdf")
    parser.add_argument("--project", default="")
    parser.add_argument("--book-title", default="", help="书名，用于旁白/画面；默认 PDF 文件名")
    parser.add_argument("--start-page", type=int, default=1, help="PDF 起始页，1-based")
    parser.add_argument("--end-page", type=int, default=0, help="PDF 结束页，0=到末尾")
    parser.add_argument("--printed-start", type=int, default=0, help="起始页对应的印刷页码")
    parser.add_argument("--dpi", type=int, default=150)
    parser.add_argument("--no-ocr", action="store_true")
    parser.add_argument("--limit", type=int, default=0)
    args = parser.parse_args(argv)

    import pymupdf

    pdf = Path(args.pdf).expanduser().resolve()
    project = Path(args.project).expanduser() if args.project else ec.ROOT / "projects" / pdf.stem
    dirs = ec.project_dirs(project)
    doc = pymupdf.open(pdf)
    total = doc.page_count
    start = max(1, args.start_page)
    end = args.end_page if args.end_page else total
    end = min(total, end)
    pages = []
    started = time.time()
    for pdf_page in range(start, end + 1):
        page = doc[pdf_page - 1]
        image_path = dirs["pages"] / f"page_{pdf_page:04d}.png"
        pix = page.get_pixmap(dpi=args.dpi)
        pix.save(str(image_path))
        text_path = dirs["ocr"] / f"page_{pdf_page:04d}.txt"
        if text_path.exists() and text_path.stat().st_size > 0:
            text = text_path.read_text(encoding="utf-8")
        elif args.no_ocr:
            text = page.get_text("text")
            text_path.write_text(text, encoding="utf-8")
        else:
            text = ec.ocr_page(image_path)
            text_path.write_text(text, encoding="utf-8")
        printed = args.printed_start + (pdf_page - start) if args.printed_start else pdf_page
        pages.append({
            "pdf_page": pdf_page,
            "printed_page": printed,
            "image": str(image_path.relative_to(project)),
            "text": str(text_path.relative_to(project)),
            "chars": len(text),
        })
        ec.log(f"[OCR] PDF {pdf_page} / 印刷 {printed}：{len(text)} 字｜{image_path.name}")
        if args.limit and len(pages) >= args.limit:
            break
    doc.close()
    ec.save_json(dirs["source"] / "book.json", {
        "title": args.book_title or pdf.stem,
        "pdf": str(pdf),
        "total_pages": total,
    })
    ec.save_json(dirs["source"] / "pages.json", {
        "pdf": str(pdf),
        "total_pages": total,
        "start_page": start,
        "end_page": end,
        "dpi": args.dpi,
        "pages": pages,
    })
    ec.log(f"[完成] {len(pages)} 页｜耗时 {time.time() - started:.1f}s")
    ec.log(f"页图：{dirs['pages']}")
    ec.log(f"OCR：{dirs['ocr']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
