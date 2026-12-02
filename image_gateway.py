#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# 功能：rexwit 生图网关客户端：表单提交、轮询状态、base64/URL 取图，供人物与场景图生成
"""image_gateway.py — 不依赖主仓库的最小生图客户端。

只做三件事：
1. 把 prompt 提交到 `/v1/generation/generateImageAsync`；
2. 轮询 `/v1/generation/getImageResBypromptId`；
3. 取回 base64 或 URL 并写成图片文件。

凭证走 accessID / accessKey / rexwit-user 三个请求头（不是 Authorization）。
"""

from __future__ import annotations

import base64
import json
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

MODELS = {
    "rexwit-gpt-image": {"model_id": "gpt-image-2-draft", "base": "https://dev.rexwit.com/rexwit-gateway-api"},
    "gpt-image-2-draft": {"model_id": "gpt-image-2-draft", "base": "https://dev.rexwit.com/rexwit-gateway-api"},
    "rexwit-gpt-image-2": {"model_id": "gpt-image-2", "base": "https://dev.rexwit.com/rexwit-gateway-api"},
    "rexwit-gpt-image-2.6-flare": {"model_id": "gpt-image-2.6-flare-draft", "base": "https://dev.rexwit.com/rexwit-gateway-api"},
    "rexwit-gpt-image-2.6-sunburst": {"model_id": "gpt-image-2.6-sunburst-draft", "base": "https://dev.rexwit.com/rexwit-gateway-api"},
}

RATIO_SIZE = {
    "9:16": "1024x1536",
    "16:9": "1536x1024",
    "1:1": "1024x1024",
    "3:4": "1024x1365",
    "4:3": "1365x1024",
}


def _headers(access_id: str, access_key: str, user: str, client_id: str = "") -> dict[str, str]:
    headers = {
        "accessID": access_id,
        "accessKey": access_key,
        "rexwit-user": user,
        "Accept": "application/json",
    }
    if client_id:
        headers["clientId"] = client_id
    return headers


