#!/usr/bin/env python3
"""Small capped speed and quality trial of the SCX.ai OpenAI-compatible API.

Reads the key from SCX_API_KEY only. Never writes the key anywhere.
Synthetic prompts only.
"""
import json
import os
import re
import statistics
import sys
import time

import requests

BASE = "https://api.scx.ai/v1"
KEY = os.environ["SCX_API_KEY"]
HEAD = {"Authorization": f"Bearer {KEY}", "Content-Type": "application/json"}
MAX_TOKENS = 1024
SPEND_CAP_AUD = 1.40  # about US$0.90

PROMPTS = {
    "a": "Reply with the single word OK.",
    "b": "Summarise in 3 bullet points: Tailscale is a mesh VPN built on WireGuard that connects devices by identity.",
    "c": "Write a Python function that returns the n-th Fibonacci number iteratively, with a docstring.",
    "d": "What is 17 * 23? Answer with the number only.",
    "e": 'Return JSON {"city": string, "country": string} for Sydney.',
}

TOOL = {
    "type": "function",
    "function": {
        "name": "get_weather",
        "description": "Get the current weather for a city.",
        "parameters": {
            "type": "object",
            "properties": {"city": {"type": "string"}},
            "required": ["city"],
        },
    },
}


def redact(text):
    return (text or "").replace(KEY, "REDACTED")[:800]


def strip_think(text):
    return re.sub(r"<think>.*?</think>", "", text or "", flags=re.S).strip()


def check(pid, text):
    t = strip_think(text)
    if pid == "a":
        return t.strip(" .\n*`\"'").upper() == "OK"
    if pid == "b":
        bullets = [l for l in t.splitlines() if re.match(r"^\s*([-*•]|\d+[.)])\s+", l)]
        return len(bullets) == 3
    if pid == "c":
        return "def " in t and ('"""' in t or "'''" in t) and ("for " in t or "while " in t)
    if pid == "d":
        return t.strip(" .\n*`") == "391"
    if pid == "e":
        m = re.search(r"\{.*\}", t, flags=re.S)
        try:
            obj = json.loads(m.group(0) if m else t)
        except Exception:
            return False
        return (str(obj.get("city", "")).lower() == "sydney"
                and str(obj.get("country", "")).lower() == "australia")
    return False


def body(model, pid, stream):
    b = {"model": model, "messages": [{"role": "user", "content": PROMPTS[pid]}],
         "max_tokens": MAX_TOKENS, "temperature": 0}
    if pid == "e":
        b["response_format"] = {"type": "json_object"}
    if stream:
        b["stream"] = True
        b["stream_options"] = {"include_usage": True}
    return b


def call_plain(model, pid):
    t0 = time.perf_counter()
    r = requests.post(f"{BASE}/chat/completions", headers=HEAD, json=body(model, pid, False), timeout=180)
    total = time.perf_counter() - t0
    rec = {"model": model, "prompt": pid, "mode": "non_stream", "status": r.status_code,
           "total_s": round(total, 3)}
    if r.status_code != 200:
        rec["error"] = redact(r.text)
        return rec
    j = r.json()
    msg = j["choices"][0]["message"]
    usage = j.get("usage") or {}
    rec.update(_usage(usage, total))
    rec["answer"] = strip_think(msg.get("content"))[:600]
    rec["has_reasoning"] = bool(msg.get("reasoning_content") or msg.get("reasoning")
                               or "<think>" in (msg.get("content") or ""))
    rec["finish_reason"] = j["choices"][0].get("finish_reason")
    rec["correct"] = check(pid, msg.get("content"))
    return rec


def _usage(usage, total):
    out = usage.get("completion_tokens")
    return {"prompt_tokens": usage.get("prompt_tokens"), "output_tokens": out,
            "tokens_per_s": round(out / total, 1) if out and total else None}


def call_stream(model, pid):
    t0 = time.perf_counter()
    first_any = first_answer = None
    content, usage, finish, reasoning = [], {}, None, False
    with requests.post(f"{BASE}/chat/completions", headers=HEAD, json=body(model, pid, True),
                       timeout=180, stream=True) as r:
        rec = {"model": model, "prompt": pid, "mode": "stream", "status": r.status_code}
        if r.status_code != 200:
            rec["error"] = redact(r.text)
            rec["total_s"] = round(time.perf_counter() - t0, 3)
            return rec
        for line in r.iter_lines(decode_unicode=True):
            if not line or not line.startswith("data:"):
                continue
            data = line[5:].strip()
            if data == "[DONE]":
                break
            try:
                j = json.loads(data)
            except Exception:
                continue
            if j.get("usage"):
                usage = j["usage"]
            for ch in j.get("choices") or []:
                d = ch.get("delta") or {}
                now = time.perf_counter() - t0
                if d.get("reasoning_content") or d.get("reasoning"):
                    reasoning = True
                    first_any = first_any or now
                if d.get("content"):
                    first_any = first_any or now
                    first_answer = first_answer or now
                    content.append(d["content"])
                finish = ch.get("finish_reason") or finish
    total = time.perf_counter() - t0
    text = "".join(content)
    rec.update({"ttft_s": round(first_any, 3) if first_any else None,
                "time_to_first_answer_token_s": round(first_answer, 3) if first_answer else None,
                "total_s": round(total, 3)})
    rec.update(_usage(usage, total))
    # Decode speed: tokens over the time after the first token.
    if usage.get("completion_tokens") and first_any and total > first_any:
        rec["decode_tokens_per_s"] = round(usage["completion_tokens"] / (total - first_any), 1)
    rec["answer"] = strip_think(text)[:600]
    rec["has_reasoning"] = reasoning or "<think>" in text
    rec["finish_reason"] = finish
    rec["correct"] = check(pid, text)
    return rec


