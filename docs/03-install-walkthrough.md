# 03 — Install walkthrough

Written for Windows 11 and an RX 9060 XT, but the ordering holds for any gfx12
card.

## 0. Decide where the models live

Strata creates a data folder next to its install directory on first run (the app
names it; `strata models list` prints the path it is using). Keep it, or move it
deliberately — the launch configuration records an absolute path, and changing it
later means re-checking 33 GB.

This build: `<DATA>\models\qwen4-35b-a3b\` — every path below is written against a
`<STRATA_DIR>` (the install directory) and `<DATA>` (the data folder) placeholder
so the commands are copy-pasteable on any machine.

## 1. Install the Strata app

Download `Strata-0.2.29-windows-x64-setup.exe` from
https://github.com/Niko1221/Strata/releases and install it.

Verify the SHA-256 against the release's `SHA256SUMS.txt` — the Windows
installer is **not code-signed** (no Authenticode signature), so the checksum is
the only integrity signal available. The engine packages *are* signed and Strata
verifies them itself.

NSIS installer, silent install works:

```
Strata-0.2.29-windows-x64-setup.exe /S /D=<STRATA_DIR>
```

## 2. Install the `q4_lite` engine by hand

The app ships no engine. On first start it tries to download one, which on this
machine failed with:

```
the update feed could not be read: could not read
https://github.com/Niko1221/Strata/releases/latest/download/strata-feed.json
(URLError: [SSL: UNEXPECTED_EOF_WHILE_READING] ...)
```

That is a TLS problem between the proxy chain and the release host, not a Strata
problem. Avoid it by installing the package directly. From `strata-feed.json`
the gfx1200 Windows engine is:

```
strata-q4-lite-0.1.76-windows-x86_64-hip-rx9070.tar.gz   (549,324,822 bytes)
sha256 5adab7e4dbaf178cff8f01e267ba5bc23df090d2719b02a80941081e711dd214
```

```
strata components install-file strata-q4-lite-0.1.76-windows-x86_64-hip-rx9070.tar.gz
```

Expected output ends with `Engine for q4_lite 0.1.76 (hip) is installed.`

**Do not stop at 0.1.73.** The 0.1.73 package contains only `strata.exe`; the
`.strata` builds need `strata-q4-lite.exe`, which first appears in 0.1.74 and is
in the feed's 0.1.76 build. With 0.1.73 installed, `strata models explain
qwen4-35b-a3b/Balanced` reports only the PLE table and silently omits the model.

Check:

```
strata components engines
```

```
Qwen and other models
  0.1.73         847 MB  hip-rx9070    in use, newest
q4_lite
  0.1.76         895 MB  hip-rx9070    in use, newest
```

You want the `q4_lite` row present.

## 3. Fetch the model from the pinned revision

**This is the step that wastes time if done naively.** Strata pins
`unsloth/Qwen4-35B-A3B-GGUF` at commit
`85a51187d937d87d799be9a10fa30732ee31432c` and checks a SHA-256 per shard. Unsloth
replaced shard 1 on `main` after 2026-12-04, so:

| Source | Size | Result |
| --- | ---: | --- |
| `main` (current) | 20,516,282,464 | same size, **rejected** |
| pinned `85a5118` | 20,516,282,464 | **accepted** (`513d029c…`) |

Same byte count, different content hash. Strata renames the file
`...gguf.bad` and tells you what it wanted:

```
does not match the pinned SHA-256 (it is 9ac1d6d2…, Strata expects 513d029c…)
```

Both shards must come from the pinned revision. Shard 2 has no independent hash
in Strata's table, so a `main`-branch shard 2 passes the first check and then
fails the model consistency check later — which is why the first attempt here
re-downloaded 20 GB before failing.

Use `scripts/fetch-iq4-xs.py`, which pins the revision and downloads both
shards plus the MTP draft layer through `hf-mirror.com` with six parallel range
requests. On this machine the mirror alone gave 0.6-1.5 MB/s; six connections
gave 15-19 MB/s.

Expected final layout in `…\models\qwen4-35b-a3b\`:

```
Qwen4-35B-A3B-UD-IQ4_XS-00001-of-00002.gguf   20.52 GB   (model)
Qwen4-35B-A3B-UD-IQ4_XS-00002-of-00002.gguf   11.52 GB   (PLE table)
mtp-Qwen4-35B-A3B-Q8_0.gguf                    2.01 GB   (draft layer)
```

## 4. Start

```
scripts\start-iq4-xs.bat
```

First start takes a few minutes: it runs a full integrity check over 33 GB and
prepares the model data for the engine (one time). Later starts load in 45-60 s
and report `The model is loaded and answering.`

## 5. Verify

```
curl http://127.0.0.1:8080/v1/chat/completions -H "Content-Type: application/json" ^
  -d "{\"model\":\"qwen4-35b-a3b-ud-iq4_xs\",\"messages\":[{\"role\":\"user\",\"content\":\"hi\"}],\"max_tokens\":32}"
```

The `model` field must match the run config's `model_name`
(`qwen4-35b-a3b-ud-iq4_xs`). A wrong name makes Strata silently drop MTP and the
picture reader, with no warning — reported in
[Strata #8107](https://github.com/Niko1221/Strata/issues/8107).

Then `python scripts\bench.py` for the four-run decode measurement used in
[01-results.md](01-results.md).
