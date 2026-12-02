#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""03_script.py — 大纲 + OCR 文本 → 中文讲解脚本 script.json / script.md。

默认是"忠实抽取"模式：从每节正文抽取 2–4 句，做轻量改写与转场，
不自由发挥，保证内容可回溯到原书页码。
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
from pathlib import Path

import ebook_common as ec
import llm_client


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


def rewrite_llm(book: str, chapter: str, section: dict, body: str,
                index: int, total: int, provider: str, base: str, model: str,
                api_key: str, mode: str, thinking: str, timeout: int, retries: int) -> dict:
    prompt = f"""你是中文知识类视频的口播作者。请根据下面原书内容，改写成一段适合视频讲解的中文口播。

要求：
1. 只能使用原文中出现的事实、数字、人名、结论，不得补充原文没有的信息；
2. 不要编造公式、实验、年代；
3. 语言口语化、自然，像老师在镜头前讲解；
4. 数字、年份、算式必须原样保留，不要自行计算、改写或“修正”；原文没有的数字不要出现；
5. 180-240 个汉字，不要标题、不要 Markdown；
6. 如果这是本章第一节，可以用一句话点出书名和章节；否则直接讲内容；
7. 同时给出 2-4 条分条要点，每条不超过 34 字。

只输出严格 JSON：
{{"narration": "...", "bullets": ["...", "..."]}}

书名：{book}
章节：{chapter}
小节：{section['title']}
原书页：{section['start_page']}-{section['end_page']}
是否本章第一节：{"是" if index == 0 else "否"}
是否本章最后一节：{"是" if index == total - 1 else "否"}

原文：
{body[:2200]}
"""
    raw = llm_client.chat(prompt, provider, base, model, api_key,
                          mode=mode, thinking=thinking, timeout=timeout, retries=retries)
    text = raw.strip()
    match = re.search(r"\{.*\}", text, re.S)
    if match:
        try:
            data = json.loads(match.group(0))
            narration = str(data.get("narration") or "").strip()
            bullets = [str(b).strip() for b in (data.get("bullets") or []) if str(b).strip()]
            if narration:
                return {"narration": narration, "bullets": bullets[:4]}
        except json.JSONDecodeError:
            pass
    # 模型没按 JSON 输出时，把正文当旁白，要点从旁白里拆
    narration = re.sub(r"^(好的|当然|以下是)[^。！？]{0,30}[：:]\s*", "", text).strip()
    sentences = [s for s in re.split(r"(?<=[。！？])", narration) if len(s) > 8]
    return {"narration": narration, "bullets": [s[:34] for s in sentences[:3]]}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="生成讲解脚本")
    parser.add_argument("project")
    parser.add_argument("--limit-chars", type=int, default=240, help="单场旁白上限字数")
    llm_client.add_arguments(parser, rewrite=True)
    args = parser.parse_args(argv)

    project = Path(args.project).expanduser().resolve()
    dirs = ec.project_dirs(project)
    outline = ec.load_json(dirs["work"] / "outline.json")
    pages_data = ec.load_json(dirs["source"] / "pages.json")
    pages = pages_data["pages"]
    by_printed = {page["printed_page"]: page for page in pages}
    skip_titles = {section["title"] for section in outline["sections"]}
    provider, llm_base, llm_model, llm_key = llm_client.resolve(args)
    cache_path = dirs["work"] / "script_llm.json"
    cache = ec.load_json(cache_path).get("items", {}) if cache_path.exists() else {}
    if args.rewrite_llm:
        ec.log(f"[LLM] 改写口播：{provider}｜{llm_model}")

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
        bullets = []
        source = "extractive"
        if args.rewrite_llm:
            key = hashlib.sha1((body + section["title"] + str(index)).encode("utf-8")).hexdigest()
            cached = cache.get(key)
            if cached and not args.force_llm:
                narration = cached["narration"]
                bullets = cached.get("bullets", [])
                source = "llm-cache"
            else:
                try:
                    result = rewrite_llm(
                        outline.get("book", ""), outline["chapter"], section, body,
                        index, len(outline["sections"]), provider, llm_base, llm_model,
                        llm_key, args.api_mode, args.api_thinking,
                        args.llm_timeout, args.llm_retries,
                    )
                    candidate = re.sub(r"\s+", "", result["narration"])
                    if 60 <= len(candidate) <= 900:
                        narration = candidate
                        bullets = result.get("bullets", [])
                        source = "llm"
                        cache[key] = {"narration": narration, "bullets": bullets,
                                      "provider": provider, "model": llm_model}
                        ec.log(f"[LLM] S{index + 1:02d} 改写完成：{len(narration)} 字")
                    else:
                        ec.log(f"[LLM] S{index + 1:02d} 输出长度异常，保留抽取稿")
                except Exception as exc:  # noqa: BLE001
                    ec.log(f"[LLM] S{index + 1:02d} 失败，回退抽取稿：{exc}")
        scenes.append({
            "id": f"S{index + 1:02d}",
            "section_number": section["number"],
            "title": section["title"],
            "narration": narration,
            "bullets": bullets,
            "source": source,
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
    if args.rewrite_llm:
        ec.save_json(cache_path, {"provider": provider, "model": llm_model, "items": cache})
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
