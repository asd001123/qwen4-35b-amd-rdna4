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
| 6 | **Strata 0.1.76** | **`UD-IQ4_XS` + `mtp\rt`** | **128K** | **75.2 - 88.0** | ~144 | **chosen, MTP on: +32%** |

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


## Run 6 - same model, MTP draft layer on (2026-12-12)

Same machine, same model file, same pack, same environment variables, same
128K context, same prompt and protocol as Run 5. The only change is the MTP
draft layer:

```
python E:\ai\Strata\control\tools\mtp_qwen4_rt.py \
  --gguf mtp-Qwen4-35B-A3B-Q8_0.gguf --out mtp\rt

python E:\ai\Strata\control\serve\server.py --engine strata \
  --config %LOCALAPPDATA%\Strata\install\strata-qwen4-35b-a3b-ud-iq4_xs-mtp.json \
  --port 8080
```

where the run config's `args` carry `--mtp <...>\mtp\rt` and `qwen4_mtp` /
`mtp` say the same. The engine log then shows:

```
strata mtp: draft layer loaded (native Q8_0/Q8_0), 1955 MiB of VRAM (experts 816, dense 580)
...
strata serve: drafts accepted 44 of 76
```

### A/B, same protocol, 5 runs each

| Arm | per-run decode (t/s) | median | mean |
| --- | --- | ---: | ---: |
| MTP off | 50.1 / 59.4 / 61.8 / 62.2 / 61.8 | 61.8 | 59.1 |
| **MTP on** | 58.5 / 75.2 / 81.7 / 83.4 / 88.0 | **81.7** | **77.4** |

Prefill: 158 t/s off, 144 t/s on (within noise on a 3-sentence answer).
Draft acceptance: 54-66% across runs. No expert left the card: the engine
reported 100% of experts in VRAM and ~600 MiB of VRAM still free after load.

A longer-output check (256-token cap, 9 runs, first discarded) gave a median of
83.3 t/s and a best of 89.2 t/s at the same settings.

### Why the earlier verdict was "MTP off"

docs/04 listed MTP as off on the reasoning that ~1.3 GB of draft weights buys
less than the equivalent expert cache on a 16 GB card. That reasoning was not
measured against decode: with the IQ4_XS pack the drafter loads into 1955 MiB
and still leaves every expert on the card, so nothing is traded away. The
cost shows up only when the context or the reserve is pushed further (see
the caveat in docs/04).

## Run 7 - the same MTP pair at 256K context (2026-12-12)

Only `--max-context` changed (131072 -> 262144); the pack, the environment
variables, the drafter and the protocol are Run 6's.

Engine log at load, with the drafter on:

```
strata generate: KV streaming: 32768 of 262144 cells per QSA layer in VRAM, the K/V in 2.58 GiB of pinned RAM
strata mtp: draft layer loaded (native Q8_0/Q8_0), 1955 MiB of VRAM (experts 816, dense 580)
strata serve: 606 MiB of VRAM free with everything loaded
```

| Arm | per-run decode (t/s) | median | mean |
| --- | --- | ---: | ---: |
| MTP off, 256K | 56.2 / 61.5 / 62.3 / 62.1 / 61.9 | 61.9 | 60.8 |
| MTP on, 256K, cold batch | 42.3 / 53.9 / 68.4 / 68.5 / 71.9 | 68.4 | 61.0 |
| **MTP on, 256K, warm batch** | 68.0 / 69.7 / 75.9 / 72.2 / 73.7 | **72.2** | **71.9** |

`--max-context` alone changes nothing without the drafter (61.8 -> 61.9). With
it, the 128K number (81.7) drops to 72.2 at 256K: the KV pool leaves 600 MiB of
VRAM after load, so a verify window costs more expert reads. Acceptance does not
fall (99/151, 107/137, 108/171, 126/174, 131/201 across the runs) - the loss is
bandwidth, not the drafter guessing badly.