def call_tool(model):
    b = {"model": model, "temperature": 0, "max_tokens": MAX_TOKENS, "tools": [TOOL],
         "tool_choice": "auto",
         "messages": [{"role": "user", "content": "What is the weather in Adelaide right now?"}]}
    t0 = time.perf_counter()
    r = requests.post(f"{BASE}/chat/completions", headers=HEAD, json=b, timeout=180)
    total = time.perf_counter() - t0
    rec = {"model": model, "prompt": "tool", "mode": "non_stream", "status": r.status_code,
           "total_s": round(total, 3)}
    if r.status_code != 200:
        rec["error"] = redact(r.text)
        rec["correct"] = False
        return rec
    j = r.json()
    msg = j["choices"][0]["message"]
    rec.update(_usage(j.get("usage") or {}, total))
    calls = msg.get("tool_calls") or []
    ok = False
    if calls:
        fn = calls[0].get("function") or {}
        try:
            args = json.loads(fn.get("arguments") or "{}")
            ok = fn.get("name") == "get_weather" and "adelaide" in str(args.get("city", "")).lower()
        except Exception:
            ok = False
        rec["tool_call"] = {"name": fn.get("name"), "arguments": fn.get("arguments")}
    else:
        rec["answer"] = strip_think(msg.get("content"))[:300]
    rec["finish_reason"] = j["choices"][0].get("finish_reason")
    rec["correct"] = ok
    return rec


def main():
    models_json = json.loads(open(sys.argv[1]).read().splitlines()[0])
    prices = {m["id"]: m["pricing"] for m in models_json["data"]}
    models = sys.argv[2].split(",")
    calls, spend = [], 0.0

    def cost(rec):
        p = prices[rec["model"]]
        return ((rec.get("prompt_tokens") or 0) * float(p["prompt"])
                + (rec.get("output_tokens") or 0) * float(p["completion"]))

    for model in models:
        for pid in PROMPTS:
            for fn in (call_plain, call_stream):
                if spend > SPEND_CAP_AUD:
                    print("spend cap reached", file=sys.stderr)
                    break
                try:
                    rec = fn(model, pid)
                except Exception as exc:
                    rec = {"model": model, "prompt": pid, "mode": fn.__name__, "error": redact(str(exc))}
                rec["cost_aud"] = round(cost(rec), 6)
                spend += rec["cost_aud"]
                calls.append(rec)
                print(json.dumps({k: rec.get(k) for k in ("model", "prompt", "mode", "status", "ttft_s",
                                                          "total_s", "output_tokens", "correct")}),
                      file=sys.stderr)
        rec = call_tool(model)
        rec["cost_aud"] = round(cost(rec), 6)
        spend += rec["cost_aud"]
        calls.append(rec)
        print(json.dumps({k: rec.get(k) for k in ("model", "prompt", "status", "correct")}), file=sys.stderr)

    summary = []
    for model in models:
        mc = [c for c in calls if c["model"] == model]
        st = [c for c in mc if c.get("mode") == "stream" and c.get("ttft_s")]
        tps = [c["tokens_per_s"] for c in mc if c.get("tokens_per_s")]
        dtps = [c["decode_tokens_per_s"] for c in st if c.get("decode_tokens_per_s")]
        nonstream = {c["prompt"]: c.get("correct") for c in mc if c.get("mode") == "non_stream"}
        tool = next((c for c in mc if c["prompt"] == "tool"), {})
        summary.append({
            "model": model,
            "median_ttft_s": round(statistics.median([c["ttft_s"] for c in st]), 3) if st else None,
            "median_tokens_per_s_end_to_end": round(statistics.median(tps), 1) if tps else None,
            "median_decode_tokens_per_s": round(statistics.median(dtps), 1) if dtps else None,
            "correct_of_6": sum(1 for v in nonstream.values() if v),
            "correct_note": "a-e non-streaming plus the tool call",
            "stream_correct_of_5": sum(1 for c in mc if c.get("mode") == "stream" and c.get("correct")),
            "tool_call_ok": tool.get("correct"),
            "errors": sum(1 for c in mc if c.get("status") != 200),
            "spend_aud": round(sum(c.get("cost_aud", 0) for c in mc), 5),
        })
    print(json.dumps({"calls": calls, "summary": summary, "spend_aud": round(spend, 5)}))


if __name__ == "__main__":
    main()
