# 05 — Known pitfalls

Every failure met getting this to run, with the symptom it presents and the fix.

## 1. The app's engine download fails with an SSL error

**Symptom**

```
The engine for Qwen Qwen4-35B-A3B could not be installed - ...
the update feed could not be read: could not read
https://github.com/Niko1221/Strata/releases/latest/download/strata-feed.json
(URLError: [SSL: UNEXPECTED_EOF_WHILE_READING] EOF occurred in violation of protocol (_ssl.c:1010))
```

**Cause** A TLS handshake that dies mid-stream. On this machine it reproduced
with the bundled Python 3.12/OpenSSL 3.5 through and around a Clash TUN proxy,
and identically with `curl` (Schannel) and PowerShell (also Schannel). It is
intermittent, not a hard block: 20 consecutive attempts at one point all
succeeded.

**Fix** Install the engine package by hand, as in
[03-install-walkthrough.md](03-install-walkthrough.md) step 2. If you want a
workaround for Python specifically, forcing TLS 1.2 in that process succeeded
where the default (TLS 1.3 enabled) failed — evidence that the problem is in the
1.3 handshake on that path, not in Strata.

**Do not** conclude the feed is down. `strata components install-file` needs no
feed.

## 2. `.strata` builds are invisible; only the PLE table is seen

**Symptom**

```
Model files: 1, 11.5 GB
  Qwen4-35B-A3B-PLE-Q4.gguf  11.52 GB
```

…even though `Qwen4-35B-A3B-Balanced.strata` sits in the same folder.

**Cause** The installed engine is 0.1.73, whose package has `strata.exe` but no
`strata-q4-lite.exe`. The `.strata` tiers need the standalone host.

**Fix** Install the 0.1.76 `q4_lite` engine. Confirm with `strata components
engines` that a `q4_lite` row exists.

## 3. "the model's tokenizer is missing (…\vocab.json)"

**Symptom**

```
server.py: error: the model's tokenizer is missing
(<DATA>\packs\qwen4-35b-a3b-balanced\tokenizer\vocab.json); run setup again
```

**Cause** The HF repo ships `tokenizer/tokenizer.json`, but the engine wants
`vocab.json` / `merges.txt` / `token_type.json`, which are *derived*. Strata
auto-generates them only for Hy4, Inkling and Ling (`_ensure_shape_tokenizer` in
`serve/server.py`) — Qwen4 is not in that list.

**Fix** Generate them with Strata's own converter:

```python
import sys, pathlib
sys.path.insert(0, str(pathlib.Path('tools').resolve()))
import strata_tokenizer as st
st.extract_hf(<tokenizer folder containing tokenizer.json>, <pack folder>, pre='qwen35')
```

Produces `vocab_size=248077`, `n_merges=247587`. Note the pack folder differs per
build (`…-balanced`, `…-compact`), so copy or regenerate for each.

**Also note** `tokenizer-hf/` is created empty by setup; the files must go in
`tokenizer/`.

## 4. GGUF rejected for SHA-256 mismatch, with the right file size

**Symptom**

```
does not match the pinned SHA-256
(it is 9ac1d6d207656af457571f7acd06896f0af1a71c40cd14ea1c99d2c1d2bd1832,
 Strata expects 513d029c8c267ee07c9d6742dd9958629bb73d4046604524ce3a6734b813120c)
```

**Cause** Downloaded from `main` instead of the pinned commit. Unsloth re-uploaded
shard 1 after 2026-12-04; size is byte-identical, content is not.

**Fix** Download from `85a51187d937d87d799be9a10fa30732ee31432c`
(`scripts/fetch-iq4-xs.py` does this).

**Trap within the trap:** shard 2 has no independent hash in Strata's table.
A `main`-branch shard 2 passes the per-file check and only fails later, after
Strata has re-downloaded shard 1 (20 GB) to check consistency. Replace **both**
shards when you change revision.

## 5. Speed collapses to ~20 t/s, or a request takes minutes

**Symptom** Decode roughly a third of the expected value; one request took
168.9 s for 7 tokens.

**Cause** Two `strata-q4-lite.exe` processes alive at once — an orphan from a
previous start still holding the pinned expert arena. Free RAM fell to 5.1 GB
against a 10.7 GB PLE table, so the table was re-read from disk per token.

**Fix** Stop, then kill orphans, before starting:

```
strata launch --stop
taskkill /F /IM strata-q4-lite.exe
timeout /t 3 >nul
```

`scripts/start-iq4-xs.bat` does this. **`strata launch --stop` alone is not
enough** — it reported "Nothing from `strata launch` is running" while a
10.7 GB process was still resident.

Check with:
```
powershell "Get-CimInstance Win32_Process -Filter \"Name='strata-q4-lite.exe'\" |
  Select-Object ProcessId,CreationDate,WorkingSetSize"
```
More than one row, or a row with a `CreationDate` older than your last stop, is
the bug.

## 6. Models listed but every download fails

**Symptom** The model list appears, then downloads fail with SSL errors.

**Cause** `huggingface.co` unreachable directly; the proxy path is broken too.

**Fix** Use `hf-mirror.com`. It is reachable without a proxy, and its API is
compatible enough for `?blobs=true`. Prefer `…/resolve/<commit>/…` URLs so the
revision is pinned.

Single-connection throughput on the mirror was 0.6-1.5 MB/s; six parallel range
requests reached 15-19 MB/s. The script uses six.

**Do not** judge the mirror by `curl`. On this machine `curl` failed against
every host including plain domestic sites while Python succeeded — Schannel
versus OpenSSL, unrelated to the mirror.

## 7. Freeing VRAM by uninstalling an emulator is not worth much

Uninstalling MuMu removed a virtual display adapter and its processes. Measured
effect: experts resident went 5,897 → 6,142 (+245, +2.4 points of hit rate) and
decode stayed inside noise. Three-plus GB of the 16 GB is Windows desktop
composition and driver reserve and cannot be reclaimed. Do not expect an
uninstall to be the fix.

## 8. `strata launch --mtp on` silently drops the draft layer on a GGUF build

**Symptom** `--mtp on` is accepted, the start says the model is ready, and decode
stays at 58-62 t/s. Nothing in the start's output mentions the drafter.

**Cause** For a GGUF build the engine wants `--mtp <runtime directory>` — the
folder `tools/mtp_qwen4_rt.py` wrote, the one holding `dense.bin`. The launcher
instead writes the `.strata` sidecar path (`Qwen4-35B-A3B-MTP.strata`) into the
run config's `qwen4_mtp`. The start then checks that path and drops the layer
when `<dir>/dense.bin` is missing, silently.

**How to tell** Look at the engine log's command line (`strata ... engine
started:`). If there is no `--mtp <dir>` in it, there is no drafter, whatever
the flags said. With a working drafter the log also carries:

```
strata mtp: draft layer loaded (native Q8_0/Q8_0), 1955 MiB of VRAM (experts 816, dense 580)
```

and each answer ends with `drafts accepted N of M`.

**Fix** Build the runtime and point the run config at the directory, then start
with `serve\server.py --config <json>` (which obeys it) rather than
`strata launch` (which rewrites the sidecar path). `scripts\enable-mtp.py` does
both; `scripts\start-iq4-xs-mtp.bat` starts it.

**Wrong number to quote** The `--spec 2` that is already in the run config's
args is inert without `--mtp`: it only sizes the verify window. Seeing `--spec`
in the args does not mean drafting is on.
