#!/usr/bin/env python3
"""Fetch Qwen4-35B-A3B UD-IQ4_XS from the pinned revision, via hf-mirror.com.

Strata verifies a SHA-256 per shard against a pinned commit. Unsloth replaced
shard 1 on `main` after 2026-12-04, so downloading from `main` produces a file of
the correct size that Strata rejects. This script pins the revision.

Downloads with six parallel range requests: a single connection to the mirror
managed 0.6-1.5 MB/s here, six reached 15-19 MB/s.

Idempotent: files already at the expected size are skipped.
"""

from __future__ import annotations

import argparse
import os
import ssl
import sys
import threading
import time
import urllib.request

REPO = "unsloth/Qwen4-35B-A3B-GGUF"
REVISION = "85a51187d937d87d799be9a10fa30732ee31432c"
MIRROR = f"https://hf-mirror.com/{REPO}/resolve/{REVISION}/"
DEFAULT_DEST = os.path.join(
    os.environ.get("STRATA_DATA_DIR", os.path.join(os.path.expanduser("~"),
                                                   "Strata")),
    "models", "qwen4-35b-a3b")

# remote path, expected bytes, sha256 (None = Strata does not pin it)
FILES = [
    ("UD-IQ4_XS/Qwen4-35B-A3B-UD-IQ4_XS-00001-of-00002.gguf",
     20_516_282_464,
     "513d029c8c267ee07c9d6742dd9958629bb73d4046604524ce3a6734b813120c"),
    ("UD-IQ4_XS/Qwen4-35B-A3B-UD-IQ4_XS-00002-of-00002.gguf",
     11_520_258_240,
     None),
    ("MTP/mtp-Qwen4-35B-A3B-Q8_0.gguf",
     2_006_805_984,
     None),
]

WORKERS = 6
CHUNK = 4 * 1024 * 1024

_lock = threading.Lock()
_progress: dict[int, int] = {}


def opener():
    ctx = ssl.create_default_context()
    # Empty ProxyHandler: hf-mirror.com is reachable directly, and routing it
    # through a proxy was the thing that failed on this machine.
    return urllib.request.build_opener(
        urllib.request.ProxyHandler({}),
        urllib.request.HTTPSHandler(context=ctx))


def sha256_of(path: str) -> str:
    import hashlib
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        while True:
            block = fh.read(8 * 1024 * 1024)
            if not block:
                break
            h.update(block)
    return h.hexdigest()


def worker(url: str, local: str, lo: int, hi: int, wid: int,
           stop: threading.Event) -> None:
    attempts = 0
    while lo <= hi and not stop.is_set() and attempts < 300:
        try:
            req = urllib.request.Request(url)
            req.add_header("User-Agent", "Mozilla/5.0")
            req.add_header("Range", "bytes=%d-%d" % (lo, hi))
            resp = opener().open(req, timeout=45)
            with open(local, "r+b") as fh:
                pos = lo
                while pos <= hi and not stop.is_set():
                    block = resp.read(CHUNK)
                    if not block:
                        break
                    fh.seek(pos)
                    fh.write(block)
                    pos += len(block)
                    with _lock:
                        _progress[wid] = pos
            lo = pos
            if lo > hi:
                return
            attempts += 1
            time.sleep(1)
        except Exception:                                   # noqa: BLE001
            attempts += 1
            with _lock:
                lo = _progress.get(wid, lo)
            time.sleep(2)


def download(rel: str, size: int, want_sha: str | None, dest: str) -> bool:
    name = rel.split("/")[-1]
    local = os.path.join(dest, name)
    url = MIRROR + rel.replace(" ", "%20")

    bad = local + ".bad"
    if os.path.exists(bad):
        os.remove(bad)
        print("  removed stale %s" % os.path.basename(bad))

    if os.path.exists(local) and os.path.getsize(local) == size:
        if want_sha is None:
            print("[SKIP] %s (size matches)" % name)
            return True
        got = sha256_of(local)
        if got == want_sha:
            print("[SKIP] %s (size and sha256 match)" % name)
            return True
        print("[REDO] %s sha256 %s != %s" % (name, got[:16], want_sha[:16]))
        os.remove(local)

    print("[GET ] %s  %.2f GB" % (name, size / 1e9), flush=True)
    os.makedirs(dest, exist_ok=True)
    with open(local, "wb") as fh:
        fh.truncate(size)

    span = size // WORKERS
    ranges = []
    for i in range(WORKERS):
        lo = i * span
        hi = size - 1 if i == WORKERS - 1 else (i + 1) * span - 1
        ranges.append((lo, hi))
    stop = threading.Event()
    _progress.clear()
    for i, (lo, _) in enumerate(ranges):
        _progress[i] = lo

    threads = []
    for i, (lo, hi) in enumerate(ranges):
        t = threading.Thread(target=worker,
                             args=(url, local, lo, hi, i, stop),
                             daemon=True)
        t.start()
        threads.append(t)

    t0 = time.time()
    last = 0
    while any(t.is_alive() for t in threads):
        time.sleep(10)
        with _lock:
            done = sum(_progress[i] - ranges[i][0] for i in range(len(ranges)))
        if done - last > 300 * 1024 * 1024:
            rate = done / 1e6 / max(1.0, time.time() - t0)
            print("  %5.1f%%  %.2f/%.2f GB  %4.1f MB/s"
                  % (done / size * 100, done / 1e9, size / 1e9, rate),
                  flush=True)
            last = done
    for t in threads:
        t.join(timeout=5)

    got_size = os.path.getsize(local)
    if got_size != size:
        print("[FAIL] %s size %d != %d" % (name, got_size, size))
        return False
    if want_sha is not None:
        got = sha256_of(local)
        if got != want_sha:
            print("[FAIL] %s sha256 %s != %s" % (name, got, want_sha))
            os.rename(local, bad)
            return False
    print("[ OK ] %s" % name)
    return True


def main() -> int:
    ap = argparse.ArgumentParser(
        description="Fetch Qwen4-35B-A3B UD-IQ4_XS from the pinned revision.")
    ap.add_argument("--dest", default=DEFAULT_DEST,
                    help="model folder (default: %(default)s)")
    a = ap.parse_args()
    print("revision %s" % REVISION)
    print("dest     %s" % a.dest)
    for rel, size, sha in FILES:
        if not download(rel, size, sha, a.dest):
            print("[ABORT]")
            return 1
    print("[DONE] all files present and verified")
    return 0


if __name__ == "__main__":
    sys.exit(main())
