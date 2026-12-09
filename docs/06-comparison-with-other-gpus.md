# 06 — Published figures for other GPUs

These are **other people's measurements**, quoted with their source. They are not
repeated here. They matter because they answer the question this repository
cannot: is 58 tok/s good, or is the card the problem?

| GPU | VRAM | Model / context | Decode | Source |
| --- | ---: | --- | ---: | --- |
| **RX 9060 XT** (this repo) | 16 GB | GGUF IQ4_XS, 128K | **58 t/s** | measured here |
| RTX 5060 Ti | 16 GB | UD-Q4_K_XL, 512K | **126 – 133 t/s** | [Strata #8107](https://github.com/Niko1221/Strata/issues/8107) |
| RTX 3090 + RTX 5060 Ti | 24 + 16 GB | UD-Q4_K_XL, layer split | 183 – 202 t/s | same |
| RTX 3090 alone | 24 GB | UD-Q4_K_XL | 199 – 212 t/s | same |
| RTX 4060 Laptop | 8 GB | GGUF IQ4_XS, 128K | 63.3 t/s; 77.3 t/s median in daily use | [Strata #8677](https://github.com/Niko1221/Strata/issues/8677) |
| RTX 4070 Laptop | 8 GB | Qwen4, 128K | 48.8 t/s | [Sisyphbaous-DT-Project](https://github.com/Sisyphbaous-DT-Project/qwen4-35b-a3b-strata-4070laptop) |
| RX 7900 XTX | 24 GB | IQ3_KS, various | 122 – 151 t/s | [Avalon](https://github.com/freriadoc/Avalon) |
| Radeon AI PRO R9700 | 32 GB | — | 86.6 t/s | same, user-reported |

## Reading the table

**The 8 GB RTX 4060 beats this 16 GB AMD card** — 63-77 against 58, with half
the VRAM and, in that report, 64 GB of RAM against 32 here. That is not a
hardware result. The 4060 is running the identical engine, format and quant.
What differs is that CUDA is the path Strata is primarily tuned and tested on,
and the RDNA4 HIP path carries a list of architecture-specific bugs (gfx1200
tuning tables missing, `SH_STREAM` hanging, `LANECELL` defaulting the wrong way
for this model — all in [04](04-tunings-that-did-and-did-not-help.md)).

**The RTX 5060 Ti at 126-133 t/s is the fair comparison** for anyone considering
a purchase: 16 GB to 16 GB, same model, roughly 2.3× the speed at twice the
precision (Q4_K_XL, 4.69 bits).

## What the numbers do not say

- Threading, tuning and quant differ between every row. None of these is a
  controlled cross-vendor benchmark.
- The 7900 XTX figures come from Avalon, a tuned llama.cpp fork, not Strata —
  comparing them to Strata results measures the fork as much as the card.
- The R9700 figure is a user report the Avalon maintainers explicitly mark as
  unverified on their side.

## If you are choosing hardware for this model

In rough order of what the numbers support:

1. **RTX 5060 Ti 16 GB** — 2.3× this card's speed at higher precision.
2. **RTX 4060 / 4070 (8 GB+)** — slower than a 5060 Ti but still ahead of here,
   because of driver and kernel maturity rather than silicon.
3. **This card, if you already own it** — 58 t/s at 128K with a 4.25-bit model is
   usable, and this repository exists to get you there.

An AMD card with 24 GB (7900 XTX, R9700) is reported between 86 and 151 t/s, so
VRAM does recover most of the gap on AMD — via Avalon rather than Strata.
