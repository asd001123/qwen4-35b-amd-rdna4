# 01 — Every run

Machine: RX 9060 XT 16 GB (gfx1200), 32 GB RAM, Windows 11. Model:
Qwen4-35B-A3B throughout. All decode figures single-stream, thinking off,
temperature 0.7, 250-token cap, one warm-up then three-four runs.

## Summary

| # | Engine | Model | Context | Decode (t/s) | Prefill (t/s) | Notes |
| --- | --- | --- | ---: | ---: | ---: | --- |
| 1 | Strata 0.1.73 | `.strata` Balanced | 128K | 13.8 – 15.5 | ~115 | 60% of experts in VRAM |
| 2 | Strata 0.1.76 | `.strata` Compact | 128K | 42.3 – 49.5 | ~115 | 100% of experts in VRAM |
| 3 | llama.cpp Vulkan b13095 | `UD-IQ2_XXS` | 32K | 42.3 – 79.5 | 1400 | 100% of experts in VRAM |
| 4 | llama.cpp Vulkan b13095 | `UD-IQ2_XXS` | 128K | 19.3 – 24.9 | — | ~8% of experts pushed to RAM |
| 5 | **Strata 0.1.76** | **`UD-IQ4_XS`** | **128K** | **56.0 – 59.2** | ~115 | **chosen** |

## Run 1 — `.strata` Balanced

```
strata launch --family qwen4-35b-a3b --model Balanced --vision off \
  --thinking off --effort off
```

Engine log:

```
experts: 6142 in VRAM (11.59 GiB), 4098 in pinned host memory (6.62 GiB)
tier: 5933 of 9320 chunks of experts on the card (60.9 %)
the model does not fit the card's 16158 MiB free memory
```

Decode 13.8 / 15.5 / 14.8 / 14.3 t/s. The 40% of experts that live in RAM are
read over PCIe on every token that routes to them, and the GPU sat at **8%
utilisation** while waiting. This is the case the hardware cannot fix: a
22.6 GB model on a 12.8 GB effective budget.

## Run 2 — `.strata` Compact

```
strata launch --family qwen4-35b-a3b --model Compact --vision off \
  --thinking off --effort off --mtp off
```

Engine log:

```
experts: 10240 in VRAM (8.00 GiB), 0 in pinned host memory (0.00 GiB)
tier: 4095 of 4095 chunks of experts on the card (100.0 %)
drive reads of experts: 0
```

Decode 42.3 / 43.8 / 44.6 / 44.6 t/s. With later environment variables
(`STRATA_HIP_WMMA=1`, `STRATA_ATTN_LANECELL=0`): 47.5 / 49.6 / 49.7 / 49.6 / 49.9,
**mean 49.7**.

Everything in VRAM, no PCIe traffic, and it still reads ~6.2 GB per token
against a ~5 GB/s-per-1000 effective ceiling. The limit is bytes read: Compact's
experts average 2.13 bits but its frequently-used layers are stored at 4.19, so
the hot path is wider than the average suggests.

### Quality sample — Compact

Prompt: *"Write a vivid 150-word scene: a pelican riding a bicycle. No preamble."*

> Here's a whimsical scene:
>
> ---
>
> **The Scene:**
>
> A large brown pelican, its enormous orange beak slightly agape, wobbles atop a
> vintage penny-farthing bicycle on a coastal boardwalk...

Factually fine (brown pelican and orange beak are correct for the species) but
structurally it is a template: a lead-in, a heading, a separator, and a closing
offer to reformat. This is what 89.3% next-token agreement looks like in prose.

## Run 3 — llama.cpp Vulkan, 32K

`llama-b13095-bin-win-vulkan-x64.zip`, `-ngl 99 -fa 1 -c 32768`.

```
ggml_vulkan: 0 = AMD Radeon RX 9060 XT (...) | int dot: 1 | matrix cores: KHR_coopmat
qwen4exp 35B.A3B IQ2_XXS | pp512  1400.80 ±  96.08 t/s
qwen4exp 35B.A3B IQ2_XXS | tg128    79.51 ±   4.94 t/s
```

The Vulkan backend does detect and use the RDNA4 matrix cores. At this context
length the whole model fits and the number is real — it is just attached to a
context window that does not survive a conversation.

## Run 4 — llama.cpp Vulkan, 128K

Same binary, `-c 131072`. Decode 20.2 / 24.9 / 19.3 / 21.0 t/s.

The arithmetic explains it. 15.42 GB free minus 11.88 GB of experts minus
1.38 GB of 128K KV cache minus ~1.5 GB of attention buffers leaves ~0.66 GB of
expert cache, against 1.69 GB at 32K. Roughly 8% of experts fall out of VRAM,
and one miss per token costs more than the cache gained.

## Run 5 — Strata with `UD-IQ4_XS` GGUF (chosen)

```
strata launch --family qwen4-35b-a3b --model UD-IQ4_XS --vision off \
  --thinking off --effort off --mtp off
```

with `STRATA_HIP_WMMA=1` and `STRATA_ATTN_LANECELL=0`.

Decode 56.0 / 59.2 / 58.9 / 57.9, **mean 58.0 t/s**. Long-output check:
217 tokens at 56.6 t/s.

**20% faster than Compact and 4.25 bits per expert instead of 2.13.**

### Quality sample — IQ4_XS

Same prompt:

> The pelican waddled into the lane with a bicycle leaning against its broad
> back, selecting one with the absentminded care of someone choosing an
> umbrella. Its webbed feet fumbled over pedals two sizes too small, then found
> purchase. The frame creaked under that enormous pouch, swaying like a ship in
> choppy water.
>
> It pedaled. One foot slipped, caught, slammed down. The bicycle lurched
> sideways but recovered, wobble into wobble into rhythm. Wings folded tight
> against the handlebars—no use flapping them; physics remained indifferent to
> intent.
>
> The pouch sagged forward like a hammock full of fishy ghosts, catching wind
> until it billowed behind the bird like an orange parachute. [...]
>
> Cars slowed. Horns stayed silent. Nobody questioned it twice—not in this town,
> not anymore. The pelican kept pedaling, knees knocking together above the
> handlebars, utterly committed to the impossible momentum of simply moving
> forward.

No template, a point of view, and sentences that could not have come from a
form-filling model. The difference between 89.3% and ~95% agreement is visible
in 150 words.