def _post_form(url: str, headers: dict[str, str], fields: list[tuple[str, str]], timeout: int) -> dict:
    body = urllib.parse.urlencode(fields).encode("utf-8")
    request = urllib.request.Request(
        url, data=body,
        headers={**headers, "Content-Type": "application/x-www-form-urlencoded"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")[:300]
        raise RuntimeError(f"提交失败 HTTP {exc.code}: {detail}") from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(f"提交时网络错误：{exc}") from exc
    try:
        return json.loads(raw)
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"提交返回非 JSON：{raw[:200]}") from exc


def _get_json(url: str, headers: dict[str, str], timeout: int) -> dict:
    request = urllib.request.Request(url, headers=headers, method="GET")
    try:
        with urllib.request.urlopen(request, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8", errors="replace"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")[:300]
        raise RuntimeError(f"查询失败 HTTP {exc.code}: {detail}") from exc


def _download(url: str, timeout: int) -> bytes:
    with urllib.request.urlopen(url, timeout=timeout) as resp:
        return resp.read()


def generate_image(
    prompt: str,
    out: Path,
    model: str = "rexwit-gpt-image-2.6-flare",
    ratio: str = "9:16",
    image_size: str = "",
    access_id: str = "",
    access_key: str = "",
    user: str = "",
    api_base: str = "",
    client_id: str = "",
    quality: str = "high",
    timeout: int = 180,
    poll_timeout: int = 600,
    poll_interval: float = 5.0,
) -> Path:
    if model not in MODELS:
        raise RuntimeError(f"未知生图模型：{model}（可选：{', '.join(MODELS)}）")
    if not (access_id and access_key and user):
        raise RuntimeError("生图凭证不全：需要 accessID / accessKey / rexwit-user")
    cfg = MODELS[model]
    base = (api_base or cfg["base"]).rstrip("/")
    headers = _headers(access_id, access_key, user, client_id)
    aspect = image_size or RATIO_SIZE.get(ratio, "1024x1536")
    fields = [
        ("prompt", prompt),
        ("aspectRatio", aspect),
        ("imageSize", "1K"),
        ("quality", quality),
        ("model", cfg["model_id"]),
    ]
    data = _post_form(base + "/v1/generation/generateImageAsync", headers, fields, timeout)
    if not data.get("success") or int(data.get("code") or 0) != 200:
        raise RuntimeError(f"提交失败：{data.get('msg') or data}")
    prompt_id = data.get("data")
    if not isinstance(prompt_id, str) or not prompt_id:
        raise RuntimeError(f"没有拿到 promptId：{data}")
    print(f"[生图] promptId={prompt_id}")

    deadline = time.time() + poll_timeout
    last_status = ""
    while time.time() < deadline:
        url = base + "/v1/generation/getImageResBypromptId?promptId=" + urllib.parse.quote(prompt_id)
        result = _get_json(url, headers, timeout)
        payload = result.get("data") or {}
        if not isinstance(payload, dict):
            payload = {}
        last_status = str(payload.get("status") or "").upper()
        if last_status in {"SUCCESS", "SUCCEED", "DONE", "FINISHED"}:
            images = payload.get("imagebase64List") or []
            if isinstance(images, list) and images and isinstance(images[0], str):
                out.parent.mkdir(parents=True, exist_ok=True)
                out.write_bytes(base64.b64decode(images[0]))
                return out
            for key in ("cosImageUrlList", "imageUrlList"):
                urls = payload.get(key) or []
                if isinstance(urls, list):
                    for item in urls:
                        if isinstance(item, str) and item:
                            out.parent.mkdir(parents=True, exist_ok=True)
                            out.write_bytes(_download(item, timeout))
                            return out
            raise RuntimeError(f"生成成功但没有图片数据：{prompt_id}")
        if last_status in {"FAIL", "FAILED", "ERROR", "CANCEL", "CANCELLED"}:
            raise RuntimeError(
                f"生成失败（{last_status}）：{payload.get('errorMsg') or '无错误信息'}（{prompt_id}）"
            )
        time.sleep(max(1.0, poll_interval))
    raise RuntimeError(f"等待生图超时（{poll_timeout}s，最后状态 {last_status or '未知'}，{prompt_id}）")


def add_arguments(parser) -> None:
    parser.add_argument("--image-provider", choices=["none", "rexwit"], default="none",
                        help="none=只用本地绘制；rexwit=用 Rexwit 生图")
    parser.add_argument("--image-model", default="rexwit-gpt-image-2.6-flare",
                        help="默认 rexwit-gpt-image-2.6-flare")
    parser.add_argument("--image-access-id", default="")
    parser.add_argument("--image-access-key", default="")
    parser.add_argument("--image-user", default="")
    parser.add_argument("--image-base", default="")
    parser.add_argument("--image-ratio", default="16:9")
    parser.add_argument("--image-quality", default="high")
    parser.add_argument("--image-poll-timeout", type=int, default=600)
    parser.add_argument("--image-force", action="store_true", help="已有视觉图也重新生图")
    parser.add_argument("--visual-style", choices=["bullets", "image", "mixed"], default="bullets",
                        help="书籍分镜视觉：bullets=分条；image=生图；mixed=历史/场景类生图，其余分条")


def cli_args(args) -> list[str]:
    return [
        "--image-provider", getattr(args, "image_provider", "none"),
        "--image-model", getattr(args, "image_model", "rexwit-gpt-image-2.6-flare"),
        "--image-access-id", getattr(args, "image_access_id", "") or "",
        "--image-access-key", getattr(args, "image_access_key", "") or "",
        "--image-user", getattr(args, "image_user", "") or "",
        "--image-base", getattr(args, "image_base", "") or "",
        "--image-ratio", getattr(args, "image_ratio", "16:9"),
        "--image-quality", getattr(args, "image_quality", "high"),
        "--image-poll-timeout", str(getattr(args, "image_poll_timeout", 600)),
        *(["--image-force"] if getattr(args, "image_force", False) else []),
        "--visual-style", getattr(args, "visual_style", "bullets"),
    ]
