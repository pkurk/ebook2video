#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""05_visuals.py — 分镜 → 1920x1080 视觉图（PNG），保留每场中间结果。

支持：title / timeline / number / arithmetic / algebra / geometry / book_crop / summary
"""

from __future__ import annotations

import argparse
import math
import os
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

import ebook_common as ec
import image_gateway

W, H = 1920, 1080
BG_TOP = (12, 18, 26)
BG_BOTTOM = (22, 30, 40)
TEXT = (242, 237, 227)
MUTED = (168, 176, 184)
GOLD = (232, 180, 90)
BLUE = (96, 165, 250)
LINE = (70, 82, 96)
CARD = (28, 38, 50)
FONT = r"C:\Windows\Fonts\msyh.ttc"
FONT_BD = r"C:\Windows\Fonts\msyhbd.ttc"
BOOK_NAME = ""


def font(size: int, bold: bool = False):
    return ImageFont.truetype(FONT_BD if bold else FONT, size)


def canvas() -> Image.Image:
    image = Image.new("RGB", (W, H), BG_TOP)
    draw = ImageDraw.Draw(image)
    for y in range(H):
        t = y / H
        color = tuple(int(BG_TOP[i] * (1 - t) + BG_BOTTOM[i] * t) for i in range(3))
        draw.line([(0, y), (W, y)], fill=color)
    return image


def wrap(draw: ImageDraw.ImageDraw, text: str, fnt, max_width: int) -> list[str]:
    lines, current = [], ""
    for char in text:
        if draw.textlength(current + char, font=fnt) <= max_width:
            current += char
        else:
            lines.append(current)
            current = char
    if current:
        lines.append(current)
    return lines


def header(draw: ImageDraw.ImageDraw, scene: dict) -> None:
    draw.text((80, 42), BOOK_NAME, font=font(24), fill=MUTED)
    draw.text((80, 78), scene["title"], font=font(34, True), fill=TEXT)
    draw.line([(80, 132), (W - 80, 132)], fill=LINE, width=2)
    draw.text((W - 260, 44), scene["id"], font=font(24), fill=GOLD)


def footer(draw: ImageDraw.ImageDraw, scene: dict) -> None:
    pages = scene.get("source_pages") or [0, 0]
    draw.text((80, H - 56), f"原书页 {pages[0]}–{pages[1]}", font=font(22), fill=MUTED)
    draw.text((W - 330, H - 56), "ebook2video · 样片", font=font(22), fill=MUTED)


def card(draw, box, radius=18):
    draw.rounded_rectangle(box, radius=radius, fill=CARD, outline=LINE, width=2)


def draw_title(scene: dict) -> Image.Image:
    image = canvas()
    draw = ImageDraw.Draw(image)
    v = scene["visual"]
    draw.text((120, 170), v.get("kicker", ""), font=font(30), fill=MUTED)
    title_font = font(92, True)
    draw.text((120, 300), v["title"], font=title_font, fill=TEXT)
    draw.line([(124, 440), (760, 440)], fill=GOLD, width=6)
    draw.text((120, 500), v.get("subtitle", ""), font=font(44), fill=GOLD)
    body_font = font(30)
    lines = wrap(draw, scene["narration"], body_font, W - 240)
    for i, line in enumerate(lines[:3]):
        draw.text((120, 640 + i * 42), line + ("…" if i == 2 and len(lines) > 3 else ""),
                  font=body_font, fill=MUTED)
    footer(draw, scene)
    return image


def draw_timeline(scene: dict) -> Image.Image:
    image = canvas()
    draw = ImageDraw.Draw(image)
    header(draw, scene)
    v = scene["visual"]
    draw.text((110, 190), v["title"], font=font(46, True), fill=TEXT)
    y = 560
    draw.line([(160, y), (W - 160, y)], fill=LINE, width=4)
    events = v["events"]
    step = (W - 320) / max(1, len(events) - 1)
    for i, event in enumerate(events):
        x = 160 + step * i
        draw.ellipse([(x - 14, y - 14), (x + 14, y + 14)], fill=GOLD)
        draw.text((x - 50, y - 110), event["year"], font=font(34, True), fill=GOLD)
        lines = wrap(draw, event["text"], font(28), 220)
        for j, line in enumerate(lines[:2]):
            draw.text((x - 90, y + 50 + j * 38), line, font=font(28), fill=TEXT)
    footer(draw, scene)
    return image


def draw_number(scene: dict) -> Image.Image:
    image = canvas()
    draw = ImageDraw.Draw(image)
    header(draw, scene)
    v = scene["visual"]
    draw.text((110, 190), v["title"], font=font(46, True), fill=TEXT)
    labels = v["columns"]
    digits = v["digits"]
    box_w, gap = 380, 90
    start_x = (W - (box_w * 3 + gap * 2)) // 2
    for i in range(3):
        x = start_x + i * (box_w + gap)
        card(draw, (x, 320, x + box_w, 660))
        draw.text((x + 24, 344), labels[i], font=font(26), fill=MUTED)
        draw.text((x + 130, 440), digits[i], font=font(120, True), fill=GOLD)
        if i < 2:
            draw.text((x + box_w + 18, 470), "→", font=font(56, True), fill=BLUE)
    note = v.get("note", "")
    card(draw, (180, 760, W - 180, 890))
    draw.text((220, 800), note, font=font(32), fill=TEXT)
    footer(draw, scene)
    return image


def draw_arithmetic(scene: dict) -> Image.Image:
    image = canvas()
    draw = ImageDraw.Draw(image)
    header(draw, scene)
    v = scene["visual"]
    draw.text((110, 190), v["title"], font=font(46, True), fill=TEXT)
    cards = v["cards"]
    width = 440
    gap = (W - 220 - width * 3) // 2
    for i, item in enumerate(cards):
        x = 110 + i * (width + gap)
        card(draw, (x, 300, x + width, 650))
        draw.text((x + 40, 350), item["symbol"], font=font(100, True), fill=GOLD)
        draw.text((x + 40, 520), item["text"], font=font(30), fill=TEXT)
    card(draw, (180, 740, W - 180, 880))
    draw.text((220, 785), v.get("note", ""), font=font(30), fill=TEXT)
    footer(draw, scene)
    return image


def draw_algebra(scene: dict) -> Image.Image:
    image = canvas()
    draw = ImageDraw.Draw(image)
    header(draw, scene)
    v = scene["visual"]
    draw.text((110, 190), v["title"], font=font(46, True), fill=TEXT)
    steps = v["steps"]
    box_w, gap = 390, 60
    for i, step in enumerate(steps[:4]):
        x = 90 + i * (box_w + gap)
        y = 300 + (40 if i % 2 else 0)
        card(draw, (x, y, x + box_w, y + 330))
        draw.text((x + 30, y + 26), f"0{i + 1}", font=font(56, True), fill=GOLD)
        lines = wrap(draw, step, font(28), box_w - 60)
        for j, line in enumerate(lines[:4]):
            draw.text((x + 30, y + 130 + j * 40), line, font=font(28), fill=TEXT)
    card(draw, (180, 760, W - 180, 880))
    draw.text((220, 800), v.get("note", ""), font=font(30), fill=TEXT)
    footer(draw, scene)
    return image


def draw_geometry(scene: dict) -> Image.Image:
    image = canvas()
    draw = ImageDraw.Draw(image)
    header(draw, scene)
    v = scene["visual"]
    draw.text((110, 190), v["title"], font=font(46, True), fill=TEXT)
    ox, oy = 420, 760
    ax, ay = 860, 760
    bx, by = 420, 380
    draw.line([(ox, oy), (ax, ay)], fill=GOLD, width=6)
    draw.line([(ox, oy), (bx, by)], fill=GOLD, width=6)
    draw.line([(ax, ay), (bx, by)], fill=BLUE, width=6)
    draw.rectangle([(ox, oy - 24), (ox + 24, oy)], outline=MUTED, width=3)
    draw.text((ax - 10, ay + 16), "a", font=font(34, True), fill=TEXT)
    draw.text((ox - 44, (oy + by) // 2), "b", font=font(34, True), fill=TEXT)
    draw.text(((ax + bx) // 2 + 10, (ay + by) // 2 - 50), "c", font=font(34, True), fill=TEXT)
    card(draw, (1050, 360, 1740, 720))
    draw.text((1100, 420), v.get("formula", ""), font=font(64, True), fill=GOLD)
    lines = wrap(draw, v.get("note", ""), font(30), 600)
    for i, line in enumerate(lines[:4]):
        draw.text((1100, 540 + i * 44), line, font=font(30), fill=TEXT)
    footer(draw, scene)
    return image


def load_page_image(project: Path, printed_page: int) -> Image.Image | None:
    pages = ec.load_json(project / "source" / "pages.json")["pages"]
    for page in pages:
        if page["printed_page"] == printed_page:
            path = project / page["image"]
            if path.exists():
                return Image.open(path).convert("RGB")
    return None


def draw_book_crop(scene: dict, project: Path) -> Image.Image:
    image = canvas()
    draw = ImageDraw.Draw(image)
    header(draw, scene)
    v = scene["visual"]
    page = load_page_image(project, int(v.get("page", 1)))
    if page:
        width, height = page.size
        x0, y0, x1, y1 = v.get("crop", [0.1, 0.1, 0.9, 0.9])
        crop = page.crop((int(width * x0), int(height * y0), int(width * x1), int(height * y1)))
        target_h = 760
        target_w = int(crop.width * target_h / crop.height)
        crop = crop.resize((target_w, target_h), Image.LANCZOS)
        px, py = 980, 200
        draw.rounded_rectangle((px - 16, py - 16, px + target_w + 16, py + target_h + 16),
                               radius=10, fill=(240, 238, 230))
        image.paste(crop, (px, py))
        draw.rectangle((px, py, px + target_w, py + target_h), outline=GOLD, width=3)
    draw.text((110, 230), v.get("caption", ""), font=font(40, True), fill=TEXT)
    bullets = v.get("bullets", [])
    for i, bullet in enumerate(bullets[:3]):
        y = 380 + i * 140
        draw.ellipse([(110, y + 12), (134, y + 36)], fill=GOLD)
        lines = wrap(draw, bullet, font(30), 700)
        for j, line in enumerate(lines[:3]):
            draw.text((160, y + j * 42), line, font=font(30), fill=TEXT)
    footer(draw, scene)
    return image


def draw_bullets(scene: dict) -> Image.Image:
    image = canvas()
    draw = ImageDraw.Draw(image)
    header(draw, scene)
    v = scene["visual"]
    draw.text((110, 190), v.get("title", scene["title"]), font=font(46, True), fill=TEXT)
    bullets = v.get("bullets", [])
    for i, bullet in enumerate(bullets[:3]):
        y = 300 + i * 220
        card(draw, (120, y, W - 120, y + 180))
        draw.rounded_rectangle((120, y, 138, y + 180), radius=8, fill=GOLD)
        draw.text((180, y + 32), f"0{i + 1}", font=font(42, True), fill=GOLD)
        lines = wrap(draw, bullet, font(34), 1450)
        for j, line in enumerate(lines[:3]):
            draw.text((290, y + 34 + j * 48), line, font=font(34), fill=TEXT)
    footer(draw, scene)
    return image


def draw_summary(scene: dict) -> Image.Image:
    image = canvas()
    draw = ImageDraw.Draw(image)
    header(draw, scene)
    v = scene["visual"]
    draw.text((110, 190), v["title"], font=font(46, True), fill=TEXT)
    bullets = v["bullets"]
    for i, bullet in enumerate(bullets[:4]):
        x = 130 + (i % 2) * 840
        y = 320 + (i // 2) * 260
        card(draw, (x, y, x + 760, y + 200))
        draw.text((x + 36, y + 32), f"0{i + 1}", font=font(40, True), fill=GOLD)
        lines = wrap(draw, bullet, font(32), 640)
        for j, line in enumerate(lines[:3]):
            draw.text((x + 120, y + 42 + j * 44), line, font=font(32), fill=TEXT)
    footer(draw, scene)
    return image


def draw_image(scene, project: Path, args) -> Image.Image:
    visual = scene["visual"]
    prompt = visual.get("prompt") or scene["title"]
    raw = project / "work" / f"{scene['id']}_image_raw.png"
    access_id = args.image_access_id or os.environ.get("REXWIT_ACCESS_ID", "")
    access_key = args.image_access_key or os.environ.get("REXWIT_ACCESS_KEY", "")
    user = args.image_user or os.environ.get("REXWIT_USER", "")
    try:
        image_gateway.generate_image(
            prompt=prompt, out=raw, model=args.image_model, ratio=args.image_ratio,
            access_id=access_id, access_key=access_key, user=user,
            api_base=args.image_base, quality=args.image_quality,
            poll_timeout=args.image_poll_timeout,
        )
        src = Image.open(raw).convert("RGB")
        # cover 裁切到 16:9
        scale = max(W / src.width, H / src.height)
        src = src.resize((int(src.width * scale) + 1, int(src.height * scale) + 1), Image.LANCZOS)
        left = (src.width - W) // 2
        top = (src.height - H) // 2
        image = src.crop((left, top, left + W, top + H))
        draw = ImageDraw.Draw(image, "RGBA")
        # 底部压暗，保证标题可读
        for i in range(380):
            alpha = int(215 * i / 380)
            draw.rectangle((0, H - 380 + i, W, H - 380 + i + 1), fill=(8, 12, 18, alpha))
        draw.text((90, H - 260), scene["title"], font=font(50, True), fill=TEXT)
        draw.text((92, H - 185), f"《{BOOK_NAME}》 · 原书页 {scene.get('source_pages', [''])[0]}",
                  font=font(26), fill=MUTED)
        draw.text((92, H - 130), scene.get("subtitle", "")[:70], font=font(26), fill=GOLD)
        return image
    except Exception as exc:  # noqa: BLE001
        ec.log(f"[生图] {scene['id']} 失败，回退分条图：{exc}")
        return draw_bullets(scene)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="渲染分镜视觉图")
    parser.add_argument("project")
    image_gateway.add_arguments(parser)
    args = parser.parse_args(argv)

    project = Path(args.project).expanduser().resolve()
    dirs = ec.project_dirs(project)
    storyboard = ec.load_json(dirs["work"] / "storyboard.json")
    global BOOK_NAME
    BOOK_NAME = storyboard.get("book") or ""
    if args.image_provider == "rexwit":
        ec.log(f"[生图] provider=rexwit｜model={args.image_model}｜"
               f"access_id={'已设置' if (args.image_access_id or os.environ.get('REXWIT_ACCESS_ID')) else '未设置'}")
    for scene in storyboard["scenes"]:
        kind = scene["visual"]["type"]
        out = dirs["visuals"] / f"{scene['id']}.png"
        if kind == "image" and out.exists() and not args.image_force:
            ec.log(f"[生图] {scene['id']} 已存在，跳过（--image-force 可重生成）")
            continue
        if kind == "title":
            image = draw_title(scene)
        elif kind == "timeline":
            image = draw_timeline(scene)
        elif kind == "number":
            image = draw_number(scene)
        elif kind == "arithmetic":
            image = draw_arithmetic(scene)
        elif kind == "algebra":
            image = draw_algebra(scene)
        elif kind == "geometry":
            image = draw_geometry(scene)
        elif kind == "summary":
            image = draw_summary(scene)
        elif kind == "bullets":
            image = draw_bullets(scene)
        elif kind == "image":
            if args.image_provider == "rexwit":
                image = draw_image(scene, project, args)
            else:
                ec.log(f"[生图] {scene['id']} 未启用 --image-provider，回退分条图")
                image = draw_bullets(scene)
        else:
            image = draw_book_crop(scene, project)
        image.save(out)
        ec.log(f"[视觉] {scene['id']} {kind} → {out.name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
