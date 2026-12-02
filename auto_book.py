#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""auto_book.py — 只给电子书路径，自动按章生成视频。

支持：
    PDF（有书签用书签；扫描版自动 OCR 目录页）
    EPUB（按 spine/nav 章节，自动生成"文字页图"供现有视觉流程使用）
    AZW3 / MOBI（调用 Calibre ebook-convert 转 EPUB）

示例：
    python auto_book.py "ebook\\古今数学思想  （第一册）.pdf" --detect-only
    python auto_book.py "ebook\\某本书.epub" --chapter-range 1-3
    python auto_book.py "ebook\\某本书.azw3" --voice zh-CN-YunxiNeural
"""

from __future__ import annotations

import argparse
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import ebook_common as ec
import llm_client
import image_gateway

CN_NUM = {"零": 0, "〇": 0, "一": 1, "二": 2, "三": 3, "四": 4, "五": 5,
          "六": 6, "七": 7, "八": 8, "九": 9}


def cn_to_int(text: str) -> int:
    if text.isdigit():
        return int(text)
    if "十" in text:
        left, _, right = text.partition("十")
        tens = CN_NUM.get(left, 1) if left else 1
        ones = CN_NUM.get(right, 0) if right else 0
        return tens * 10 + ones
    return CN_NUM.get(text, 0)


CHAPTER_RE = re.compile(r"^第\s*([0-9一二三四五六七八九十百零〇]{1,3})\s*[-—–~－]*\s*[.．]?\s*[章童]\s*(.*)$")


def run(script: str, args: list[str]) -> None:
    ec.log(f"\n===== {script} =====")
    proc = subprocess.run([sys.executable, str(ec.ROOT / script), *args], cwd=ec.ROOT)
    if proc.returncode != 0:
        raise SystemExit(f"{script} 失败：{proc.returncode}")


def resolve_ebook(raw: str) -> Path | None:
    path = Path(raw).expanduser()
    if path.exists():
        return path.resolve()
    # Windows 终端编码异常时，按书名模糊匹配 ebook/ 下的文件
    folder = ec.ROOT / "ebook"
    if not folder.exists():
        return None
    suffix = path.suffix.lower()
    candidates = [p for p in folder.iterdir() if p.is_file() and p.suffix.lower() == suffix]
    if len(candidates) == 1:
        ec.eprint(f"[提示] 输入路径不存在，使用唯一候选：{candidates[0].name}")
        return candidates[0]
    norm = re.sub(r"[\W_]+", "", path.stem)
    for candidate in candidates:
        if norm and norm in re.sub(r"[\W_]+", "", candidate.stem):
            ec.eprint(f"[提示] 输入路径不存在，按书名匹配：{candidate.name}")
            return candidate
    import difflib

    names = [c.stem for c in candidates]
    close = difflib.get_close_matches(path.stem, names, n=1, cutoff=0.3)
    if close:
        match = next(c for c in candidates if c.stem == close[0])
        ec.eprint(f"[提示] 输入路径不存在，按相似度匹配：{match.name}")
        return match
    return None


def find_manifest(ebook: Path) -> Path | None:
    """如果 books/<书名>/chapters.json 已存在且与书名匹配，优先用它。"""
    norm = re.sub(r"[\W_]+", "", ebook.stem)
    for path in sorted((ec.ROOT / "books").glob("*/chapters.json")):
        other = re.sub(r"[\W_]+", "", path.parent.name)
        if norm and (norm in other or other in norm):
            return path
    return None


FRONT_MATTER = ("版权信息", "版权声明", "目录", "译者序", "前言", "序言", "封面", "扉页", "致谢")


def is_front_matter(title: str) -> bool:
    text = re.sub(r"\s+", "", title)
    return any(word in text for word in FRONT_MATTER)


def safe_name(text: str) -> str:
    text = re.sub(r"^第\s*\d+\s*[章章]\s*", "", text).strip()
    text = re.sub(r'[\\/:*?"<>|\s]+', "_", text)
    return (text[:40] or "book")


def parse_range(text: str) -> tuple[int, int]:
    if "-" in text:
        a, b = text.split("-", 1)
        return int(a), int(b)
    return int(text), int(text)


# ---------------- PDF ----------------

def pdf_toc_chapters(pdf: Path, cache: Path, toc_pages: int = 8) -> list[dict]:
    import pymupdf

    doc = pymupdf.open(pdf)
    bookmarks = doc.get_toc()
    chapters = []
    if bookmarks:
        top = [item for item in bookmarks if item[0] == 1]
        for index, (_, title, page) in enumerate(top, start=1):
            if not re.search(r"第\s*\d+|章|chapter", title, re.I):
                continue
            chapters.append({"number": index, "title": title.strip(),
                             "printed_start": page, "printed_end": page})
        if len(chapters) >= 2:
            for i, chapter in enumerate(chapters):
                chapter["printed_end"] = (chapters[i + 1]["printed_start"] - 1
                                          if i + 1 < len(chapters) else doc.page_count)
            doc.close()
            return chapters
    # 扫描版：只 OCR 目录页（默认前 4 页），抓章标题 + 后续小节页号
    cache.mkdir(parents=True, exist_ok=True)
    found: dict[int, dict] = {}
    pending: dict | None = None
    for page_number in range(1, min(toc_pages, doc.page_count) + 1):
        image = cache / f"toc_{page_number:04d}.png"
        text = cache / f"toc_{page_number:04d}.txt"
        if not image.exists():
            doc[page_number - 1].get_pixmap(dpi=200).save(str(image))
        if text.exists():
            raw = text.read_text(encoding="utf-8")
        else:
            raw = ec.ocr_page(image)
            text.write_text(raw, encoding="utf-8")
        for line in raw.splitlines():
            line = line.strip()
            # OCR 常把“第十一章”识别成“第十--章”
            line = re.sub(r"十[-—–~－]+章", "十一章", line)
            match = CHAPTER_RE.match(line)
            if match:
                number = cn_to_int(match.group(1))
                rest = match.group(2).strip()
                page_match = re.search(r"(\d{1,3})\s*$", rest)
                title = re.sub(r"[.·…\s]*\d{1,3}\s*$", "", rest).strip(" .。、·…-—,，：:")
                title = re.sub(r"[·\"“”*]+", "", title)
                title = re.sub(r"[，,]{2,}", "，", title)
                title = re.sub(r"^[：:、\s]+", "", title)
                if title and number not in found:
                    start = int(page_match.group(1)) if page_match else 0
                    previous = max([c["printed_start"] for c in found.values()] or [0])
                    if number == 1 and not start:
                        start = 1
                    pending = {"number": number, "title": f"第{number}章 {title}",
                               "printed_start": start}
                    if start and start > previous:
                        found[number] = pending
                        pending = None
                continue
            # 章标题页号缺失/明显错误时，用该章第一小节的页号补
            if pending:
                section = re.match(r"^\d{1,2}\s*[.．、]\s*.+?(\d{1,3})\s*$", line)
                if section:
                    start = int(section.group(1))
                    previous = max([c["printed_start"] for c in found.values()] or [0])
                    if start > previous:
                        pending["printed_start"] = start
                        found[pending["number"]] = pending
                        pending = None
    doc.close()
    chapters = [found[k] for k in sorted(found)]
    if len(chapters) < 2:
        return []
    for i, chapter in enumerate(chapters):
        start = chapter["printed_start"] or (chapters[i - 1]["printed_start"] + 1 if i else 1)
        chapter["printed_start"] = start
        chapter["printed_end"] = (chapters[i + 1]["printed_start"] - 1
                                  if i + 1 < len(chapters) and chapters[i + 1]["printed_start"]
                                  else start)
    return chapters


def detect_pdf_offset(pdf: Path, chapters: list[dict], cache: Path, scan: int = 40,
                      toc_pages: int = 8) -> int:
    """找第 1 章标题在正文中的 PDF 页，返回 printed_start=1 对应的偏移。"""
    import pymupdf

    if not chapters:
        return 0
    first = chapters[0]
    title = re.sub(r"\s+", "", re.sub(r"^第\s*[0-9一二三四五六七八九十百零〇]+\s*[章童]\s*", "", first["title"]))
    needle = title[:12]
    number = int(first.get("number") or 1)
    cn = "一二三四五六七八九十"[number - 1] if 1 <= number <= 10 else str(number)
    markers = [f"第{cn}章", f"第{number}章"]
    doc = pymupdf.open(pdf)
    # 目录页之后开始找正文第一章，避免把目录页当正文
    for page_number in range(toc_pages + 1, min(scan, doc.page_count) + 1):
        image = cache / f"scan_{page_number:04d}.png"
        text = cache / f"scan_{page_number:04d}.txt"
        if text.exists():
            raw = text.read_text(encoding="utf-8")
        elif image.exists():
            raw = ec.ocr_page(image)
            text.write_text(raw, encoding="utf-8")
        else:
            doc[page_number - 1].get_pixmap(dpi=150).save(str(image))
            raw = ec.ocr_page(image)
            text.write_text(raw, encoding="utf-8")
        plain = re.sub(r"[\s\.·…—\-]+", "", raw)
        if (needle and needle in plain) or any(marker in plain for marker in markers):
            doc.close()
            return page_number - first["printed_start"]
    doc.close()
    return 0


def detect_pdf(pdf: Path, cache: Path, toc_pages: int = 8) -> dict:
    chapters = pdf_toc_chapters(pdf, cache, toc_pages)
    if not chapters:
        raise RuntimeError("无法从 PDF 目录/书签识别章节；可先用 run_book.py + 手写 chapters.json")
    offset = detect_pdf_offset(pdf, chapters, cache, toc_pages=toc_pages)
    import pymupdf
    total = pymupdf.open(pdf).page_count
    last_end = total - offset
    chapters[-1]["printed_end"] = max(chapters[-1]["printed_start"], last_end)
    return {"book": pdf.stem, "printed_offset": offset,
            "total_pdf_pages": total, "chapters": chapters}


# ---------------- EPUB ----------------

def strip_html(html: str) -> str:
    from bs4 import BeautifulSoup

    soup = BeautifulSoup(html, "html.parser")
    for tag in soup(["script", "style", "nav"]):
        tag.decompose()
    text = soup.get_text("\n")
    lines = [re.sub(r"\s+", " ", line).strip() for line in text.splitlines()]
    return "\n".join(line for line in lines if line)


def epub_chapters(epub_path: Path) -> list[dict]:
    import ebooklib
    from ebooklib import epub as epub_lib

    book = epub_lib.read_epub(str(epub_path))
    toc_titles: dict[str, str] = {}
    try:
        def walk(items):
            for item in items:
                if isinstance(item, tuple):
                    section, children = item
                    if hasattr(section, "href"):
                        toc_titles[section.href.split("#")[0]] = section.title
                    walk(children)
                elif hasattr(item, "href"):
                    toc_titles[item.href.split("#")[0]] = item.title
        walk(book.toc)
    except Exception:
        pass
    items = list(book.get_items_of_type(ebooklib.ITEM_DOCUMENT))
    if book.spine:
        order = {entry[0]: index for index, entry in enumerate(book.spine)}
        items.sort(key=lambda item: order.get(item.id, 9999))
    docs = [item for item in items
            if item.id != "nav" and "nav" not in item.file_name.lower()]
    spine_index = {item.file_name: index for index, item in enumerate(docs)}

    def top_entries(nodes):
        result = []
        for node in nodes:
            if isinstance(node, tuple):
                section, children = node
                if hasattr(section, "href"):
                    result.append(section)
            elif hasattr(node, "href"):
                result.append(node)
        return result

    if book.toc:
        entries = []
        for node in top_entries(book.toc):
            href = (getattr(node, "href", "") or "").split("#")[0]
            if href in spine_index:
                entries.append((spine_index[href], getattr(node, "title", "") or href, href))
        entries.sort()
        if len(entries) >= 2:
            chapters = []
            for i, (start, title, href) in enumerate(entries):
                end = entries[i + 1][0] if i + 1 < len(entries) else len(docs)
                text = "\n".join(
                    strip_html(item.get_content().decode("utf-8", errors="replace"))
                    for item in docs[start:end]
                )
                if len(text.strip()) < 20:
                    continue
                chapters.append({"number": len(chapters) + 1, "title": title,
                                 "text": text, "file": href})
            if chapters:
                return chapters

    chapters = []
    for index, item in enumerate(docs, start=1):
        text = strip_html(item.get_content().decode("utf-8", errors="replace"))
        if len(text) < 20:
            continue
        title = toc_titles.get(item.file_name) or f"第{index}章 {Path(item.file_name).stem}"
        chapters.append({"number": len(chapters) + 1, "title": title,
                         "text": text, "file": item.file_name})
    return chapters


def epub_book_title(epub_path: Path) -> str:
    from ebooklib import epub as epub_lib

    try:
        book = epub_lib.read_epub(str(epub_path))
        return (book.get_metadata("DC", "title") or [("",)])[0][0] or epub_path.stem
    except Exception:
        return epub_path.stem


def render_text_pages(project: Path, chapter_title: str, text: str, book_title: str) -> list[dict]:
    from PIL import Image, ImageDraw, ImageFont

    pages_dir = project / "source" / "pages"
    ocr_dir = project / "source" / "ocr"
    pages_dir.mkdir(parents=True, exist_ok=True)
    ocr_dir.mkdir(parents=True, exist_ok=True)
    font_path = r"C:\Windows\Fonts\msyh.ttc"
    body = ImageFont.truetype(font_path, 30)
    title_font = ImageFont.truetype(r"C:\Windows\Fonts\msyhbd.ttc", 44)
    per_page = 1150
    chunks = [text[i:i + per_page] for i in range(0, len(text), per_page)] or [""]
    pages = []
    for page_number, chunk in enumerate(chunks, start=1):
        image = Image.new("RGB", (1240, 1754), (250, 248, 242))
        draw = ImageDraw.Draw(image)
        draw.text((90, 70), chapter_title, font=title_font, fill=(40, 40, 40))
        draw.line([(90, 140), (1150, 140)], fill=(180, 170, 150), width=3)
        y = 180
        for line in chunk.splitlines():
            while line:
                draw.text((90, y), line[:38], font=body, fill=(35, 35, 35))
                line = line[38:]
                y += 42
                if y > 1650:
                    break
        draw.text((90, 1690), f"- {page_number} / {len(chunks)} -", font=body, fill=(120, 120, 120))
        image_path = pages_dir / f"page_{page_number:04d}.png"
        image.save(image_path)
        text_path = ocr_dir / f"page_{page_number:04d}.txt"
        text_path.write_text(chunk, encoding="utf-8")
        pages.append({"pdf_page": page_number, "printed_page": page_number,
                      "image": str(image_path.relative_to(project)),
                      "text": str(text_path.relative_to(project)), "chars": len(chunk)})
    ec.save_json(project / "source" / "book.json", {"title": book_title, "source": "epub"})
    ec.save_json(project / "source" / "pages.json", {
        "source": "epub", "pages": pages, "dpi": 0,
        "start_page": 1, "end_page": len(pages),
    })
    return pages


def run_epub_chapter(project: Path, chapter: dict, voice: str, book_title: str,
                     collect_dir: Path | None = None, llm_args: list[str] | None = None,
                     image_args: list[str] | None = None) -> None:
    render_text_pages(project, chapter["title"], chapter["text"], book_title)
    run("02_outline.py", [str(project), "--chapter", chapter["title"], "--chapter-number", "1"])
    run("03_script.py", [str(project), *(llm_args or [])])
    run("04_storyboard.py", [str(project), *(image_args or [])])
    run("05_visuals.py", [str(project), *(image_args or [])])
    run("06_tts.py", [str(project), "--voice", voice])
    run("07_render_scenes.py", [str(project)])
    assemble_args = [str(project)]
    if collect_dir is not None:
        assemble_args += ["--collect-dir", str(collect_dir)]
    run("08_assemble.py", assemble_args)


# ---------------- main ----------------

def convert_with_calibre(ebook: Path, out_dir: Path) -> Path:
    exe = shutil.which("ebook-convert")
    if not exe:
        for candidate in (r"C:\Program Files\Calibre2\ebook-convert.exe",):
            if Path(candidate).exists():
                exe = candidate
                break
    if not exe:
        raise RuntimeError("AZW3/MOBI 需要 Calibre 的 ebook-convert；请安装 Calibre 或先手动转 EPUB")
    target = out_dir / f"{ebook.stem}.epub"
    target.parent.mkdir(parents=True, exist_ok=True)
    proc = ec.run([exe, str(ebook), str(target)], timeout=3600)
    if proc.returncode != 0 or not target.exists():
        raise RuntimeError(f"Calibre 转换失败：{(proc.stderr or '')[-400:]}")
    return target


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="电子书 → 按章视频")
    parser.add_argument("ebook")
    parser.add_argument("--voice", default="zh-CN-YunxiNeural")
    parser.add_argument("--chapter-range", default="")
    parser.add_argument("--toc-pages", type=int, default=8, help="PDF 前面多少页当目录页扫描")
    parser.add_argument("--projects-root", default="projects")
    parser.add_argument("--detect-only", action="store_true")
    parser.add_argument("--force", action="store_true")
    llm_client.add_arguments(parser, rewrite=True)
    image_gateway.add_arguments(parser)
    parser.add_argument("--include-front-matter", action="store_true",
                        help="保留版权/目录/前言等前置内容（默认跳过）")
    args = parser.parse_args(argv)

    ebook = resolve_ebook(args.ebook)
    if ebook is None:
        ec.eprint(f"[错误] 找不到：{args.ebook}")
        ec.eprint("提示：可以用 Python 自动取路径，例如：")
        ec.eprint('  $book = Get-ChildItem "ebook\\*.azw3" | Select-Object -First 1 -ExpandProperty FullName')
        ec.eprint('  python auto_book.py $book')
        return 2
    suffix = ebook.suffix.lower()
    book = safe_name(ebook.stem)
    root = ec.ROOT / args.projects_root / book
    root.mkdir(parents=True, exist_ok=True)

    if suffix in (".azw3", ".mobi", ".azw"):
        converted = convert_with_calibre(ebook, ec.ROOT / "books" / book)
        ebook = converted
        suffix = ".epub"

    if suffix == ".pdf":
        existing = find_manifest(ebook)
        if existing and not args.force:
            manifest = ec.load_json(existing)
            manifest_path = existing
            ec.log(f"[章节] 使用已有章节目录：{existing}")
        else:
            cache = ec.ROOT / "books" / book / "toc_cache"
            manifest = detect_pdf(ebook, cache, args.toc_pages)
            manifest_path = ec.ROOT / "books" / book / "chapters.json"
            ec.save_json(manifest_path, manifest)
        ec.log(f"[章节] {len(manifest['chapters'])} 章｜PDF 偏移 {manifest['printed_offset']}")
        for chapter in manifest["chapters"]:
            ec.log(f"  {chapter['number']}. {chapter['title']}｜印刷页 {chapter['printed_start']}-{chapter['printed_end']}")
        if args.detect_only:
            return 0
        range_args = ["--chapter-range", args.chapter_range] if args.chapter_range else []
        run("run_book.py", ["--pdf", str(ebook), "--book", book,
                            "--chapters", str(manifest_path), "--voice", args.voice,
                            *range_args, *llm_client.cli_args(args),
                            *image_gateway.cli_args(args)])
        return 0

    if suffix == ".epub":
        chapters = epub_chapters(ebook)
        if not chapters:
            ec.eprint("[错误] EPUB 里没有识别到章节")
            return 2
        if not args.include_front_matter:
            kept = [c for c in chapters if not is_front_matter(c["title"])]
            skipped = len(chapters) - len(kept)
            if skipped:
                ec.log(f"[过滤] 跳过 {skipped} 个前置章节（版权/目录/前言等）")
            chapters = kept
            for index, chapter in enumerate(chapters, start=1):
                chapter["number"] = index
        ec.log(f"[章节] {len(chapters)} 章")
        if args.detect_only:
            for chapter in chapters:
                ec.log(f"  {chapter['number']}. {chapter['title']}｜{len(chapter['text'])} 字")
            return 0
        start, end = parse_range(args.chapter_range) if args.chapter_range else (1, len(chapters))
        for chapter in chapters:
            if not (start <= chapter["number"] <= end):
                continue
            project = ec.ROOT / args.projects_root / book / f"ch{chapter['number']:02d}_{safe_name(chapter['title'])}"
            output = list((project / "output").glob("*.mp4")) if project.exists() else []
            if output and not args.force:
                ec.log(f"[跳过] 第 {chapter['number']} 章已存在")
                continue
            ec.log(f"\n########## EPUB 第 {chapter['number']} 章：{chapter['title']} ##########")
            run_epub_chapter(project, chapter, args.voice, epub_book_title(ebook),
                             root / "output", llm_client.cli_args(args),
                             image_gateway.cli_args(args))
        return 0

    ec.eprint(f"[错误] 暂不支持格式：{suffix}（支持 PDF / EPUB / AZW3 / MOBI）")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
