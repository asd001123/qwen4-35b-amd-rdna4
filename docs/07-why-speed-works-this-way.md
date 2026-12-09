# 07 — Why speed works this way

If you understand one rule you can predict every number in this repository
before running it.

## The rule

**Decode speed ≈ memory bandwidth ÷ bytes read per token.**

Generating one token requires reading every weight that token depends on. Nothing
is reused between tokens except the KV cache, so the arithmetic is trivially
memory-bound: the GPU finishes computing long before the weights have arrived.

Measured on this card: **~280 GB/s**. Three checks against it:

| Model | Size | Predicted | Measured | Efficiency |
| --- | ---: | ---: | ---: | ---: |
| Qwen3.5-9B IQ4_XS (dense) | 4.80 GiB | 58.4 t/s | **58.4 t/s** | 100% |
| Qwen3.8-27B IQ3_XXS (dense) | 10.17 GiB | 27.6 t/s | **22.4 t/s** | 81% |

Dense models follow it almost exactly. That is why "a 9B model runs at 58 t/s and
a 27B at 22" is not a mystery — it is division.

## Why a 35B model is not slower than a 9B one

Qwen4-35B-A3B is a **mixture of experts**. It has 35B parameters total but routes
each token through about 3B of them — 256 experts, a handful active per token.

So the bytes-read-per-token is not the model size. It is roughly:

```
bytes per token ≈ total bytes × (active fraction) + dense trunk + KV cache
```

With 10-15% of experts activated, a 20 GB model can read less per token than a
4.8 GB dense model. **That is the entire reason this model is viable on a 16 GB
card at all.**

The cost is that the experts have to be *somewhere*. Three tiers:

1. **VRAM** — no cost per token.
2. **Host RAM, page-locked** — copied over PCIe, fast enough if rare.
3. **Disk** — read on demand, slow.

## Why one miss is worse than its fraction suggests

Strata's own explanation, from the RX 7900 XTX work: with 10,000 of 10,240
experts resident, a 0.1-1% miss rate still costs "a trip to the far warehouse" on
a regular basis, and each trip forces the whole pipeline to re-synchronise. The
cost of a miss is not proportional to the number of missed experts — it is the
latency of one PCIe round trip, paid on the critical path.

This is measured directly in this repository. Same model, same engine, only the
context length changed:

| Context | Expert cache left over | Decode |
| --- | ---: | ---: |
| 32K | ~1.69 GB | **79.5 t/s** |
| 128K | ~0.66 GB | **21 t/s** |

A 1.03 GB reduction in cache — pushing roughly 8% of experts out — cost 3.8× in
speed. The band between "everything fits" and "a little spills" is a cliff, not
a slope.

## Why GGUF beat `.strata` despite being larger

Both models were fully resident in VRAM in the runs compared (Compact at 8.00 GiB
of experts, IQ4_XS caching what fits of 20.52 GB). The difference is what a token
reads:

- **`.strata` Compact** stores hot experts at 4.19 bits and cold ones at 1.81,
  averaging 2.13. The *average* is small; the *hot path* that every token
  actually reads is wide.
- **GGUF IQ4_XS** is a uniform 4.25 bits. No hot path is wider than stated — but
  Strata caches the most-used experts and the token reads mostly cache.

Counter-intuitive but consistent: a uniform 4-bit model at 58 t/s beating a
hybrid 2-bit model at 48 t/s, because the hybrid's advantage is only visible when
footprint is the constraint, and here it was not.

## Predicting your own configuration

```
1. Get your effective VRAM (Strata reports "card free before … MiB").
2. Subtract the KV cache: 10,560 bytes per token of context.
     32K → 0.35 GB    128K → 1.38 GB    256K → 2.77 GB
3. Subtract ~1.5 GB for attention buffers and the reserve.
4. What is left is your expert cache. Compare it to the model's expert bytes.
5. If the cache is smaller, expect the cliff, not a gentle slope.
```

On this card at 128K: `12.82 - 1.38 - 1.5 ≈ 10 GB` of expert cache against
20.52 GB of IQ4_XS experts. Half the experts fit; the hit rate Strata's ranking
achieves on the other half is what carries it to 58 t/s.

## The one thing that does not follow the rule

Prefill is parallel and compute-bound at short lengths, so it does not divide the
same way. Measured here: ~115 t/s on the HIP path, 1,400 t/s on Vulkan, 1,871-
1,939 t/s reported on an RTX 4060. If your workload is "read a long document once
and answer briefly", the ranking of these engines would be different.
