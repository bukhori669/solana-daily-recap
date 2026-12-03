"""Optional LLM polish. Off unless LLM_API_KEY is set.

The model may only rephrase. Every number in its output must already appear in
the deterministic text, otherwise the original is kept. This keeps the recap
free of invented figures.
"""
from __future__ import annotations

import json
import re
import urllib.request

NUM = re.compile(r"[$]?\d[\d,]*(?:\.\d+)?[%KMBT]?")


def numbers(text: str) -> set[str]:
    return set(NUM.findall(text))


def polish(posts: list[str], cfg) -> tuple[list[str], str]:
    if not cfg.llm_api_key:
        return posts, "off"
    out, kept = [], 0
    for p in posts:
        try:
            body = json.dumps({
                "model": cfg.llm_model, "temperature": 0.4,
                "messages": [
                    {"role": "system", "content": "Rewrite this X post in friendly plain English for non-traders. "
                     "Keep every number exactly as written, add no new numbers or claims, stay under 280 characters, "
                     "keep the leading 'n/' marker if present."},
                    {"role": "user", "content": p}]}).encode()
            req = urllib.request.Request(f"{cfg.llm_base_url}/chat/completions", data=body, headers={
                "content-type": "application/json", "authorization": f"Bearer {cfg.llm_api_key}"})
            with urllib.request.urlopen(req, timeout=60) as r:
                txt = json.loads(r.read())["choices"][0]["message"]["content"].strip()
            if numbers(txt) <= numbers(p) and len(txt) <= 280:
                out.append(txt)
            else:
                out.append(p)
                kept += 1
        except Exception:
            out.append(p)
            kept += 1
    return out, f"on ({kept} posts kept original after number check)"
