"""Chat-with-tools clients for OpenAI and any OpenAI-compatible endpoint (Ollama)."""
import json
import os
import time
from dataclasses import dataclass

import httpx

# USD per 1M tokens, OpenAI list prices for standard (uncached) usage.
PRICES = {
    "gpt-4.1": (2.00, 8.00), "gpt-4.1-mini": (0.40, 1.60), "gpt-4.1-nano": (0.10, 0.40),
    "gpt-4o-2024-08-06": (2.50, 10.00), "gpt-4o-2024-11-20": (2.50, 10.00), "gpt-4o-mini": (0.15, 0.60),
}
OLLAMA = os.environ.get("OLLAMA_BASE_URL", "http://localhost:11434/v1")


@dataclass
class Reply:
    text: str
    tool_calls: list
    input_tokens: int
    output_tokens: int
    cost_usd: float
    model_reported: str


class ProviderError(RuntimeError):
    pass


class QuotaExhausted(ProviderError):
    """The account is out of credit; retrying will not help."""


def _endpoint(model):
    if model.startswith("ollama:"):
        return f"{OLLAMA}/chat/completions", {}, model.split(":", 1)[1], 900
    return ("https://api.openai.com/v1/chat/completions", {"Authorization": f"Bearer {os.environ['OPENAI_API_KEY']}"}, model, 120)


def _wire(messages):
    out = []
    for m in messages:
        if m["role"] == "assistant" and m.get("tool_calls"):
            out.append({"role": "assistant", "content": m.get("content") or None, "tool_calls": [
                {"id": c["id"], "type": "function", "function": {"name": c["name"], "arguments": json.dumps(c["arguments"])}}
                for c in m["tool_calls"]]})
        elif m["role"] == "tool":
            out.append({"role": "tool", "tool_call_id": m["tool_call_id"], "content": m["content"]})
        else:
            out.append({"role": m["role"], "content": m.get("content") or ""})
    return out


def chat(model, messages, tools=None, temperature=0.0, max_tokens=700, seed=None):
    url, headers, name, timeout = _endpoint(model)
    body = {"model": name, "messages": _wire(messages), "temperature": temperature, "max_tokens": max_tokens}
    if seed is not None:
        body["seed"] = seed
    if tools:
        body["tools"] = [{"type": "function", "function": t} for t in tools]
        body["parallel_tool_calls"] = False if not model.startswith("ollama:") else None
        body = {k: v for k, v in body.items() if v is not None}
    for attempt in range(8):
        try:
            r = httpx.post(url, headers=headers, json=body, timeout=timeout)
        except httpx.TransportError:
            time.sleep(2 + 2 ** attempt)
            continue
        if r.status_code == 429 and "insufficient_quota" in r.text:
            raise QuotaExhausted(r.text[:300])
        if r.status_code in (429, 500, 502, 503):
            time.sleep(min(60, 2 + 2 ** attempt))
            continue
        if r.status_code >= 400:
            raise ProviderError(f"{r.status_code}: {r.text[:400]}")
        data = r.json()
        break
    else:
        raise ProviderError("retries exhausted")
    msg = data["choices"][0]["message"]
    calls = []
    for i, c in enumerate(msg.get("tool_calls") or []):
        try:
            args = json.loads(c["function"].get("arguments") or "{}")
        except json.JSONDecodeError:
            args = {}
        calls.append({"id": c.get("id") or f"call_{i}", "name": c["function"]["name"], "arguments": args if isinstance(args, dict) else {}})
    u = data.get("usage") or {}
    tin, tout = u.get("prompt_tokens", 0), u.get("completion_tokens", 0)
    pin, pout = PRICES.get(model, (0.0, 0.0))
    return Reply(msg.get("content") or "", calls, tin, tout, (tin * pin + tout * pout) / 1e6, data.get("model", name))
