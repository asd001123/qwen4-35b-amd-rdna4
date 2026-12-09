# Qwen4-35B-A3B on AMD RX 9060 XT 16 GB (gfx1200, RDNA4) — Windows

Everything here was measured on one machine, on 2026-12-09. No number is
projected: each one comes from a run whose log is summarised below.

**Short version: Strata with the Unsloth `UD-IQ4_XS` GGUF runs this 35B MoE
model at 58 tok/s decode on a 16 GB AMD card, at 128K context, with 4.25 bits
per expert weight.** Every other route tried on the same card was slower, or
faster only by shrinking the context to something unusable.

---

## The machine

| Part | Detail |
| --- | --- |
| GPU | AMD Radeon RX 9060 XT 16 GB, `gfx1200` (RDNA4), driver 32.0.32015.7029 |
| CPU | 6 cores |
| RAM | 32 GB |
| OS | Windows 11 |
| Model | Qwen4-35B-A3B (35B total, ~3B active per token, 256 experts, 40 layers) |

Two numbers about the GPU matter more than its name:

- **Vulkan reports 15,419 MiB free; Strata's HIP path gets 12,820 MiB.**
  The difference is the Windows WDDM reserve plus Strata's own MTP reservation.
  Whatever engine you use, plan against the smaller figure.
- **Measured memory bandwidth is about 280 GB/s.** Decode speed is almost
  entirely `bandwidth ÷ bytes read per token`, and this card obeys that rule
  closely (see [docs/07-why-speed-works-this-way.md](docs/07-why-speed-works-this-way.md)).

---

## Results

All decode figures are single-stream, thinking off, `temperature 0.7`, 250-token
cap, three or four runs after one warm-up, medians or means as noted.

| Route | Model | Context | Decode | Quality (bits/expert) | Verdict |
| --- | --- | ---: | ---: | ---: | --- |
| Strata | `.strata` Balanced | 128K | **14 t/s** | 4.85 | Too slow — 43% of experts over PCIe |
| Strata | `.strata` Compact | 128K | **48.4 t/s** | 2.13 | Works, but template-flat output |
| llama.cpp Vulkan | `UD-IQ2_XXS` GGUF | 32K | **79.5 t/s** | 1.93 | Fast, but 32K context is unusable |
| llama.cpp Vulkan | `UD-IQ2_XXS` GGUF | 128K | **21 t/s** | 1.93 | 128K does not fit — 4× slower |
| **Strata** | **`UD-IQ4_XS` GGUF** | **128K** | **58.0 t/s** | **4.25** | **Best on this card** |

The last row is the point of the repository: **20% faster than Compact while
doubling the precision**, at the full 128K context.

### Why the Vulkan number is not a win

Vulkan reached 79.5 tok/s only with `-c 32768`. At `-c 131072` the same model,
same engine, dropped to 21 tok/s: the KV cache pushed roughly 8% of the experts
out of VRAM, and a single PCIe round trip per token costs more than everything
saved. A local model that cannot hold the conversation is not faster than one
that can. If your use is short prompts, Vulkan at 32K is genuinely faster — but
for an agent harness like DeepSeek Harness, 32K is a few turns.

---

## What to install

1. **Strata 0.2.29** (app or Terminal) — https://github.com/Niko1221/Strata/releases
2. **The `q4_lite` engine for gfx1200.** The Windows installer ships no engine for
   AMD; on first start it fetches one, which failed on this machine (see
   [docs/05-known-pitfalls.md](docs/05-known-pitfalls.md)). Install it by hand:

   ```
   strata components install-file strata-q4-lite-0.1.76-windows-x86_64-hip-rx9070.tar.gz
   ```

   The `0.1.73` engine is **not enough** — it has no `strata-q4-lite.exe`, so
   `.strata` builds are invisible to it. `0.1.76` is the first with both programs.

3. **The model, from the pinned revision.** This is the trap that cost the most
   time: Strata pins `unsloth/Qwen4-35B-A3B-GGUF` at commit
   `85a51187d937d87d799be9a10fa30732ee31432c` and verifies a SHA-256 per shard.
   Downloading from `main` gives byte-identical *sizes* with a different
   *content* hash, and Strata rejects the file. Use the script.

---

## Quick start

```bat
:: 1. fetch the model (resumable, multi-threaded, from hf-mirror.com)
python scripts\fetch-iq4-xs.py

:: 2. start it
scripts\start-iq4-xs.bat
```

Service comes up on `http://127.0.0.1:8080/v1`, OpenAI-compatible.

`start-iq4-xs.bat` sets two environment variables that were measured on this
card; both are explained in
[docs/04-tunings-that-did-and-did-not-help.md](docs/04-tunings-that-did-and-did-not-help.md).

---

## Contents

| Document | What it covers |
| --- | --- |
| [docs/01-results.md](docs/01-results.md) | Every run, with the config that produced it |
| [docs/02-format-and-quant-choice.md](docs/02-format-and-quant-choice.md) | Why GGUF beat `.strata` here, and which quant to pick |
| [docs/03-install-walkthrough.md](docs/03-install-walkthrough.md) | Step by step, including the pinned-revision trap |
| [docs/04-tunings-that-did-and-did-not-help.md](docs/04-tunings-that-did-and-did-not-help.md) | The gfx1200 switches, A/B measured on this card |
| [docs/05-known-pitfalls.md](docs/05-known-pitfalls.md) | Every failure met, with its symptom and fix |
| [docs/06-comparison-with-other-gpus.md](docs/06-comparison-with-other-gpus.md) | Published figures for 4060 / 4070 / 5060 Ti, and what they mean |
| [docs/07-why-speed-works-this-way.md](docs/07-why-speed-works-this-way.md) | The bandwidth model, and why MoE changes it |

Scripts: `fetch-iq4-xs.py` (download), `start-iq4-xs.bat` (launch),
`bench.py` (measure decode/prefill).

---

## What this is not

- **Not a claim that AMD beats NVIDIA.** The same model on a 16 GB RTX 5060 Ti is
  reported at 126-133 tok/s. See [docs/06](docs/06-comparison-with-other-gpus.md).
  This repository is about getting the most out of one specific AMD card.
- **Not measured beyond this card.** gfx1201 (RX 9070) may behave differently;
  several switches here are gfx12-wide but were tuned on gfx1200.
- **Not a quality benchmark.** The quality column is bits per expert weight,
  taken from Strata's and Unsloth's published figures, not from a task suite.
  A prose sample for Compact and IQ4_XS is included in
  [docs/01-results.md](docs/01-results.md) so you can judge the difference yourself.

---

## Licence

Text and scripts: MIT. The model is Apache-2.0 (Qwen), the GGUF build is
Unsloth's, the engine is Strata's (MIT).
