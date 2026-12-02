#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""paper2video.py — 学术论文 → 中文讲解视频（以 Attention Is All You Need 为样板）。

本脚本是论文讲解的专用流水线：
    PDF → 场景脚本（背景/观点/实现/结果/影响/结论） → 图示 → 中文配音 → 成片

当前版本内置 1706.03762v7 的结构化讲解；其他论文可替换 SCENES 或后续接 LLM。
"""

from __future__ import annotations

import argparse
import asyncio
import math
import os
import re
import shutil
import subprocess
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

import ebook_common as ec

W, H = 1920, 1080
PAPER_HEADER = "论文精读 · Attention Is All You Need"
BG1, BG2 = (12, 18, 26), (24, 32, 42)
TEXT, MUTED, GOLD, BLUE, LINE = (242, 237, 227), (170, 178, 188), (232, 180, 90), (96, 165, 250), (70, 82, 96)
CARD = (28, 38, 50)
FONT = r"C:\Windows\Fonts\msyh.ttc"
FONT_BD = r"C:\Windows\Fonts\msyhbd.ttc"

SCENES = [
    {
        "id": "S01", "type": "title", "title": "Attention Is All You Need",
        "subtitle": "一篇论文，如何改变深度学习的底层结构",
        "meta": "Vaswani et al. · Google Brain / Research · 2017 · NeurIPS",
        "narration": "2017 年，八位来自 Google 的研究者发表了一篇论文，标题很直接：Attention Is All You Need。它提出了一种完全不用循环、也不用卷积的网络结构：Transformer。今天的大语言模型，几乎都站在这个结构之上。接下来，我们从背景、核心观点、实现、实验和影响，完整拆解这篇论文。",
        "pages": "1",
    },
    {
        "id": "S02", "type": "cards", "title": "背景：序列模型的两条老路",
        "cards": [
            {"head": "RNN / LSTM", "body": "按时间步依次计算，难以并行；长序列容易丢信息。"},
            {"head": "CNN", "body": "可以并行，但要堆很多层才能看到远距离关系。"},
            {"head": "Attention", "body": "此前多作为辅助模块，挂在 RNN 编码器-解码器上。"},
        ],
        "narration": "在 Transformer 之前，机器翻译和语言建模主要依赖循环神经网络，比如 LSTM，或者卷积网络。循环网络必须按时间步一个接一个算，训练时很难并行，序列一长，前面的信息也容易被稀释。卷积网络能并行，但想建立远距离依赖，需要堆很多层。注意力机制其实早就存在，只是通常作为 RNN 的辅助模块。这篇论文问了一个很激进的问题：如果不要循环、不要卷积，只保留注意力，会怎样？",
        "pages": "2",
    },
    {
        "id": "S03", "type": "compare", "title": "核心观点：把“顺序”从结构里拿掉",
        "left": {"head": "旧结构", "items": ["按位置递归", "难以并行", "长依赖路径长"]},
        "right": {"head": "Transformer", "items": ["每个位置直接看全句", "矩阵并行", "任意两位置一步可达"]},
        "narration": "Transformer 的核心，是把序列里的顺序计算拿掉。每一个位置，都直接和序列中所有位置建立联系，这就是自注意力。这样带来两个直接好处：第一，所有位置可以并行计算，训练效率大幅提高；第二，任意两个位置之间的路径长度变成常数，远距离依赖不再需要一步步传递。代价是，模型必须额外告诉每个词它在哪里，所以后面要加位置编码。",
        "pages": "2-3",
    },
    {
        "id": "S04", "type": "architecture", "title": "整体结构：编码器 + 解码器，各堆 6 层",
        "narration": "整体结构仍然是编码器-解码器。左边编码器由 6 个相同的层堆叠，每层包含多头自注意力和前馈网络；右边解码器也是 6 层，但多了一个对编码器输出的交叉注意力，并且用掩码保证生成时只能看到已经出现的词。每个子层外面都有残差连接和层归一化，保证深层网络能稳定训练。输入词先变成向量，再加上位置编码，进入这个堆叠结构。",
        "pages": "3",
    },
    {
        "id": "S05", "type": "attention", "title": "自注意力：Q、K、V 的一次加权求和",
        "formula": "Attention(Q, K, V) = softmax(QKᵀ / √dₖ) V",
        "narration": "自注意力可以拆成三个角色：Query、Key、Value。每个词生成一个查询向量 Q、一个键向量 K 和一个值向量 V。用 Q 和所有 K 做点积，得到这个词对每个位置的关注分数；除以根号 d_k 防止数值过大；softmax 归一化后，用这些权重对所有 V 加权求和。一句话概括：每个词都根据自己和别人的关系，重新组合出一份新的表示。",
        "pages": "4",
    },
    {
        "id": "S06", "type": "multihead", "title": "多头注意力：8 个视角同时看",
        "narration": "只看一种关系还不够。论文把注意力拆成 8 个头，每个头有自己的一组 Q、K、V 投影，可以关注不同的语言关系：有的头看语法，有的头看指代，有的头看位置。8 个头的结果拼接起来，再做一次线性变换，得到最终输出。论文里 d_model 是 512，每个头的维度是 64，8 个头刚好拼回 512 维。",
        "pages": "5",
    },
    {
        "id": "S07", "type": "training", "title": "实现细节：让这个结构真正训得起来",
        "cards": [
            {"head": "数据", "body": "WMT14 英德 450 万句对；英法 3600 万句对；BPE / word-piece。"},
            {"head": "优化", "body": "Adam，β2=0.98； warmup 4000 步；label smoothing 0.1。"},
            {"head": "规模", "body": "base：6 层、512 维、8 头；big：1024 维、16 头。"},
            {"head": "硬件", "body": "8 块 P100；big 训练 3.5 天，base 约 12 小时。"},
        ],
        "narration": "论文不仅提出结构，也给出了非常完整的训练配方。英德任务用了约 450 万句对，英法约 3600 万句对，采用 BPE 或 word-piece 切分。优化器用 Adam，二阶矩衰减设为 0.98，学习率先线性 warmup 4000 步再衰减；还用了 0.1 的标签平滑和 dropout。基础模型 6 层、512 维、8 个头；大模型 1024 维、16 个头。大模型在 8 块 P100 上训练约 3.5 天，基础模型约 12 小时。这些细节，是 Transformer 能稳定复现的关键。",
        "pages": "7-8",
    },
    {
        "id": "S08", "type": "results", "title": "实验结果：BLEU 全面超过此前最佳",
        "bars": [
            {"label": "英德 · 此前最佳", "value": 26.36, "color": MUTED},
            {"label": "英德 · Transformer big", "value": 28.4, "color": GOLD},
            {"label": "英法 · 此前最佳", "value": 40.56, "color": MUTED},
            {"label": "英法 · Transformer big", "value": 41.8, "color": GOLD},
        ],
        "narration": "结果非常直接。英德翻译上，Transformer 大模型达到 28.4 BLEU，比此前最佳高约 2 个点；英法达到 41.8 BLEU，也超过此前最佳。更关键的是训练成本：大模型 8 块 P100 训练 3.5 天，而此前的最佳系统往往需要更多算力。论文用一张表同时证明了效果和效率：不仅更准，而且更便宜。",
        "pages": "8-9",
    },
    {
        "id": "S09", "type": "ablation", "title": "消融与分析：每个设计都不是装饰",
        "rows": [
            {"name": "多头数量", "result": "8 头优于 1 头；太多也会下降", "note": "不同子空间捕捉不同关系"},
            {"name": "位置编码", "result": "去掉后明显变差", "note": "没有顺序信息，词袋化"},
            {"name": "模型宽度", "result": "更宽 / 更深带来提升", "note": "但参数与成本上升"},
            {"name": "注意力可视化", "result": "头能学到句法/指代", "note": "可解释性线索"},
        ],
        "narration": "论文还做了消融实验。多头注意力比单头明显更好，说明不同子空间确实在学习不同关系；位置编码不能去掉，否则模型就退化成词袋，顺序信息丢失；加宽、加深都能继续提升，但代价是参数和算力。论文还可视化了一些注意力头：有的关注动词和它的宾语，有的关注指代关系。这些分析让 Transformer 不只是一个黑盒，而是一个可以拆开理解的结构。",
        "pages": "10-12",
    },
    {
        "id": "S10", "type": "timeline", "title": "影响力：从翻译模型到基础架构",
        "events": [
            {"year": "2017", "text": "Transformer 论文"},
            {"year": "2018", "text": "BERT / GPT"},
            {"year": "2020", "text": "GPT-3 规模化"},
            {"year": "今天", "text": "大模型通用底座"},
        ],
        "narration": "这篇论文的影响力，很快超出了机器翻译。2018 年，BERT 和 GPT 直接采用 Transformer 作为骨架；此后的 GPT-3、ChatGPT，以及今天的大多数大语言模型，都延续了这条路线。它带来的不只是一个新模型，而是一种新的建模范式：用注意力做通用的序列建模，再用大规模预训练把能力堆出来。",
        "pages": "1, 13-15",
    },
    {
        "id": "S11", "type": "summary", "title": "结论：一句话记住 Transformer",
        "bullets": [
            "去掉循环与卷积，只用注意力",
            "并行计算 + 常数级依赖路径",
            "完整训练配方，效果与效率双赢",
            "成为大语言模型的基础架构",
        ],
        "narration": "最后总结。Transformer 用自注意力替代循环和卷积，让序列模型可以高度并行；用多头注意力捕捉多种关系；用位置编码补回顺序；用残差、归一化和完整的训练配方保证可训练性。它在翻译任务上同时赢下效果和成本，并成为 BERT、GPT 乃至今天大语言模型的基础。当然，它也有局限：标准注意力的计算量随序列长度平方增长，这也是后来高效注意力、长上下文研究要解决的问题。",
        "pages": "13-15",
    },
]


def font(size: int, bold: bool = False):
    return ImageFont.truetype(FONT_BD if bold else FONT, size)


def canvas():
    image = Image.new("RGB", (W, H), BG1)
    draw = ImageDraw.Draw(image)
    for y in range(H):
        t = y / H
        draw.line([(0, y), (W, y)],
                  fill=tuple(int(BG1[i] * (1 - t) + BG2[i] * t) for i in range(3)))
    return image


def wrap(draw, text, fnt, width):
    text = str(text).replace("\r", " ").replace("\n", " ")
    chinese = len(re.findall(r"[\u4e00-\u9fff]", text))
    if " " in text.strip() and chinese < len(text) * 0.2:
        lines, current = [], ""
        for word in text.split():
            trial = (current + " " + word).strip()
            if not current or draw.textlength(trial, font=fnt) <= width:
                current = trial
            else:
                lines.append(current)
                current = word
        if current:
            lines.append(current)
        return lines
    lines, current = [], ""
    for ch in text:
        if draw.textlength(current + ch, font=fnt) <= width:
            current += ch
        else:
            lines.append(current)
            current = ch
    if current:
        lines.append(current)
    return lines


def card(draw, box, radius=18):
    draw.rounded_rectangle(box, radius=radius, fill=CARD, outline=LINE, width=2)


def header(draw, scene):
    draw.text((80, 42), PAPER_HEADER, font=font(24), fill=MUTED)
    draw.text((80, 78), scene["title"], font=font(34, True), fill=TEXT)
    draw.line([(80, 132), (W - 80, 132)], fill=LINE, width=2)
    draw.text((W - 240, 44), scene["id"], font=font(24), fill=GOLD)


def footer(draw, scene):
    draw.text((80, H - 56), f"论文页 {scene.get('pages', '')}", font=font(22), fill=MUTED)
    draw.text((W - 330, H - 56), "paper2video · 样片", font=font(22), fill=MUTED)


def draw_title(scene):
    image = canvas()
    draw = ImageDraw.Draw(image)
    draw.text((120, 130), scene.get("kicker", PAPER_HEADER), font=font(30), fill=MUTED)
    title = scene["title"]
    size = 88 if len(title) <= 28 else (64 if len(title) <= 60 else 52)
    title_font = font(size, True)
    title_lines = wrap(draw, title, title_font, W - 240)[:3]
    y = 220
    for line in title_lines:
        draw.text((120, y), line, font=title_font, fill=TEXT)
        y += size + 12
    draw.line([(124, y + 20), (900, y + 20)], fill=GOLD, width=6)
    draw.text((120, y + 70), scene["subtitle"], font=font(42), fill=GOLD)
    draw.text((120, y + 160), scene["meta"], font=font(27), fill=MUTED)
    lines = wrap(draw, scene["narration"], font(27), W - 240)
    for i, line in enumerate(lines[:4]):
        draw.text((120, y + 280 + i * 38), line, font=font(27), fill=MUTED)
    footer(draw, scene)
    return image


def draw_cards(scene):
    image = canvas()
    draw = ImageDraw.Draw(image)
    header(draw, scene)
    cards = scene["cards"]
    width = 520
    gap = (W - 240 - width * 3) // 2
    for i, item in enumerate(cards):
        x = 120 + i * (width + gap)
        card(draw, (x, 300, x + width, 760))
        draw.text((x + 36, 350), item["head"], font=font(38, True), fill=GOLD)
        lines = wrap(draw, item["body"], font(30), width - 72)
        for j, line in enumerate(lines[:6]):
            draw.text((x + 36, 450 + j * 44), line, font=font(30), fill=TEXT)
    footer(draw, scene)
    return image


def draw_compare(scene):
    image = canvas()
    draw = ImageDraw.Draw(image)
    header(draw, scene)
    for side, x in (("left", 120), ("right", 980)):
        item = scene[side]
        card(draw, (x, 280, x + 820, 780))
        draw.text((x + 40, 330), item["head"], font=font(44, True), fill=GOLD)
        for i, text in enumerate(item["items"]):
            draw.text((x + 46, 450 + i * 90), "•", font=font(34, True), fill=BLUE)
            draw.text((x + 90, 450 + i * 90), text, font=font(32), fill=TEXT)
    footer(draw, scene)
    return image


def draw_architecture(scene):
    image = canvas()
    draw = ImageDraw.Draw(image)
    header(draw, scene)
    enc_x, dec_x = 420, 1180
    for x, label in ((enc_x, "编码器 × 6"), (dec_x, "解码器 × 6")):
        draw.text((x - 20, 210), label, font=font(34, True), fill=GOLD)
        card(draw, (x, 280, x + 300, 820))
        blocks = ["多头自注意力", "残差 + LayerNorm", "前馈网络 2048", "残差 + LayerNorm"]
        for i, text in enumerate(blocks):
            y = 320 + i * 120
            draw.rounded_rectangle((x + 24, y, x + 276, y + 82), radius=10,
                                   fill=(38, 50, 64), outline=BLUE, width=2)
            draw.text((x + 40, y + 22), text, font=font(24), fill=TEXT)
    draw.text((enc_x + 120, 850), "输入：词向量 + 位置编码", font=font(24), fill=MUTED)
    draw.text((dec_x + 100, 850), "输出：右移词向量 + 位置编码", font=font(24), fill=MUTED)
    draw.line([(enc_x + 300, 500), (dec_x, 500)], fill=GOLD, width=4)
    draw.text((enc_x + 330, 450), "交叉注意力", font=font(26), fill=GOLD)
    footer(draw, scene)
    return image


def draw_attention(scene):
    image = canvas()
    draw = ImageDraw.Draw(image)
    header(draw, scene)
    draw.text((110, 180), "Query 与所有 Key 做点积，再对 Value 加权", font=font(36), fill=TEXT)
    boxes = [("Q", 220, "查询"), ("K", 520, "键"), ("V", 820, "值")]
    for letter, x, label in boxes:
        card(draw, (x, 340, x + 220, 620))
        draw.text((x + 80, 390), letter, font=font(80, True), fill=GOLD)
        draw.text((x + 80, 530), label, font=font(28), fill=MUTED)
    draw.text((110, 700), scene["formula"], font=font(36), fill=GOLD)
    draw.text((110, 790), "每个位置都直接和全句交互；并行计算，路径长度 O(1)", font=font(28), fill=MUTED)
    footer(draw, scene)
    return image


def draw_multihead(scene):
    image = canvas()
    draw = ImageDraw.Draw(image)
    header(draw, scene)
    draw.text((110, 180), "8 个头 = 8 组不同的 Q/K/V 投影", font=font(36), fill=TEXT)
    for i in range(8):
        x = 180 + i * 200
        draw.rounded_rectangle((x, 320, x + 120, 720), radius=12,
                               fill=(38, 50, 64), outline=GOLD, width=3)
        draw.text((x + 22, 380), f"H{i + 1}", font=font(30, True), fill=GOLD)
        draw.text((x + 18, 460), "64", font=font(54, True), fill=TEXT)
        draw.text((x + 18, 550), "维", font=font(26), fill=MUTED)
    draw.text((180, 780), "拼接 8 个头 → 线性变换 → 512 维输出", font=font(32), fill=TEXT)
    footer(draw, scene)
    return image


def draw_training(scene):
    image = canvas()
    draw = ImageDraw.Draw(image)
    header(draw, scene)
    cards = scene["cards"]
    for i, item in enumerate(cards):
        x = 120 + (i % 2) * 850
        y = 260 + (i // 2) * 300
        card(draw, (x, y, x + 780, y + 240))
        draw.text((x + 36, y + 28), item["head"], font=font(32, True), fill=GOLD)
        lines = wrap(draw, item["body"], font(28), 700)
        for j, line in enumerate(lines[:4]):
            draw.text((x + 36, y + 100 + j * 40), line, font=font(28), fill=TEXT)
    footer(draw, scene)
    return image


def draw_results(scene):
    image = canvas()
    draw = ImageDraw.Draw(image)
    header(draw, scene)
    bars = scene["bars"]
    maxv = max(b["value"] for b in bars) * 1.1
    base_y = 800
    for i, bar in enumerate(bars):
        y = 280 + i * 130
        draw.text((110, y), bar["label"], font=font(26), fill=TEXT)
        width = int((bar["value"] / maxv) * 1100)
        color = bar["color"]
        if isinstance(color, str):
            color = color.lstrip("#")
            color = tuple(int(color[i:i + 2], 16) for i in (0, 2, 4))
        draw.rounded_rectangle((110, y + 42, 110 + width, y + 92), radius=8, fill=color)
        draw.text((120 + width, y + 48), f"{bar['value']:.1f}", font=font(26, True), fill=TEXT)
    draw.text((110, 860), "BLEU 分数：越高越好；金色为 Transformer", font=font(24), fill=MUTED)
    footer(draw, scene)
    return image


def draw_ablation(scene):
    image = canvas()
    draw = ImageDraw.Draw(image)
    header(draw, scene)
    draw.text((110, 180), "消融实验：拆开看每个设计", font=font(36), fill=TEXT)
    for i, row in enumerate(scene["rows"]):
        y = 280 + i * 160
        card(draw, (110, y, W - 110, y + 130))
        draw.text((140, y + 24), row["name"], font=font(30, True), fill=GOLD)
        draw.text((520, y + 24), row["result"], font=font(26), fill=TEXT)
        draw.text((520, y + 74), row["note"], font=font(24), fill=MUTED)
    footer(draw, scene)
    return image


def draw_pipeline(scene):
    image = canvas()
    draw = ImageDraw.Draw(image)
    header(draw, scene)
    steps = scene["steps"]
    width = 500
    gap = (W - 200 - width * 3) // 2
    for i, step in enumerate(steps):
        x = 100 + i * (width + gap)
        card(draw, (x, 330, x + width, 760))
        draw.text((x + 36, 380), step["head"], font=font(42, True), fill=GOLD)
        lines = wrap(draw, step["body"], font(30), width - 72)
        for j, line in enumerate(lines[:5]):
            draw.text((x + 36, 480 + j * 44), line, font=font(30), fill=TEXT)
        if i < len(steps) - 1:
            draw.text((x + width + 12, 510), "→", font=font(54, True), fill=BLUE)
    footer(draw, scene)
    return image


def draw_bullets(scene):
    image = canvas()
    draw = ImageDraw.Draw(image)
    header(draw, scene)
    bullets = scene.get("bullets") or []
    for i, bullet in enumerate(bullets[:3]):
        y = 290 + i * 210
        card(draw, (120, y, W - 120, y + 170))
        draw.rounded_rectangle((120, y, 138, y + 170), radius=8, fill=GOLD)
        draw.text((180, y + 28), f"0{i + 1}", font=font(42, True), fill=GOLD)
        lines = wrap(draw, bullet, font(33), 1450)
        for j, line in enumerate(lines[:3]):
            draw.text((290, y + 32 + j * 46), line, font=font(33), fill=TEXT)
    footer(draw, scene)
    return image


def draw_timeline(scene):
    image = canvas()
    draw = ImageDraw.Draw(image)
    header(draw, scene)
    y = 520
    draw.line([(160, y), (W - 160, y)], fill=LINE, width=4)
    events = scene["events"]
    step = (W - 320) / (len(events) - 1)
    for i, event in enumerate(events):
        x = 160 + step * i
        draw.ellipse((x - 14, y - 14, x + 14, y + 14), fill=GOLD)
        draw.text((x - 40, y - 100), event["year"], font=font(34, True), fill=GOLD)
        lines = wrap(draw, event["text"], font(26), 220)
        for j, line in enumerate(lines[:2]):
            draw.text((x - 80, y + 50 + j * 36), line, font=font(26), fill=TEXT)
    footer(draw, scene)
    return image


def draw_summary(scene):
    image = canvas()
    draw = ImageDraw.Draw(image)
    header(draw, scene)
    for i, bullet in enumerate(scene["bullets"]):
        x = 130 + (i % 2) * 840
        y = 280 + (i // 2) * 280
        card(draw, (x, y, x + 760, y + 220))
        draw.text((x + 36, y + 30), f"0{i + 1}", font=font(42, True), fill=GOLD)
        lines = wrap(draw, bullet, font(32), 620)
        for j, line in enumerate(lines[:3]):
            draw.text((x + 120, y + 42 + j * 48), line, font=font(32), fill=TEXT)
    footer(draw, scene)
    return image


DRAWERS = {
    "title": draw_title, "cards": draw_cards, "compare": draw_compare,
    "architecture": draw_architecture, "attention": draw_attention,
    "multihead": draw_multihead, "training": draw_training,
    "results": draw_results, "ablation": draw_ablation,
    "pipeline": draw_pipeline, "timeline": draw_timeline, "summary": draw_summary,
    "bullets": draw_bullets,
}


def _llm(prompt: str, provider: str, base: str, model: str, api_key: str = "",
         timeout: int = 600, retries: int = 2, mode: str = "auto",
         thinking: str = "disabled") -> str:
    import json as _json
    import time
    import urllib.error
    import urllib.request

    provider = provider.lower()
    if provider == "volcano":
        modes = ["chat", "responses"] if mode == "auto" else [mode]
    else:
        modes = ["chat"]
    headers = {"Content-Type": "application/json"}
    if provider == "volcano":
        headers["Authorization"] = f"Bearer {api_key}"

    last_error = ""
    for attempt in range(1, retries + 2):
        for current in modes:
            try:
                if provider == "volcano" and current == "responses":
                    url = base.rstrip("/") + "/responses"
                    payload = {
                        "model": model,
                        "input": [{"role": "user", "content": [
                            {"type": "input_text", "text": prompt}]}],
                        "max_output_tokens": 4096,
                    }
                    if thinking != "auto":
                        payload["thinking"] = {"type": thinking}
                elif provider == "volcano":
                    url = base.rstrip("/") + "/chat/completions"
                    payload = {
                        "model": model,
                        "messages": [{"role": "user", "content": prompt}],
                        "temperature": 0.3,
                        "max_tokens": 4096,
                    }
                    if thinking != "auto":
                        payload["thinking"] = {"type": thinking}
                else:
                    url = base.rstrip("/") + "/api/chat"
                    payload = {
                        "model": model,
                        "messages": [{"role": "user", "content": prompt}],
                        "stream": False,
                        "options": {"temperature": 0.3, "num_predict": 500},
                    }
                request = urllib.request.Request(
                    url, data=_json.dumps(payload).encode("utf-8"), headers=headers,
                )
                data = _json.loads(urllib.request.urlopen(request, timeout=timeout).read().decode("utf-8"))
                if provider != "volcano":
                    text = (data.get("message") or {}).get("content", "")
                elif current == "responses":
                    text = data.get("output_text") or ""
                    if not text:
                        parts = []
                        for item in data.get("output") or []:
                            if isinstance(item.get("text"), str):
                                parts.append(item["text"])
                            for part in item.get("content") or []:
                                if isinstance(part, dict) and part.get("text"):
                                    parts.append(str(part["text"]))
                        text = " ".join(parts)
                else:
                    message = (data.get("choices") or [{}])[0].get("message") or {}
                    text = message.get("content") or message.get("reasoning_content") or ""
                    if isinstance(text, list):
                        text = " ".join(str(part.get("text", "")) if isinstance(part, dict) else str(part)
                                        for part in text)
                if not str(text).strip():
                    last_error = "空响应：" + _json.dumps(data, ensure_ascii=False)[:700]
                    continue
                text = str(text).strip().replace("\r", " ").replace("\n", " ")
                text = re.sub(r"^(好的|当然|以下是|这段|在本段)[^。！？]{0,40}[：:]\s*", "", text)
                text = re.sub(r"章节主题[是：:][^。！？]{0,50}[。！？]\s*", "", text)
                if len(text) > 260:
                    cut = text[:260]
                    pos = max(cut.rfind("。"), cut.rfind("！"), cut.rfind("？"))
                    text = cut[:pos + 1] if pos > 120 else cut.rstrip("，,；;") + "。"
                if text:
                    return text
            except urllib.error.HTTPError as exc:
                body = exc.read().decode("utf-8", errors="replace")[:500]
                last_error = f"HTTP {exc.code}: {body}"
            except Exception as exc:
                last_error = str(exc)
        if attempt <= retries:
            time.sleep(2 * attempt)
    raise RuntimeError(f"LLM 调用失败：{last_error}")


def _paper_text(pdf: Path) -> tuple[str, str, str]:
    import pymupdf

    doc = pymupdf.open(pdf)
    pages = [page.get_text("text") for page in doc]
    doc.close()
    full = "\n".join(pages)
    first = pages[0] if pages else ""
    lines = [re.sub(r"\s+", " ", line).strip() for line in first.splitlines() if line.strip()]
    title_lines = []
    for line in lines[:8]:
        if line.lower() in ("abstract",) or "@" in line or "deepseek-ai" in line.lower():
            break
        title_lines.append(line)
    title = " ".join(title_lines[:3]) or pdf.stem
    abstract = ""
    match = re.search(r"Abstract\s*(.*?)(?:\n\s*(?:1\.?\s*)?Introduction|$)", full, re.S | re.I)
    if match:
        abstract = re.sub(r"\s+", " ", match.group(1))[:3500]
    return title, abstract, full


def _slice(text: str, keyword: str, size: int = 2600) -> str:
    lower = text.lower()
    pos = lower.find(keyword.lower(), 4000)
    if pos < 0:
        pos = lower.rfind(keyword.lower())
    if pos < 0:
        return ""
    return re.sub(r"\s+", " ", text[pos:pos + size])


def _bullets(text: str, fallback: str) -> list[str]:
    parts = [p.strip(" ，,；;") for p in re.split(r"(?<=[。！？])", text) if len(p.strip()) > 8]
    out = [p[:38] + ("…" if len(p) > 38 else "") for p in parts[:3]]
    if len(out) < 2:
        out = [fallback, "论文内容要点", "方法与结果分析"]
    return out


def _generate_profile(pdf: Path, provider: str, base: str, model: str, api_key: str,
                      mode: str = "auto", thinking: str = "disabled") -> dict:
    title, abstract, full = _paper_text(pdf)
    if not abstract:
        abstract = _slice(full, title, 2500)
    sections = [
        ("S02", "研究背景：问题从哪里来", _slice(full, "Introduction", 3000)),
        ("S03", "核心方法与主要创新", _slice(full, "Architecture", 3200) or _slice(full, "Method", 3000)),
        ("S04", "训练数据与工程实现", _slice(full, "Training", 3000) or _slice(full, "Pre-Training", 3000)),
        ("S05", "实验设置与主要结果", _slice(full, "Experiments", 3000) or _slice(full, "Evaluation", 3000)),
        ("S06", "影响、局限与结论", _slice(full, "Conclusion", 3000)),
    ]
    scenes = []
    intro = _llm(
        "你是严谨的中文论文讲解作者。根据以下标题和摘要，写一段 150 字左右的开场白，"
        "讲清论文做了什么、为什么重要，不要编造数字，只输出正文。\n\n标题：" + title + "\n摘要：" + abstract,
        provider, base, model, api_key, mode=mode, thinking=thinking,
    ) or title
    scenes.append({
        "id": "S01", "type": "title", "title": title,
        "subtitle": "论文中文精读", "meta": "论文讲解 · 自动生成",
        "narration": intro, "pages": "1",
    })
    for sid, heading, chunk in sections:
        if not chunk:
            continue
        text = _llm(
            "你是严谨的中文论文讲解作者。根据以下论文片段，写一段 180-220 字的中文讲解旁白。"
            "要求：只基于原文，保留关键数字和术语，不编造；口语化；只输出正文。\n\n"
            f"章节主题：{heading}\n论文片段：{chunk[:2600]}",
            provider, base, model, api_key, mode=mode, thinking=thinking,
        )
        if len(text) < 20:
            continue
        scenes.append({
            "id": sid, "type": "bullets", "title": heading,
            "bullets": _bullets(text, heading), "narration": text,
            "pages": "自动提取",
        })
    conclusion = scenes[-1]["narration"] if scenes else intro
    scenes.append({
        "id": "S07", "type": "summary", "title": "结论：这篇论文留下了什么",
        "bullets": _bullets(conclusion, "论文贡献"), "narration": conclusion,
        "pages": "自动提取",
    })
    short = re.sub(r"[^0-9A-Za-z\u4e00-\u9fff]+", "_", title)[:30] or pdf.stem
    return {"header": f"论文精读 · {short}", "output_name": f"{short}_中文精读", "scenes": scenes}


def load_profile(pdf: Path, provider: str = "ollama", base: str = "", model: str = "",
                 api_key: str = "", use_llm: bool = True, mode: str = "auto",
                 thinking: str = "disabled") -> dict:
    profile = ec.ROOT / "papers" / pdf.stem / "profile.json"
    if profile.exists():
        data = ec.load_json(profile)
        data.setdefault("header", "论文精读")
        return data
    # 文件名被改过时，用首页标题识别
    first_text = ""
    try:
        import pymupdf
        doc = pymupdf.open(pdf)
        first_text = doc[0].get_text("text")[:6000]
        doc.close()
    except Exception:
        pass
    if "Training language models to follow instructions" in first_text:
        alt = ec.ROOT / "papers" / "2203.02155v1" / "profile.json"
        if alt.exists():
            data = ec.load_json(alt)
            data.setdefault("header", "论文精读 · InstructGPT")
            return data
    if pdf.stem.startswith("1706.03762") or "Attention Is All You Need" in pdf.name or "Attention Is All You Need" in first_text:
        return {"header": "论文精读 · Attention Is All You Need",
                "output_name": "Attention_Is_All_You_Need_中文精读", "scenes": SCENES}
    if use_llm and base and model and (provider != "volcano" or api_key):
        ec.log(f"[论文] 未找到 profile，使用 {provider} 自动生成讲解结构…")
        profile = _generate_profile(pdf, provider, base, model, api_key, mode, thinking)
        out = ec.ROOT / "papers" / pdf.stem / "profile.json"
        ec.save_json(out, profile)
        ec.log(f"[论文] 已生成：{out}")
        return profile
    return {}


async def synth(text, voice, rate, mp3):
    import edge_tts
    await edge_tts.Communicate(text, voice, rate=rate).save(str(mp3))


def main(argv=None):
    parser = argparse.ArgumentParser(description="论文 → 中文讲解视频")
    parser.add_argument("--pdf", default=r"paper\1706.03762v7.pdf")
    parser.add_argument("--project", default="")
    parser.add_argument("--voice", default="zh-CN-YunxiNeural")
    parser.add_argument("--rate", default="+0%")
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--limit", type=int, default=0)
    parser.add_argument("--llm-provider", choices=["auto", "ollama", "volcano"], default="auto",
                        help="auto=有 --api-key/--api-model 时用火山，否则用本地 Ollama")
    parser.add_argument("--llm-base", "--api-base", dest="llm_base", default="",
                        help="默认：ollama=127.0.0.1:11434；volcano=ark.cn-beijing.volces.com/api/v3")
    parser.add_argument("--llm-model", "--api-model", dest="llm_model", default="",
                        help="模型 ID 或方舟推理接入点 ep-...")
    parser.add_argument("--llm-api-key", "--api-key", dest="llm_api_key", default="",
                        help="方舟 API Key；也可用环境变量 ARK_API_KEY")
    parser.add_argument("--api-mode", choices=["auto", "chat", "responses"], default="auto",
                        help="火山接口模式：auto 先试 chat/completions，再试 responses")
    parser.add_argument("--api-thinking", choices=["auto", "enabled", "disabled"], default="disabled",
                        help="火山深度思考：默认 disabled，避免 reasoning 占满输出")
    parser.add_argument("--no-llm", action="store_true")
    args = parser.parse_args(argv)

    pdf = Path(args.pdf).expanduser()
    if not pdf.is_absolute():
        pdf = ec.ROOT / pdf
    if not pdf.exists():
        ec.eprint(f"[错误] 找不到论文：{pdf}")
        return 2
    project = Path(args.project).expanduser()
    if not project.is_absolute():
        project = ec.ROOT / project
    if not args.project:
        project = ec.ROOT / "projects" / f"paper_{pdf.stem}"
    dirs = ec.project_dirs(project)
    (project / "source").mkdir(exist_ok=True)
    shutil.copy2(pdf, project / "source" / pdf.name)
    ffmpeg = ec.find_ffmpeg()

    provider = args.llm_provider
    if provider == "auto":
        use_volc = bool(args.llm_api_key or os.environ.get("ARK_API_KEY")
                        or os.environ.get("VOLC_ARK_API_KEY")
                        or args.llm_model.startswith("ep-")
                        or "volces.com" in args.llm_base)
        provider = "volcano" if use_volc else "ollama"
        ec.log(f"[LLM] 自动选择：{provider}")
    if provider == "volcano":
        llm_base = args.llm_base or os.environ.get("ARK_BASE_URL", "https://ark.cn-beijing.volces.com/api/v3")
        llm_key = args.llm_api_key or os.environ.get("ARK_API_KEY", "") or os.environ.get("VOLC_ARK_API_KEY", "")
        llm_model = args.llm_model or os.environ.get("ARK_MODEL", "") or os.environ.get("VOLC_ARK_MODEL", "")
    else:
        llm_base = args.llm_base or "http://127.0.0.1:11434"
        llm_model = args.llm_model or "qwen2.5-3b-local:latest"
        llm_key = ""
    profile = load_profile(pdf, provider, llm_base, llm_model, llm_key,
                           not args.no_llm, args.api_mode, args.api_thinking)
    if not profile:
        ec.eprint(f"[错误] 没有找到这篇论文的讲解 profile：{pdf.stem}")
        if args.no_llm:
            ec.eprint("已指定 --no-llm；可在 papers/<论文文件名>/profile.json 中手写场景。")
        elif provider == "volcano":
            ec.eprint("火山方舟生成需要：--llm-model（模型 ID 或 ep-...）和 ARK_API_KEY。")
            ec.eprint('示例：$env:ARK_API_KEY="..."；--llm-provider volcano --llm-model "ep-..."')
        else:
            ec.eprint("本地 Ollama 未就绪；先运行 start_local_llm.bat，或改用 --llm-provider volcano。")
        return 2
    global PAPER_HEADER
    PAPER_HEADER = profile.get("header", "论文精读")
    scenes = profile["scenes"][: args.limit] if args.limit else profile["scenes"]
    timing = []
    cursor = 0.0
    for scene in scenes:
        visual = DRAWERS[scene["type"]](scene)
        visual_path = dirs["visuals"] / f"{scene['id']}.png"
        visual.save(visual_path)
        wav = dirs["audio"] / f"{scene['id']}.wav"
        mp3 = dirs["audio"] / f"{scene['id']}.mp3"
        if args.force or not wav.exists() or wav.stat().st_size < 4096:
            asyncio.run(synth(scene["narration"], args.voice, args.rate, mp3))
            proc = ec.run([ffmpeg, "-y", "-loglevel", "error", "-i", str(mp3),
                           "-ar", "48000", "-ac", "1", "-c:a", "pcm_s16le", str(wav)])
            if proc.returncode != 0:
                raise SystemExit(f"TTS 失败 {scene['id']}: {(proc.stderr or '')[-300:]}")
        duration = ec.probe_duration(ffmpeg, wav)
        scene_path = dirs["scenes"] / f"{scene['id']}.mp4"
        proc = ec.run([ffmpeg, "-y", "-loglevel", "error", "-loop", "1", "-framerate", "30",
                       "-i", str(visual_path), "-i", str(wav),
                       "-af", "apad=pad_dur=0.5", "-t", f"{duration + 0.5:.3f}",
                       "-vf", "scale=1920:1080,format=yuv420p",
                       "-c:v", "libx264", "-preset", "veryfast", "-crf", "18",
                       "-c:a", "aac", "-b:a", "160k", "-shortest", str(scene_path)])
        if proc.returncode != 0:
            raise SystemExit(f"渲染失败 {scene['id']}: {(proc.stderr or '')[-300:]}")
        timing.append({"id": scene["id"], "start": cursor, "duration": duration,
                       "text": scene["narration"]})
        cursor += duration + 0.5
        ec.log(f"[场景] {scene['id']} {scene['type']}｜{duration:.1f}s")

    list_file = dirs["work"] / "concat.txt"
    list_lines = []
    for scene in scenes:
        clip = dirs["scenes"] / f"{scene['id']}.mp4"
        list_lines.append(f"file '{clip.resolve().as_posix()}'")
    list_file.write_text("\n".join(list_lines) + "\n", encoding="utf-8")
    silent = dirs["work"] / "video_no_subs.mp4"
    proc = ec.run([ffmpeg, "-y", "-loglevel", "error", "-f", "concat", "-safe", "0",
                   "-i", str(list_file), "-c", "copy", str(silent)])
    if proc.returncode != 0:
        raise SystemExit(f"拼接失败：{(proc.stderr or '')[-300:]}")
    output_name = str(profile.get("output_name") or "论文中文精读")
    output_name = re.sub(r'[\\/:*?"<>|]', "_", output_name)
    srt = dirs["work"] / f"{output_name}.srt"
    items = []
    for item in timing:
        chunks = [c for c in re.split(r"(?<=[。！？；，])", item["text"]) if c]
        total = max(1, sum(len(c) for c in chunks))
        local = 0.0
        for chunk in chunks:
            share = item["duration"] * len(chunk) / total
            items.append({"start": item["start"] + local,
                          "end": item["start"] + local + share, "text": chunk})
            local += share
    ec.write_srt(items, srt)
    output = dirs["output"] / f"{output_name}.mp4"
    proc = ec.run([ffmpeg, "-y", "-loglevel", "error", "-i", str(silent), "-i", str(srt),
                   "-map", "0:v:0", "-map", "0:a:0", "-map", "1:s:0",
                   "-c:v", "copy", "-c:a", "copy", "-c:s", "mov_text",
                   "-metadata:s:s:0", "language=chi", str(output)])
    if proc.returncode != 0:
        raise SystemExit(f"成片失败：{(proc.stderr or '')[-300:]}")
    ec.log(f"[完成] {output}｜{cursor / 60:.1f} 分钟")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
