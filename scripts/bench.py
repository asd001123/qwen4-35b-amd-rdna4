#!/usr/bin/env python3
"""Measure decode and prefill the way docs/01-results.md does.

One warm-up run, then N measured runs, single-stream, thinking off. Reports
per-run and summary decode, using the server's own timings block rather than
wall-clock subtraction, so tokenisation and network are excluded.

    python bench.py --model qwen4-35b-a3b-ud-iq4_xs --runs 4

The model id must match the run config's model_name, or Strata silently drops
MTP and the picture reader (docs/03 step 5).
"""

from __future__ import annotations

import argparse
import json
import statistics
import sys
import time
import urllib.request

PROMPT = "Explain what a neural network is in three sentences."


def one(url: str, model: str, prompt: str, max_tokens: int,
        temperature: float) -> dict:
    body = json.dumps({
        "model": model,
        "messages": [{"role": "user", "content": prompt}],
        "max_tokens": max_tokens,
        "stream": False,
        "temperature": temperature,
    }).encode()
    req = urllib.request.Request(
        url + "/v1/chat/completions", data=body,
        headers={"Content-Type": "application/json"})
    t0 = time.time()
    resp = urllib.request.urlopen(req, timeout=1800)
    data = json.loads(resp.read())
    wall = time.time() - t0

    timings = data.get("timings") or {}
    usage = data.get("usage") or {}
    decode = timings.get("predicted_per_second")
    if decode is None:
        # llama.cpp-style servers omit timings; fall back to usage vs wall.
        n = usage.get("completion_tokens") or 0
        decode = n / wall if wall else 0.0
    return {
        "decode": decode,
        "prefill": timings.get("prompt_per_second"),
        "completion_tokens": usage.get("completion_tokens"),
        "prompt_tokens": usage.get("prompt_tokens"),
        "wall": wall,
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default="http://127.0.0.1:8080")
    ap.add_argument("--model", default="qwen4-35b-a3b-ud-iq4_xs")
    ap.add_argument("--runs", type=int, default=4)
    ap.add_argument("--max-tokens", type=int, default=250)
    ap.add_argument("--temperature", type=float, default=0.7)
    ap.add_argument("--prompt", default=PROMPT)
    a = ap.parse_args()

    try:
        urllib.request.urlopen(a.url + "/v1/models", timeout=5)
    except Exception as exc:                                # noqa: BLE001
        print("server not reachable at %s: %s" % (a.url, exc))
        return 1

    print("warm-up ...", flush=True)
    one(a.url, a.model, "Hi", 16, a.temperature)

    decode, prefill = [], []
    for i in range(a.runs):
        r = one(a.url, a.model, a.prompt, a.max_tokens, a.temperature)
        print("  run %d: %6.1f tok/s decode  (%s tokens, %.1fs)"
              % (i + 1, r["decode"], r["completion_tokens"], r["wall"]))
        decode.append(r["decode"])
        if r["prefill"]:
            prefill.append(r["prefill"])

    print()
    print("decode  mean %.1f  median %.1f  min %.1f  max %.1f  (n=%d)"
          % (statistics.mean(decode), statistics.median(decode),
             min(decode), max(decode), len(decode)))
    if prefill:
        print("prefill mean %.1f t/s" % statistics.mean(prefill))
    return 0


if __name__ == "__main__":
    sys.exit(main())
