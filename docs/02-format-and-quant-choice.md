# 02 — Format and quant choice

Two decisions decide everything on this card: which file format, and which
precision.

## `.strata` vs GGUF

Strata ships its own `.strata` format (Compact / Balanced / Ultra) and also
runs standard GGUF. They are not interchangeable in speed.

A measurement from a **different, weaker machine** (RTX 4060 Laptop 8 GB) makes
the point more cleanly than anything available on this card, because that
reporter ran both on the same machine:

| Format on the same 8 GB card | Prefill | Decode |
| --- | ---: | ---: |
| `.strata` Balanced | 130 – 133 t/s | **~16 t/s** |
| GGUF `UD-IQ4_XS` | 1,871 t/s | **63 – 77 t/s** |

Source: [Strata issue #8677](https://github.com/Niko1221/Strata/issues/8677).

On this card the gap was smaller but in the same direction: Compact
(`.strata`, 2.13 bits, 11.49 GB) gave 48.4 t/s, and `UD-IQ4_XS` (GGUF,
4.25 bits, 20.52 GB) gave 58.0 t/s. **The GGUF route was faster while being
twice as precise and twice as large.**

Why: `.strata` trades everything for footprint. It stores hot experts at high
precision (4.19 bits) and cold ones at 1.81, so the *average* is 2.13 while the
*hot path* stays wide. GGUF's uniform quantisation reads proportionally to its
stated bit width. On a card where decode is bandwidth-bound and the model does
not fit anyway, a uniform 4-bit GGUF that the engine can cache intelligently wins.

### When `.strata` is the right choice

- **Very little RAM.** `UD-IQ4_XS` needs ~11.5 GB of PLE table resident plus
  headroom; `.strata` Compact needs less.
- **You want the smallest download.** Compact is 11.49 GB against 32 GB.
- **A 12 GB card with no headroom.** Compact at 8.00 GB of experts leaves room
  for a 128K KV cache where IQ4_XS cannot fit its 20.52 GB.

## Which quant, on 15.42 GB of usable VRAM

Unsloth publishes two shards per build; **shard 2 is the 11.52 GB PLE table and
is the same file for every quant** — only shard 1 changes. So "does it fit"
means shard 1 against your VRAM.

| Quant | bits/expert | Shard 1 | Fits 15.42 GB? | Note |
| --- | ---: | ---: | --- | --- |
| UD-IQ1_S | 1.56 | 9.75 GB | yes | too lossy to be worth it |
| UD-IQ2_XXS | 1.93 | 11.88 GB | yes | measured: 79.5 t/s at 32K only |
| UD-IQ2_XS | 2.06 | 12.95 GB | yes | ~Compact quality; no reason to |
| UD-IQ2_S | 2.19 | 14.02 GB | barely | ~Compact quality |
| UD-IQ2_M | 2.31 | 15.09 GB | no | |
| UD-IQ3_XXS | 3.06 | 17.22 GB | no | **Strata's own pick for 12-16 GB cards** |
| UD-IQ3_S | 3.19 | 18.29 GB | no | |
| **UD-IQ4_XS** | **4.25** | **20.52 GB** | **no — but best measured** | **chosen** |
| UD-Q4_K_M | 4.50 | 23.66 GB | no | |
| UD-Q4_K_XL | 4.69 | 24.72 GB | no | nearest match to `.strata` Balanced (4.85) |

Two surprises worth stating plainly:

- **The quant that fits best is not the quant that runs best.** `UD-IQ4_XS`
  does not fit, and is still 20% faster than the Compact build that does.
  Strata's expert cache is good enough that a larger, better model with a
  partial cache beats a smaller one with a perfect cache.
- **Strata's own documentation recommends `UD-IQ3_XXS` for 12-16 GB cards**
  ("the smallest, for 12 to 16 GB cards" — `qwen4_family.py`). That
  recommendation is about *fitting*, not about *speed*. On this card the
  measured result contradicts it. Try IQ3_XXS if you want the safe option;
  IQ4_XS won here.

### The near-miss worth knowing about

`UD-Q4_K_XL` at 4.69 bits is the closest match to `.strata` Balanced (4.85) and
would be the natural "Balanced quality in GGUF form" pick. It does not fit and
was not measured. If you have more VRAM than 16 GB, start there.
