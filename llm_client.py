#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""llm_client.py — 书籍讲解稿可用的 LLM 调用层（Ollama / 火山方舟）。

- Ollama: 本地 /api/chat
- 火山方舟: OpenAI 兼容 /chat/completions，或 /responses
"""

from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request

DEFAULT_OLLAMA_BASE = "http://127.0.0.1:11434"
DEFAULT_OLLAMA_MODEL = "qwen2.5-3b-local:latest"
DEFAULT_VOLC_BASE = "https://ark.cn-beijing.volces.com/api/v3"


def add_arguments(parser, rewrite: bool = False) -> None:
    parser.add_argument("--llm-provider", choices=["auto", "ollama", "volcano"], default="auto")
    parser.add_argument("--llm-base", "--api-base", dest="llm_base", default="")
    parser.add_argument("--llm-model", "--api-model", dest="llm_model", default="")
    parser.add_argument("--llm-api-key", "--api-key", dest="llm_api_key", default="")
    parser.add_argument("--api-mode", choices=["auto", "chat", "responses"], default="auto")
    parser.add_argument("--api-thinking", choices=["auto", "enabled", "disabled"], default="disabled")
    parser.add_argument("--llm-timeout", type=int, default=600)
    parser.add_argument("--llm-retries", type=int, default=2)
    if rewrite:
        parser.add_argument("--rewrite-llm", action="store_true", help="用 LLM 改写口播稿")
        parser.add_argument("--force-llm", action="store_true", help="忽略 LLM 改写缓存")


def resolve(args) -> tuple[str, str, str, str]:
    provider = getattr(args, "llm_provider", "auto")
    base = getattr(args, "llm_base", "") or ""
    model = getattr(args, "llm_model", "") or ""
    key = getattr(args, "llm_api_key", "") or ""
    if provider == "auto":
        use_volc = bool(key or os.environ.get("ARK_API_KEY") or os.environ.get("VOLC_ARK_API_KEY")
                        or model.startswith("ep-") or "volces.com" in base)
        provider = "volcano" if use_volc else "ollama"
    if provider == "volcano":
        base = base or os.environ.get("ARK_BASE_URL", DEFAULT_VOLC_BASE)
        model = model or os.environ.get("ARK_MODEL", "") or os.environ.get("VOLC_ARK_MODEL", "")
        key = key or os.environ.get("ARK_API_KEY", "") or os.environ.get("VOLC_ARK_API_KEY", "")
    else:
        base = base or DEFAULT_OLLAMA_BASE
        model = model or DEFAULT_OLLAMA_MODEL
        key = ""
    return provider, base, model, key


def cli_args(args) -> list[str]:
    result = [
        "--llm-provider", getattr(args, "llm_provider", "auto"),
        "--llm-base", getattr(args, "llm_base", "") or "",
        "--llm-model", getattr(args, "llm_model", "") or "",
        "--api-mode", getattr(args, "api_mode", "auto"),
        "--api-thinking", getattr(args, "api_thinking", "disabled"),
        "--llm-timeout", str(getattr(args, "llm_timeout", 600)),
        "--llm-retries", str(getattr(args, "llm_retries", 2)),
    ]
    if getattr(args, "llm_api_key", ""):
        result += ["--llm-api-key", args.llm_api_key]
    if getattr(args, "rewrite_llm", False):
        result += ["--rewrite-llm"]
    if getattr(args, "force_llm", False):
        result += ["--force-llm"]
    return result


def chat(prompt: str, provider: str, base: str, model: str, api_key: str,
         mode: str = "auto", thinking: str = "disabled",
         timeout: int = 600, retries: int = 2) -> str:
    if provider == "volcano":
        modes = ["chat", "responses"] if mode == "auto" else [mode]
    else:
        modes = ["chat"]
    headers = {"Content-Type": "application/json"}
    if provider == "volcano":
        if not api_key or not model:
            raise RuntimeError("火山 LLM 需要 --api-key 和 --api-model")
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
                        "options": {"temperature": 0.3, "num_predict": 1200},
                    }
                request = urllib.request.Request(
                    url, data=json.dumps(payload).encode("utf-8"), headers=headers,
                )
                data = json.loads(urllib.request.urlopen(request, timeout=timeout).read().decode("utf-8"))
                if provider != "volcano":
                    text = (data.get("message") or {}).get("content", "")
                elif current == "responses":
                    text = data.get("output_text") or ""
                    if not text:
                        parts = []
                        for item in data.get("output") or []:
                            for part in item.get("content") or []:
                                if isinstance(part, dict) and part.get("text"):
                                    parts.append(str(part["text"]))
                        text = " ".join(parts)
                else:
                    message = (data.get("choices") or [{}])[0].get("message") or {}
                    text = message.get("content") or message.get("reasoning_content") or ""
                    if isinstance(text, list):
                        text = " ".join(str(p.get("text", "")) if isinstance(p, dict) else str(p) for p in text)
                if str(text).strip():
                    return str(text).strip()
                last_error = "空响应：" + json.dumps(data, ensure_ascii=False)[:600]
            except urllib.error.HTTPError as exc:
                body = exc.read().decode("utf-8", errors="replace")[:400]
                last_error = f"HTTP {exc.code}: {body}"
            except Exception as exc:  # noqa: BLE001
                last_error = str(exc)
        if attempt <= retries:
            time.sleep(2 * attempt)
    raise RuntimeError(f"LLM 调用失败：{last_error}")
