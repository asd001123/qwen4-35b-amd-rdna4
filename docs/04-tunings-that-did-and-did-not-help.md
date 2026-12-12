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

### MTP (draft layer) — ON (revised 2026-12-12)

This was listed as "off" on a VRAM argument, not on a decode measurement. The
measurement now exists and it says on: **61.8 → 81.7 t/s median (+32%)**, same
model, same pack, same 128K context, same protocol, five runs each.

| | decode median | decode mean | prefill | VRAM for the drafter |
| --- | ---: | ---: | ---: | ---: |
| MTP off | 61.8 | 59.1 | 158 t/s | — |
| **MTP on** | **81.7** | **77.4** | 144 t/s | 1955 MiB |

Draft acceptance 54-66% (`drafts accepted 44 of 76`). The drafter does not push
experts out: the engine reported 100% of experts in VRAM and ~600 MiB of VRAM
free after load. The old reasoning assumed the 1.3 GB would come out of the
expert cache; with this pack at 128K it does not.

What is still true from the old note:

- The RTX 4060 8 GB report (expert cache 1,941 → 730 slots, −20-23% prefill)
  stands. **8 GB is where the trade turns bad**, not 16 GB.
- **Context: 256K is measured, not assumed.** Same pack, same drafter, only
  `--max-context` changed: 61.9 t/s with the drafter off, 72.2 warm with it on
  (128K: 61.8 / 81.7). So the gain falls from +32% to +17% and the absolute
  number loses ~12%. The 256K KV pool (2.58 GiB pinned, 32768 of 262144 cells
  in VRAM) leaves 600 MiB free after load; draft acceptance does not fall
  (60-78%), so it is bandwidth, not guessing. Raising `--kv-resident` or
  dropping `--spec` to 2 is the untested next lever here.

How to turn it on (the launcher alone will not do it — see docs/05 pitfall 8):

```
python <strata>\control\tools\mtp_qwen4_rt.py \
  --gguf mtp-Qwen4-35B-A3B-Q8_0.gguf --out mtp\rt
```

then point the run config at that **directory** (`qwen4_mtp`, `mtp`: true, and
`--mtp <dir>` in `args`) and start with `serve\server.py --config <that json>`.
`scripts\enable-mtp.py` does both steps. Verify with the engine log: it must
print `strata mtp: draft layer loaded` and later `drafts accepted N of M`.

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

### `--kv-resident` - worth ~5% at 256K, nothing at 128K (corrected)

First reported here as +9% / +21%; a proper sweep (one load per point, a full
250-token warm-up, five runs) shrank that:

| Context | 16384 | 20480 | 24576 | 32768 | 65536 |
| --- | ---: | ---: | ---: | ---: | ---: |
| 128K | 86.7 | 89.3 | 88.4 | 87.5 | 86.3 |
| 256K | 88.2 | 86.6 | - | 81.5 | 84.3 |

At 128K it is noise across a 4x range. At 256K, 16384-20480 is ~5% ahead of
32768, which is what the tight VRAM (599 MiB free after load) rewards. The
original +21% was a cold-cache artifact, not a tuning win.

Keep 20480: never worse, sometimes better, and it leaves more headroom for the
desktop. 16384 is accepted by the engine even though the help text says the
minimum is 20480.

### The measurement trap that made those numbers look bigger

The first real answer after a load is 20-40% slower than the steady state (see
docs/01 Run 9). `scripts/bench.py` warms with a 16-token "Hi", which does not
clear it. Discard the first measured run, or warm with a 250-token answer.
Every tuning delta smaller than ~10% in these documents needs that care.
