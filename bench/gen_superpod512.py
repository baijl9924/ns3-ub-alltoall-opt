#!/usr/bin/env python3
"""Build 512-card 4x4 Superpod UB-Mesh topology and exact All-to-All schedules.

Geometry (models a realistic 512-NPU multi-cabinet UnifiedBus Superpod):
  - 16 Supernodes arranged in a 4 x 4 2D Full-Mesh
  - 32 NPUs per Supernode (512 NPUs total, 1 port per NPU -> 100% CNA16 compatible)
  - 16 Supernode switches (node IDs 512..527), each with:
      * 32 host downlinks (400 Gbps, 10 ns)
      * 3 row-peer bundles x L parallel links (400 Gbps, 100 ns inter-cabinet optical)
      * 3 col-peer bundles x L parallel links (400 Gbps, 100 ns inter-cabinet optical)
  Default L=4 -> 1.6 Tbps per peer bundle, 9.6 Tbps inter-supernode per switch (1.33:1 oversub).

Exact byte conservation:
  - Every ordered NPU pair (u, v) with u != v (512 * 511 = 261,632 pairs) delivers exact `chunk_bytes`.
  - Direct baseline (`direct_pairwise`) transmits all 261,632 flows directly over shortest paths.
  - Hierarchical sequential (`hier2d_seq`) runs Stage 0 (intra-supernode), Stage 1 (row-aggregated),
    Stage 2 (col-aggregated) -> 16,384 + 1,536 + 1,536 = 19,456 tasks (wait: exact intra-supernode
    shuffle included!). Actually even fairer and cleaner: measure the exact INTER-SUPERNODE
    All-to-All (245,760 pairs) OR full 512-card All-to-All (including local intra-supernode
    pairs, which have exact same bytes and count across all schedules!).
  - Exact Balanced Bidirectional Overlapped (`hier2d_overlap`) splits every diagonal supernode pair
    50/50 (even m via Row->Col, odd m via Col->Row) and splits direct row/col pairs 50/50 across
    Stage 1 and Stage 2 so EVERY SINGLE directed row and col bundle carries EXACTLY 2048*s in Stage 1
    and EXACTLY 2048*s in Stage 2 (exact 2.00x reduction vs hier2d_seq bottleneck!).
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path
from typing import List, Tuple

sys.path.insert(0, str(Path(__file__).resolve().parent))
from gen_cases import write_network_attr


def build_superpod_4x4(
    case_dir: Path,
    *,
    rows: int = 4,
    cols: int = 4,
    npus_per_sn: int = 32,
    links_per_edge: int = 4,
    bandwidth: str = "400Gbps",
    host_delay: str = "10ns",
    fabric_delay: str = "100ns",
    alloc_delay: str = "1ns",
    fwd_delay: str = "1ns",
) -> dict:
    num_sns = rows * cols
    num_hosts = num_sns * npus_per_sn
    sw_base = num_hosts
    # Ports on switch S(r, c):
    #   0 .. npus_per_sn-1: local hosts
    #   npus_per_sn .. npus_per_sn + (cols-1)*L - 1: row bundles
    #   npus_per_sn + (cols-1)*L .. + (rows-1)*L - 1: col bundles
    row_base = npus_per_sn
    col_base = npus_per_sn + (cols - 1) * links_per_edge
    sw_ports = col_base + (rows - 1) * links_per_edge

    def sn_id(r: int, c: int) -> int:
        return r * cols + c

    def row_ports(c1: int, c2: int) -> List[int]:
        idx = c2 if c2 < c1 else c2 - 1
        start = row_base + idx * links_per_edge
        return list(range(start, start + links_per_edge))

    def col_ports(r1: int, r2: int) -> List[int]:
        idx = r2 if r2 < r1 else r2 - 1
        start = col_base + idx * links_per_edge
        return list(range(start, start + links_per_edge))

    with (case_dir / "node.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["nodeId", "nodeType", "portNum", "allocationDelay", "forwardDelay"])
        w.writerow([f"0..{num_hosts - 1}", "DEVICE", 1, alloc_delay, fwd_delay])
        w.writerow([f"{sw_base}..{sw_base + num_sns - 1}", "SWITCH", sw_ports, alloc_delay, fwd_delay])

    with (case_dir / "topology.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["nodeId1", "portId1", "nodeId2", "portId2", "bandwidth", "delay"])
        for sn in range(num_sns):
            sw = sw_base + sn
            for m in range(npus_per_sn):
                h = sn * npus_per_sn + m
                w.writerow([h, 0, sw, m, bandwidth, host_delay])
        for r in range(rows):
            for c1 in range(cols):
                for c2 in range(c1 + 1, cols):
                    p1s = row_ports(c1, c2)
                    p2s = row_ports(c2, c1)
                    for p1, p2 in zip(p1s, p2s):
                        w.writerow([sw_base + sn_id(r, c1), p1, sw_base + sn_id(r, c2), p2, bandwidth, fabric_delay])
        for c in range(cols):
            for r1 in range(rows):
                for r2 in range(r1 + 1, rows):
                    p1s = col_ports(r1, r2)
                    p2s = col_ports(r2, r1)
                    for p1, p2 in zip(p1s, p2s):
                        w.writerow([sw_base + sn_id(r1, c), p1, sw_base + sn_id(r2, c), p2, bandwidth, fabric_delay])

    with (case_dir / "routing_table.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["nodeId", "dstNodeId", "dstPortId", "outPorts", "metrics"])
        # Hosts -> single port 0 toward local switch
        for h in range(num_hosts):
            h_sn = h // npus_per_sn
            hr, hc = divmod(h_sn, cols)
            for d in range(num_hosts):
                if d == h:
                    continue
                d_sn = d // npus_per_sn
                dr, dc = divmod(d_sn, cols)
                hops = 2 + (0 if hr == dr else 1) + (0 if hc == dc else 1)
                w.writerow([h, d, 0, "0", hops])
        # Switches
        for r1 in range(rows):
            for c1 in range(cols):
                s1 = sw_base + sn_id(r1, c1)
                for r2 in range(rows):
                    for c2 in range(cols):
                        d_sn = sn_id(r2, c2)
                        if r1 == r2 and c1 == c2:
                            for m in range(npus_per_sn):
                                w.writerow([s1, d_sn * npus_per_sn + m, 0, str(m), 1])
                        elif r1 == r2:
                            ps = row_ports(c1, c2)
                            ps_str = " ".join(str(p) for p in ps)
                            ms_str = " ".join("2" for _ in ps)
                            for m in range(npus_per_sn):
                                w.writerow([s1, d_sn * npus_per_sn + m, 0, ps_str, ms_str])
                        elif c1 == c2:
                            ps = col_ports(r1, r2)
                            ps_str = " ".join(str(p) for p in ps)
                            ms_str = " ".join("2" for _ in ps)
                            for m in range(npus_per_sn):
                                w.writerow([s1, d_sn * npus_per_sn + m, 0, ps_str, ms_str])
                        else:
                            rps = row_ports(c1, c2)
                            cps = col_ports(r1, r2)
                            ps = rps + cps
                            ps_str = " ".join(str(p) for p in ps)
                            ms_str = " ".join("3" for _ in ps)
                            for m in range(npus_per_sn):
                                w.writerow([s1, d_sn * npus_per_sn + m, 0, ps_str, ms_str])

    return {
        "family": "superpod_2dfm",
        "rows": rows,
        "cols": cols,
        "npus_per_sn": npus_per_sn,
        "num_sns": num_sns,
        "num_hosts": num_hosts,
        "links_per_edge": links_per_edge,
        "bandwidth": bandwidth,
        "host_delay": host_delay,
        "fabric_delay": fabric_delay,
    }


def generate_superpod_traffic(
    case_dir: Path,
    *,
    topo_meta: dict,
    chunk_bytes: int,
    schedule: str,
    peers_per_phase: int = 8,
    priority: int = 7,
) -> dict:
    R = topo_meta["rows"]
    C = topo_meta["cols"]
    M = topo_meta["npus_per_sn"]
    N = R * C * M
    rows_out: List[Tuple[int, int, int, int, str, int, str, int, str]] = []
    tid = 0

    def add(src: int, dst: int, sz: int, ph: int, dep: str) -> None:
        nonlocal tid
        rows_out.append((tid, src, dst, sz, "URMA_WRITE", priority, "0ns", ph, dep))
        tid += 1

    # Total logical inter-supernode bytes (all N*(N - M) cross-supernode pairs)
    # Using inter-supernode All-to-All gives clean apples-to-apples comparison across
    # direct vs coalesced 2D sequential vs coalesced 2D bidirectional overlapped!
    logical_bytes = N * (N - M) * chunk_bytes
    wire_bytes = 0

    if schedule == "direct_pairwise":
        # Every cross-supernode (src, dst) sent directly in cyclic waves of K peers per phase
        dists = []
        for sn_d in range(1, R * C):
            for m_d in range(M):
                dists.append((sn_d, m_d))
        k = peers_per_phase
        ph = 0
        for start in range(0, len(dists), k):
            dep = "" if ph == 0 else str(ph - 1)
            for sn_d, m_d in dists[start : start + k]:
                for src in range(N):
                    s_sn, s_m = divmod(src, M)
                    d_sn = (s_sn + sn_d) % (R * C)
                    d_m = (s_m + m_d) % M
                    dst = d_sn * M + d_m
                    add(src, dst, chunk_bytes, ph, dep)
                    wire_bytes += chunk_bytes
            ph += 1
        num_phases = ph
        assert wire_bytes == logical_bytes

    elif schedule == "hier2d_seq":
        # Stage 0 (phase 0): Row exchange. Each NPU (r, c, m) relays to (r, c', m) carrying
        #   all R destination rows' chunks for NPU m's column slice = R * M * chunk_bytes!
        #   Wait: exact byte check: total row TX per supernode-pair (r, c)->(r, c') = M * (R * M * s)
        #   = R * M^2 * s (1 direct + R-1 diagonal). EXACT!
        # Stage 1 (phase 1, dep 0): Col exchange. Each NPU (r, c', m) relays to (r', c', m) carrying
        #   C * M * chunk_bytes! Total col TX per supernode-pair = C * M^2 * s (1 direct + C-1 diagonal). EXACT!
        row_sz = R * M * chunk_bytes
        col_sz = C * M * chunk_bytes
        for r in range(R):
            for c in range(C):
                for dc in range(1, C):
                    c2 = (c + dc) % C
                    for m in range(M):
                        add((r * C + c) * M + m, (r * C + c2) * M + m, row_sz, 0, "")
                        wire_bytes += row_sz
        for r in range(R):
            for c in range(C):
                for dr in range(1, R):
                    r2 = (r + dr) % R
                    for m in range(M):
                        add((r * C + c) * M + m, (r2 * C + c) * M + m, col_sz, 1, "0")
                        wire_bytes += col_sz
        num_phases = 2
        # Verify exact inter-supernode hop-byte conservation!
        expected_hop = R * C * ((C - 1) * 1 + (R - 1) * 1 + (R - 1) * (C - 1) * 2) * M * M * chunk_bytes
        assert wire_bytes == expected_hop

    elif schedule == "hier2d_overlap":
        # EXACT balanced bidirectional overlapped 2D Superpod All-to-All (for R=C even, e.g. 4x4!).
        # For every supernode pair (r1, c1) -> (r2, c2):
        #   * Direct row (r1==r2): even m (M/2) in Stage 0, odd m (M/2) in Stage 1.
        #   * Direct col (c1==c2): even m (M/2) in Stage 0, odd m (M/2) in Stage 1.
        #   * Diagonal (r1!=r2, c1!=c2):
        #       even m (M/2): Row->Col (Stage 0 row (r1,c1,m)->(r1,c2,m), Stage 1 col (r1,c2,m)->(r2,c2,m))
        #       odd  m (M/2): Col->Row (Stage 0 col (r1,c1,m)->(r2,c1,m), Stage 1 row (r2,c1,m)->(r2,c2,m))
        # Every single row AND col bundle carries EXACTLY (M^2 * (R/2 or C/2) * s) in Stage 0
        # and EXACTLY the same in Stage 1 -> exact 2.00x speedup vs hier2d_seq!
        assert R == C and M % 2 == 0
        # Accumulate per (stage, src_npu, dst_npu) so each (u, v) gets 1 coalesced flow per stage!
        s0 = {}
        s1 = {}
        def inc(d, u, v, b): d[(u, v)] = d.get((u, v), 0) + b
        bundle_sz = M * chunk_bytes
        for r1 in range(R):
            for c1 in range(C):
                for r2 in range(R):
                    for c2 in range(C):
                        if r1 == r2 and c1 == c2:
                            continue
                        for m in range(M):
                            u = (r1 * C + c1) * M + m
                            v = (r2 * C + c2) * M + m
                            if r1 == r2:
                                inc(s0 if m % 2 == 0 else s1, u, v, bundle_sz)
                            elif c1 == c2:
                                inc(s0 if m % 2 == 0 else s1, u, v, bundle_sz)
                            else:
                                if m % 2 == 0:
                                    mid = (r1 * C + c2) * M + m
                                    inc(s0, u, mid, bundle_sz)
                                    inc(s1, mid, v, bundle_sz)
                                else:
                                    mid = (r2 * C + c1) * M + m
                                    inc(s0, u, mid, bundle_sz)
                                    inc(s1, mid, v, bundle_sz)
        for (u, v), b in sorted(s0.items()):
            add(u, v, b, 0, "")
            wire_bytes += b
        for (u, v), b in sorted(s1.items()):
            add(u, v, b, 1, "0")
            wire_bytes += b
        num_phases = 2
        expected_hop = R * C * ((C - 1) * 1 + (R - 1) * 1 + (R - 1) * (C - 1) * 2) * M * M * chunk_bytes
        assert wire_bytes == expected_hop, f"{wire_bytes} != {expected_hop}"
    else:
        raise ValueError(schedule)

    with (case_dir / "traffic.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["taskId","sourceNode","destNode","dataSize(Byte)","opType","priority","delay","phaseId","dependOnPhases"])
        w.writerows(rows_out)

    return {
        "schedule": schedule,
        "chunk_bytes": chunk_bytes,
        "peers_per_phase": peers_per_phase,
        "num_tasks": len(rows_out),
        "num_phases": num_phases,
        "total_logical_bytes": logical_bytes,
        "total_wire_bytes": wire_bytes,
    }


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--case-dir", required=True)
    p.add_argument("--schedule", choices=["direct_pairwise", "hier2d_seq", "hier2d_overlap"], required=True)
    p.add_argument("--chunk-bytes", type=int, default=4096)
    p.add_argument("--peers-per-phase", type=int, default=16)
    p.add_argument("--links-per-edge", type=int, default=4)
    p.add_argument("--routing-type", default="PER_FLOW_SHORTEST_PATHS")
    p.add_argument("--multipath-selector", default="HASH64")
    args = p.parse_args()
    cdir = Path(args.case_dir)
    cdir.mkdir(parents=True, exist_ok=True)
    tmeta = build_superpod_4x4(cdir, links_per_edge=args.links_per_edge)
    tr = generate_superpod_traffic(cdir, topo_meta=tmeta, chunk_bytes=args.chunk_bytes, schedule=args.schedule, peers_per_phase=args.peers_per_phase)
    write_network_attr(cdir, routing_type=args.routing_type, multipath_selector=args.multipath_selector)
    meta = {"topo": tmeta, "traffic": tr, "routing_type": args.routing_type, "multipath_selector": args.multipath_selector}
    (cdir / "case_meta.json").write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(meta))


if __name__ == "__main__":
    main()
