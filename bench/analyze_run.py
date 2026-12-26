#!/usr/bin/env python3
"""Analyze ns-3-ub runlog CSV traces (pure Python stdlib) with integrity checks."""

from __future__ import annotations

import argparse
import csv
import gzip
import json
import math
from pathlib import Path
from typing import Dict, List, Optional, Tuple


def _open(path: Path):
    return gzip.open(path, "rt", newline="") if path.suffix == ".gz" else path.open("r", newline="")


def _ts_us(row: Dict[str, str]) -> Optional[float]:
    v = (row.get("time_ps") or "").strip()
    if v:
        return float(v) / 1_000_000.0
    v = (row.get("time_ns") or "").strip()
    if v:
        return float(v) / 1000.0
    return None


def percentile(sorted_vals: List[float], p: float) -> float:
    if not sorted_vals:
        return 0.0
    idx = (len(sorted_vals) - 1) * (p / 100.0)
    lo = math.floor(idx)
    hi = math.ceil(idx)
    if lo == hi:
        return sorted_vals[lo]
    return sorted_vals[lo] + (sorted_vals[hi] - sorted_vals[lo]) * (idx - lo)


def analyze_case(case_dir: Path) -> dict:
    meta_path = case_dir / "case_meta.json"
    meta = json.loads(meta_path.read_text(encoding="utf-8")) if meta_path.exists() else {}

    expected_tasks: Dict[int, int] = {}
    expected_wire_bytes = 0
    traffic_csv = case_dir / "traffic.csv"
    with traffic_csv.open("r", newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            tid = int(row["taskId"])
            sz = int(row["dataSize(Byte)"])
            expected_tasks[tid] = sz
            expected_wire_bytes += sz

    runlog = case_dir / "runlog"
    starts: Dict[int, float] = {}
    ends: Dict[int, float] = {}

    if runlog.is_dir():
        files = sorted(list(runlog.glob("TaskTrace*.csv")) + list(runlog.glob("TaskTrace*.csv.gz")))
        if not files:
            # Fallback to any csv containing Task events
            files = sorted(list(runlog.glob("*.csv")) + list(runlog.glob("*.csv.gz")))
        for fp in files:
            if fp.name.startswith(("PortTrace", "QueueTrace", "FlowControl", "Congestion")):
                continue
            with _open(fp) as f:
                reader = csv.DictReader(f)
                if not reader.fieldnames or "event" not in reader.fieldnames or "task_id" not in reader.fieldnames:
                    continue
                for row in reader:
                    ev = (row.get("event") or "").strip().casefold()
                    if ev in ("wqe starts", "mem task starts"):
                        tid = int(row["task_id"])
                        t = _ts_us(row)
                        if t is not None:
                            if tid not in starts or t < starts[tid]:
                                starts[tid] = t
                    elif ev in ("wqe completes", "mem task completes"):
                        tid = int(row["task_id"])
                        t = _ts_us(row)
                        if t is not None:
                            if tid not in ends or t > ends[tid]:
                                ends[tid] = t

    completed_tids = set(ends.keys()) & set(expected_tasks.keys())
    delivered_wire_bytes = sum(expected_tasks[tid] for tid in completed_tids)
    fcts = sorted(ends[tid] - starts[tid] for tid in completed_tids if tid in starts)
    min_start = min((starts[tid] for tid in completed_tids if tid in starts), default=0.0)
    max_end = max((ends[tid] for tid in completed_tids), default=0.0)
    cct_us = max_end - min_start if completed_tids else 0.0

    # Goodput: logical collective payload delivered / CCT (Gbps)
    logical_bytes = meta.get("traffic", {}).get("total_logical_bytes", expected_wire_bytes)
    n_hosts = meta.get("topo", {}).get("num_hosts", 0)
    goodput_total_gbps = (logical_bytes * 8.0 / 1e9) / (cct_us / 1e6) if cct_us > 0 else 0.0
    goodput_per_host_gbps = goodput_total_gbps / n_hosts if n_hosts > 0 else 0.0

    # Port balance (if PortTrace exists)
    port_stats = {}
    if runlog.is_dir():
        pfiles = sorted(runlog.glob("PortTrace*.csv"))
        if pfiles:
            tx_bytes = {}
            for fp in pfiles:
                b = 0
                with _open(fp) as f:
                    for row in csv.DictReader(f):
                        if (row.get("event") or "").strip() == "Port Tx":
                            try:
                                b += int(row["packet_size_bytes"])
                            except (KeyError, ValueError):
                                pass
                tx_bytes[fp.stem] = b
            vals = list(tx_bytes.values())
            if vals and sum(vals) > 0:
                s = sum(vals)
                s2 = sum(v * v for v in vals)
                jain = (s * s) / (len(vals) * s2)
                port_stats = {
                    "ports_observed": len(vals),
                    "total_port_tx_bytes": s,
                    "jain_index": round(jain, 6),
                    "max_port_tx_bytes": max(vals),
                    "min_port_tx_bytes": min(vals),
                }

    # Flow control / queue stats if present
    fc_blocks = 0
    if runlog.is_dir():
        for fp in sorted(runlog.glob("FlowControl*.csv")):
            with _open(fp) as f:
                for row in csv.DictReader(f):
                    if "BLOCK" in (row.get("event") or "") or "PAUSE" in (row.get("event") or ""):
                        fc_blocks += 1

    res = {
        "case": str(case_dir),
        "expected_tasks": len(expected_tasks),
        "completed_tasks": len(completed_tids),
        "completion_ok": len(completed_tids) == len(expected_tasks) and delivered_wire_bytes == expected_wire_bytes,
        "expected_wire_bytes": expected_wire_bytes,
        "delivered_wire_bytes": delivered_wire_bytes,
        "logical_bytes": logical_bytes,
        "min_start_us": round(min_start, 3),
        "max_end_us": round(max_end, 3),
        "cct_us": round(cct_us, 3),
        "goodput_total_gbps": round(goodput_total_gbps, 2),
        "goodput_per_host_gbps": round(goodput_per_host_gbps, 2),
        "fct_p50_us": round(percentile(fcts, 50), 3),
        "fct_p95_us": round(percentile(fcts, 95), 3),
        "fct_p99_us": round(percentile(fcts, 99), 3),
        "fct_max_us": round(max(fcts, default=0.0), 3),
        "fc_block_events": fc_blocks,
    }
    if port_stats:
        res["port_balance"] = port_stats
    if meta:
        res["meta"] = meta
    (case_dir / "summary.json").write_text(json.dumps(res, indent=2) + "\n", encoding="utf-8")
    return res


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("case_dir")
    args = p.parse_args()
    print(json.dumps(analyze_case(Path(args.case_dir)), indent=2))


if __name__ == "__main__":
    main()
