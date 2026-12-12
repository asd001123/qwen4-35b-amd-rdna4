#!/usr/bin/env python3
"""Turn the MTP draft layer on for the UD-IQ4_XS run config.

Two steps, both idempotent:

  1. build the drafter runtime from the MTP sidecar GGUF
     (``tools/mtp_qwen4_rt.py --gguf mtp-Qwen4-35B-A3B-Q8_0.gguf --out mtp\\rt``)
  2. write a patched copy of the run config whose ``qwen4_mtp`` points at that
     DIRECTORY (the launcher writes the .strata sidecar path instead, and the
     start then silently drops the layer -- docs/05 pitfall 8)

Usage:

    python scripts\\enable-mtp.py [--strata DIR] [--dry-run]

--strata defaults to %STRATA_DIR%, then the folders this script knows about.
Nothing is overwritten except a config file this script itself writes.
"""

from __future__ import annotations

import argparse
import glob
import json
import os
import subprocess
import sys
from pathlib import Path

MTP_GGUF = "mtp-Qwen4-35B-A3B-Q8_0.gguf"
RT_FILES = {"dense.bin": 1148401664, "experts.bin": 855638016}


def say(msg: str) -> None:
    print(msg, flush=True)


def find_strata(explicit: str | None) -> Path | None:
    cands = []
    if explicit:
        cands.append(Path(explicit))
    if os.environ.get("STRATA_DIR"):
        cands.append(Path(os.environ["STRATA_DIR"]))
    here = Path(__file__).resolve().parent
    cands += [here.parent.parent,                                  # repo inside the Strata folder
              Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Strata",
              Path(r"E:\ai\Strata"), Path(r"D:\ai\Strata")]
    for c in cands:
        try:
            if c and (c / "control" / "bin" / "strata.cmd").is_file():
                return c.resolve()
        except OSError:
            continue
    return None


def install_dir() -> Path:
    base = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
    return Path(base) / "Strata" / "install"


def find_config() -> Path | None:
    best = None
    for f in glob.glob(str(install_dir() / "strata-*.json")):
        try:
            cfg = json.load(open(f, encoding="utf-8"))
        except (OSError, ValueError):
            continue
        args = cfg.get("args") or []
        joined = " ".join(args)
        if "trunk40-UD-IQ4_XS" in joined or "iq4_xs" in joined.lower():
            if "-mtp" in f:
                continue
            best = Path(f)
    return best


def model_dir_from(cfg: dict) -> Path | None:
    args = cfg.get("args") or []
    for flag in ("--native", "--native-dense-gguf", "--model"):
        if flag in args:
            i = args.index(flag)
            if i + 1 < len(args):
                p = Path(args[i + 1])
                if p.is_file():
                    return p.parent
    return None


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--strata", default=None, help="Strata install root (holds control\\bin\\strata.cmd)")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()

    root = find_strata(a.strata)
    if root is None:
        say("[FAIL] Strata not found. Pass --strata <dir> or set STRATA_DIR.")
        return 1
    say("[OK] Strata root: %s" % root)

    cfg_path = find_config()
    if cfg_path is None:
        say("[FAIL] no UD-IQ4_XS run config under %s" % install_dir())
        say("       start the model once with scripts\\start-iq4-xs.bat first.")
        return 1
    cfg = json.load(open(cfg_path, encoding="utf-8"))
    say("[OK] run config: %s" % cfg_path.name)

    mdir = model_dir_from(cfg)
    if mdir is None:
        say("[FAIL] cannot tell the model folder from the config's args")
        return 1
    say("[OK] model folder: %s" % mdir)

    sidecar = mdir / MTP_GGUF
    if not sidecar.is_file():
        say("[FAIL] MTP sidecar missing: %s" % sidecar)
        say("       fetch-iq4-xs.py downloads it (2.01 GB).")
        return 1

    rt = mdir / "mtp" / "rt"
    need = [name for name in RT_FILES if not (rt / name).is_file()]
    if need:
        py = root / "control" / "python" / "python.exe"
        tool = root / "control" / "tools" / "mtp_qwen4_rt.py"
        if not py.is_file() or not tool.is_file():
            say("[FAIL] converter not found under %s" % (root / "control"))
            return 1
        cmd = [str(py), str(tool), "--gguf", str(sidecar), "--out", str(rt)]
        say("[1/2] converting the sidecar -> %s" % rt)
        if a.dry_run:
            say("      " + " ".join(cmd))
        else:
            if subprocess.call(cmd) != 0:
                say("[FAIL] converter returned an error")
                return 1
    else:
        say("[1/2] drafter runtime already built: %s" % rt)

    if not a.dry_run:
        bad = [n for n, size in RT_FILES.items() if (rt / n).stat().st_size != size]
        if bad:
            say("[FAIL] unexpected size for %s -- the sidecar may be a different build" % ", ".join(bad))
            return 1
        say("[OK] drafter runtime sizes match the published sidecar")

    out = cfg_path.with_name(cfg_path.stem + "-mtp.json")
    patched = dict(cfg)
    patched["qwen4_mtp"] = str(rt)
    patched["qwen4_mtp_mode"] = "on"
    patched["mtp"] = True
    patched["log"] = str(install_dir() / (cfg_path.stem + "-mtp.log"))
    say("[2/2] patched run config: %s" % out.name)
    if a.dry_run:
        say("      (dry run: nothing written)")
        return 0
    json.dump(patched, open(out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)

    say("")
    say("Start it with:")
    say('  "%s" "%s" --engine strata --config "%s" --port 8080'
        % (root / "control" / "python" / "python.exe",
           root / "control" / "serve" / "server.py", out))
    say("or: scripts\\start-iq4-xs-mtp.bat")
    say("")
    say("Then check the engine log (%s) for:" % Path(patched['log']).name)
    say("  strata mtp: draft layer loaded")
    say("  strata serve: drafts accepted N of M")
    return 0


if __name__ == "__main__":
    sys.exit(main())