Long prompt at 256K allocation (17,480 tokens):

| Call | prefill | decode |
| --- | ---: | ---: |
| first (cold) | 785 t/s | 68.8 t/s |
| second (prompt cached) | - | 72.9 t/s |

So depth is not the cost; the reserved context is.

## Run 8 - `--kv-resident` is the cheapest lever (2026-12-12)

Run 6/7 left one knob named as untested: the KV residency. Tested, and it is
worth more than the context cost it fixes. Everything else unchanged.

| Context | kv-resident | spec | per-run decode (t/s) | median | mean |
| --- | ---: | ---: | --- | ---: | ---: |
| 128K | 32768 | 3 | 58.5 / 75.2 / 81.7 / 83.4 / 88.0 | 81.7 | 77.4 |
| **128K** | **20480** | 3 | 69.4 / 89.3 / 90.7 / 91.0 / 87.3 | **89.3** | **85.5** |
| 256K | 32768 | 3 | 68.0 / 69.7 / 75.9 / 72.2 / 73.7 | 72.2 | 71.9 |
| **256K** | **20480** | 3 | 66.0 / 87.1 / 93.3 / 88.7 / 83.0 | **87.1** | **83.6** |
| 256K | 20480 | 2 | 71.6 / 87.5 / 86.7 / 89.9 / 86.3 | 86.7 | 84.4 |

`--kv-resident N` keeps N cells of each QSA layer in VRAM and streams the rest
from pinned RAM; 20480 is the engine's minimum. Dropping from 32768 to 20480
freed 600 -> 775 MiB of VRAM at 256K, which the expert cache used instead.

`--spec 3` versus `--spec 2` is inside the noise (87.1 vs 86.7 median), so the
window width is not where the time goes.

Long prompt at 128K with kv-resident 20480 (17,480 tokens): prefill 1749 t/s
(12.6 s), decode 78.2 / 90.4. The second call reused the prompt.

Caveat: these are short prompts. The lever trades KV streaming for expert
residency, so a conversation that actually fills the window is the case still to
measure.

## Run 9 - the `--kv-resident` sweep, and a correction (2026-12-12, last)

Run 8 compared two single loads and reported +9% (128K) / +21% (256K) for
`--kv-resident 20480`. Both arms had been measured on a still-cold expert cache,
so both numbers were too high and the 128K one was noise. Re-measured as a
sweep - one load per point, one full 250-token warm-up, five measured runs,
medians:

| Context | 16384 | 20480 | 24576 | 32768 | 65536 |
| --- | ---: | ---: | ---: | ---: | ---: |
| 128K | 86.7 | 89.3 | 88.4 | 87.5 | 86.3 |
| 256K | 88.2 | 86.6 | - | 81.5 | 84.3 |

What survives:

- **At 128K the knob does nothing.** 86.3-89.3 across a 4x range, the same as
  run-to-run spread. Run 8's "+9%" was cold-cache noise.
- **At 256K it matters a little**: 16384-20480 sits ~5% above 32768. Run 8's
  "+21%" was the same cold effect on top of a real ~5%.
- `--spec 3` vs `--spec 2`: noise (87.1 vs 86.7).

Re-measured with the same warm protocol, the drafter is worth more than Run 6
claimed:

| Arm | decode median |
| --- | ---: |
| MTP off, 128K, kv 20480 | 62.0 |
| **MTP on, 128K, kv 20480** | **89.3 (+44%)** |
| MTP off, 256K | 61.9 |
| **MTP on, 256K, kv 20480** | **86.6 (+40%)** |

### The protocol lesson

The first measured answer after a load is 20-40% slow: 53.3 on an arm whose
median is 62.0; 60.7 on an arm whose median is 81.5; 42.3 on an arm whose median
is 68.4. One 16-token "Hi" warm-up does not clear it - a full 250-token answer
does. Every number in this file that was taken from a single cold batch (Runs 6,
7, 8) is superseded by the tables above.
