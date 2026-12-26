#!/usr/bin/env python3
"""Run a reproducible benchmark case via built scratch_ub-quick-example binary."""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

from analyze_run import analyze_case


def find_binary(repo_root: Path) -> Path:
    candidates = [
        repo_root / "build/scratch/ns3.44-ub-quick-example-default",
        repo_root / "build/scratch/ns3.44-ub-quick-example-optimized",
    ]
    for c in candidates:
        if c.is_file():
            return c
    matches = sorted((repo_root / "build/scratch").glob("*ub-quick-example*"))
    if matches:
        return matches[0]
    raise FileNotFoundError(f"Could not find ub-quick-example binary under {repo_root / 'build/scratch'}")


def run_case(
    repo_root: Path,
    case_dir: Path,
    *,
    mtp_threads: int = 0,
    rng_run: int = 10,
    keep_runlog: bool = False,
) -> dict:
    binary = find_binary(repo_root)
    runlog = case_dir / "runlog"
    if runlog.exists():
        shutil.rmtree(runlog)
    cmd = [
        str(binary),
        f"--case-path={case_dir.resolve()}",
        f"--RngRun={rng_run}",
    ]
    if mtp_threads >= 2:
        cmd.append(f"--mtp-threads={mtp_threads}")

    env = os.environ.copy()
    lib_dir = str((repo_root / "build/lib").resolve())
    env["LD_LIBRARY_PATH"] = lib_dir + (":" + env["LD_LIBRARY_PATH"] if env.get("LD_LIBRARY_PATH") else "")

    t0 = time.monotonic()
    proc = subprocess.run(cmd, cwd=repo_root, env=env, capture_output=True, text=True)
    wall_s = round(time.monotonic() - t0, 2)
    (case_dir / "stdout.log").write_text(proc.stdout[-20000:], encoding="utf-8")
    (case_dir / "stderr.log").write_text(proc.stderr[-20000:], encoding="utf-8")

    summary = analyze_case(case_dir)
    summary["wall_seconds"] = wall_s
    summary["exit_code"] = proc.returncode
    summary["rng_run"] = rng_run
    summary["mtp_threads"] = mtp_threads
    (case_dir / "summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")

    if not keep_runlog and runlog.exists() and summary.get("completion_ok"):
        shutil.rmtree(runlog)

    return summary


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--repo-root", default="/root/.gemini/antigravity/scratch/earn-100/lingqu-ns3-ub/ns-3-ub")
    p.add_argument("--case-dir", required=True)
    p.add_argument("--mtp-threads", type=int, default=0)
    p.add_argument("--rng-run", type=int, default=10)
    p.add_argument("--keep-runlog", action="store_true")
    args = p.parse_args()
    res = run_case(
        Path(args.repo_root),
        Path(args.case_dir),
        mtp_threads=args.mtp_threads,
        rng_run=args.rng_run,
        keep_runlog=args.keep_runlog,
    )
    print(json.dumps(res, indent=2))
    sys.exit(0 if res["exit_code"] == 0 and res["completion_ok"] else 1)


if __name__ == "__main__":
    main()
