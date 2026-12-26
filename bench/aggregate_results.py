#!/usr/bin/env python3
"""Aggregate verified summary.json artifacts into results/all_results.json and ablation_table.csv."""

from __future__ import annotations

import csv
import json
from pathlib import Path

CASES_DIR = Path("/root/.gemini/antigravity/scratch/earn-100/lingqu-ns3-ub/cases")
OUT_DIR = Path("/root/.gemini/antigravity/scratch/earn-100/lingqu-ns3-ub/deliverable/results")


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    rows = []
    full = []
    for p in sorted(CASES_DIR.glob("*/summary.json")):
        r = json.loads(p.read_text(encoding="utf-8"))
        if not r.get("completion_ok"):
            continue
        meta = r.get("meta", {})
        topo = meta.get("topo", {})
        tr = meta.get("traffic", {})
        item = {
            "case": p.parent.name,
            "family": topo.get("family", ""),
            "hosts": topo.get("num_hosts", 0),
            "oversub": topo.get("oversubscription", f"L={topo.get('links_per_edge', '')}" if topo.get("family") == "superpod_2dfm" else "2dfm"),
            "schedule": tr.get("schedule", ""),
            "peers_per_phase": tr.get("peers_per_phase", ""),
            "chunk_bytes": tr.get("chunk_bytes", 0),
            "tasks": r["expected_tasks"],
            "logical_bytes": r["logical_bytes"],
            "wire_bytes": r["delivered_wire_bytes"],
            "routing_type": meta.get("routing_type", ""),
            "selector": meta.get("multipath_selector", ""),
            "cct_us": r["cct_us"],
            "goodput_per_host_gbps": r["goodput_per_host_gbps"],
            "fct_p50_us": r["fct_p50_us"],
            "fct_p95_us": r["fct_p95_us"],
            "fct_p99_us": r["fct_p99_us"],
            "fct_max_us": r["fct_max_us"],
            "wall_seconds": r.get("wall_seconds", 0.0),
            "rng_run": r.get("rng_run", 10),
        }
        rows.append(item)
        full.append(r)

    (OUT_DIR / "all_results.json").write_text(json.dumps(full, indent=2) + "\n", encoding="utf-8")
    if rows:
        with (OUT_DIR / "ablation_table.csv").open("w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
            w.writeheader()
            w.writerows(rows)
    print(f"Aggregated {len(rows)} verified passing runs into {OUT_DIR}")


if __name__ == "__main__":
    main()
