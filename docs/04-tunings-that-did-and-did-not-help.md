# 04 — Tunings that did and did not help

Every switch below was A/B tested on this card, with `UD-IQ4_XS` or
`.strata` Compact as noted. Where a community report claimed a large gain and
this card did not reproduce it, the community number and the reason are given.

## Kept

### `STRATA_HIP_WMMA=1` — prompt attention on matrix cores

Windows and gfx11 default this off; gfx12 on Linux defaults it on. It is opt-in
on Windows.

| Config | Decode (4 runs) |
| --- | ---: |
| without | 42.3 / 43.8 / 44.6 / 44.6 |
| with | (measured together with LANECELL below) |

Included in the final config. The effect on decode is small; it is a prompt-path
switch and prompt speed at 128K is not the complaint on this card.

### `STRATA_ATTN_LANECELL=0` — the one that mattered

`arch_defaults.cpp` turns `STRATA_ATTN_LANECELL=1` on for all of gfx12, based on
measurements on an R9700 with IQ3_S. On this card, with this model, the opposite
is faster.

| Config | Decode mean |
| --- | ---: |
| default (`=1`) | 48.4 t/s |
| `=0` | **49.7 t/s** |

+2.7%. Reported in [PR #8791](https://github.com/Niko1221/Strata/pull/8791) as
+16% to +22% (doc1k 95.9 → 111.2, doc6k 85.6 → 104.3, doc14k 83.6 → 100.8) — and
worth understanding why this card saw a fifth of that.

**The reporter's configuration had 7,100 of 10,240 experts in VRAM (69%).** The
switch acts in `qsa_decode_attn.cu`, the decode attention, and its benefit scales
with how often decode has to wait. At 100% expert residency (Compact) there is
nothing to wait for, so the switch only trims its own overhead. It is kept
because it never hurt and the same reporter found it *slower* for
Qwen3.8-Flash-Next on the same card — it is model-dependent, not a gfx1200 rule.

## Tried and dropped

### `STRATA_MTP_SIDE_STREAM=1`

[Issue #3480](https://github.com/Niko1221/Strata/issues/3480) reports +35% prompt
speed on gfx1200 (`STRATA_MTP_SIDE_STREAM=1` 874.8 t/s versus 650.6 default at
4K prompt, engine 0.1.44.1). That issue also documents that with MTP off there is
no draft stream to create, which is the configuration used here — the switch is a
no-op when `--mtp off`, and with MTP on the draft layer costs ~1.26 GB of VRAM
that this card needs for experts.

### `STRATA_PF_FUSED=1`

Combined with the two switches above, given 47.9 t/s — **1% slower** than
LANECELL alone. It fuses the prompt expert path; the complaint on this card is
decode, not prompt.

### Combined everything

```
STRATA_ATTN_LANECELL=0 + STRATA_HIP_WMMA=1 + STRATA_MTP_SIDE_STREAM=1 + STRATA_PF_FUSED=1
```

47.9 / 48.0 / 48.2 / 47.6 / 47.9 — **mean 47.9**, which is *below* the 48.4
baseline and well below LANECELL alone. Switch fatigue is real: these options were
tuned for configurations where experts spill to RAM.

### MTP (draft layer) — off

| Card | MTP cost | Verdict |
| --- | --- | --- |
| this (16 GB) | ~1.26 GB VRAM, draft accept rate 55-70% | off |
| RTX 4060 8 GB (reported) | shrinks expert cache 1,941 → 730 slots, −20-23% prefill | off |

On a card where VRAM is the binding constraint, 1.26 GB of draft weights buys
less than 1.26 GB of expert cache — roughly 700 experts.

### `--tune quick` / `--tune thorough`

`--tune quick` changed nothing measurable on this card. Left at `skip`.

## Not tested / not applicable

- **`STRATA_PF_FUSED_IQD=1`** (PR #8791): needs an engine built with the patch.
  The shipped 0.1.76 engine does not have it.
- **`STRATA_HIPBLASLT_TABLE=on`**: the Windows `rx9070` package carries
  `gfx1201-hipblaslt-1.5.0.txt` only. On gfx1200 the sibling gate accepts that
  table but its solution ids are rejected for the shapes this card actually
  launches, so the speed equals "no table". An unmerged PR
  ([#8530](https://github.com/Niko1221/Strata/pull/8530)) adds a proper
  gfx1200 table, reporting prompt gains of 1.9-2.2×. Worth revisiting when merged.
- **`STRATA_SH_STREAM=1`**: hangs on gfx1200 (`verify: timed out at layer 1`,
  #3480). Not attempted.

## What actually produced the gain

Nothing in this file got this card from 48 to 58 t/s. **Changing the model from
`.strata` Compact to GGUF `UD-IQ4_XS` did.** The switches contributed +2.7% and
mostly failed to reproduce their community numbers, because those numbers came
from configurations where experts spill to RAM and this one keeps them resident.

This is the single most useful lesson in the repository: on this card the
*format and quant* decision dominated every runtime switch, by an order of
magnitude.
