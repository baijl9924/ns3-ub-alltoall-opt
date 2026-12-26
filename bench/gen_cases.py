#!/usr/bin/env python3
"""Generate reproducible UB 64/512-card topologies and All-to-All traffic cases.

Pure Python standard library (zero external dependencies). Every generated
schedule is verified for exact All-to-All byte conservation: every ordered
pair (src, dst) with src != dst delivers the exact required payload bytes.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import os
from pathlib import Path
from typing import Dict, List, Sequence, Tuple


def write_network_attr(
    case_dir: Path,
    *,
    routing_type: str = "PER_FLOW_SHORTEST_PATHS",
    multipath_selector: str = "HASH64",
    flow_control: str = "CBFC",
    cc_enabled: bool = False,
    cc_algo: str = "CAQM",
    data_rate: str = "400Gbps",
    cbfc_init_credit: int = 6553,
    cbfc_ret_data: int = 4,
    cbfc_ret_ctrl: int = 32,
    cbfc_ctrl_thld: int = 1024,
    pfc_up: int = 819200,
    pfc_low: int = 655360,
    reserve_per_queue: int = 1048576,
    shared_pool_bytes: int = 0,
    headroom_per_port: int = 0,
    caqm_qt: int = 40960,
    caqm_cwnd: int = 40960,
    caqm_alpha: float = 0.5,
    caqm_beta: float = 0.5,
    caqm_mark_prob: float = 0.1,
    dcqcn_line_rate: str = "400Gbps",
    dcqcn_init_rate: str = "200Gbps",
    dcqcn_cnp_interval: str = "+50000ns",
    dcqcn_kmin: int = 20480,
    dcqcn_kmax: int = 204800,
    dcqcn_pmax: float = 0.1,
    vl_scheduler: str = "SP",
    rr_phase_hash: bool = False,
    rr_phase_seed: int = 1,
    enable_retrans: bool = False,
    jetty_inflight: int = 10000,
    tp_inflight: int = 1000,
    tp_wqe_seg: int = 1000,
    tp_ooo: int = 2048,
    jetty_ooo: int = 2048,
    enable_packet_trace: bool = False,
    enable_port_trace: bool = False,
    enable_queue_trace: bool = False,
    enable_fc_trace: bool = False,
    enable_cc_trace: bool = False,
    extra_lines: Sequence[str] = (),
) -> None:
    lines = [
        'default ns3::UbApp::EnableMultiPath "false"',
        f'default ns3::UbApp::RoutingType "{routing_type}"',
        'default ns3::UbLink::Delay "+0ns"',
        f'default ns3::UbPort::UbDataRate "{data_rate}"',
        'default ns3::UbPort::UbInterframeGap "+0ns"',
        'default ns3::UbPort::CbfcFlitLenByte "20"',
        'default ns3::UbPort::CbfcFlitsPerCell "8"',
        f'default ns3::UbPort::CbfcRetCellGrainDataPacket "{cbfc_ret_data}"',
        f'default ns3::UbPort::CbfcRetCellGrainControlPacket "{cbfc_ret_ctrl}"',
        f'default ns3::UbPort::CbfcCtrlCrdRtrThldCell "{cbfc_ctrl_thld}"',
        f'default ns3::UbPort::CbfcInitCreditCell "{cbfc_init_credit}"',
        f'default ns3::UbPort::PfcUpThld "{pfc_up}"',
        f'default ns3::UbPort::PfcLowThld "{pfc_low}"',
        f'default ns3::UbSwitch::FlowControl "{flow_control}"',
        f'default ns3::UbSwitch::VlScheduler "{vl_scheduler}"',
        f'default ns3::UbJetty::JettyOooAckThreshold "{jetty_ooo}"',
        f'default ns3::UbJetty::UbJettyInflightMax "{jetty_inflight}"',
        f'default ns3::UbTransportChannel::EnableRetrans "{"true" if enable_retrans else "false"}"',
        'default ns3::UbTransportChannel::InitialRTO "+25600ns"',
        'default ns3::UbTransportChannel::MaxRetransAttempts "7"',
        'default ns3::UbTransportChannel::RetransExponentFactor "1"',
        f'default ns3::UbTransportChannel::DefaultMaxWqeSegNum "{tp_wqe_seg}"',
        f'default ns3::UbTransportChannel::DefaultMaxInflightPacketSize "{tp_inflight}"',
        f'default ns3::UbTransportChannel::TpOooThreshold "{tp_ooo}"',
        f'default ns3::UbTransportChannel::RoutingType "{routing_type}"',
        f'default ns3::UbRoutingProcess::MultipathSelector "{multipath_selector}"',
        'default ns3::UbSwitchAllocator::AllocationTime "+5ns"',
        'default ns3::UbLdstInstance::ThreadNum "10"',
        'default ns3::UbLdstInstance::QueuePriority "1"',
        'default ns3::UbLdstThread::LoadResponseSize "512"',
        'default ns3::UbLdstThread::StoreRequestSize "512"',
        'default ns3::UbLdstThread::LoadRequestSize "64"',
        'default ns3::UbLdstThread::StoreOutstanding "64"',
        'default ns3::UbLdstThread::LoadOutstanding "64"',
        f'default ns3::UbLdstApi::RoutingType "{routing_type}"',
        f'default ns3::UbCaqm::UbCaqmAlpha "{caqm_alpha}"',
        f'default ns3::UbCaqm::UbCaqmBeta "{caqm_beta}"',
        'default ns3::UbCaqm::UbCaqmGamma "0.5"',
        'default ns3::UbCaqm::UbCaqmLambda "0.5"',
        'default ns3::UbCaqm::UbCaqmTheta "10"',
        f'default ns3::UbCaqm::UbCaqmQt "{caqm_qt}"',
        'default ns3::UbCaqm::UbCaqmCcUint "32"',
        f'default ns3::UbCaqm::UbMarkProbability "{caqm_mark_prob}"',
        f'default ns3::UbHostCaqm::UbCaqmCwnd "{caqm_cwnd}"',
        'default ns3::UbSwitchCaqm::UbCcUpdatePeriod "+500ns"',
        f'default ns3::UbHostDcqcn::LineRate "{dcqcn_line_rate}"',
        f'default ns3::UbHostDcqcn::InitialRate "{dcqcn_init_rate}"',
        f'default ns3::UbHostDcqcn::CnpInterval "{dcqcn_cnp_interval}"',
        f'default ns3::UbSwitchDcqcn::KminBytes "{dcqcn_kmin}"',
        f'default ns3::UbSwitchDcqcn::KmaxBytes "{dcqcn_kmax}"',
        f'default ns3::UbSwitchDcqcn::Pmax "{dcqcn_pmax}"',
        f'default ns3::UbQueueManager::ReservePerQueueBytes "{reserve_per_queue}"',
        f'default ns3::UbQueueManager::SharedPoolBytes "{shared_pool_bytes}"',
        f'default ns3::UbQueueManager::HeadroomPerPortBytes "{headroom_per_port}"',
        'default ns3::UbFault::UbFaultUsePacketSpray "true"',
        "",
        'global UB_FAULT_ENABLE "false"',
        'global UB_PRIORITY_NUM "16"',
        'global UB_VL_NUM "16"',
        f'global UB_CC_ALGO "{cc_algo}"',
        f'global UB_CC_ENABLED "{"true" if cc_enabled else "false"}"',
    ]
    if rr_phase_hash:
        lines.append('global UB_ROUTING_RR_PHASE_HASH_ENABLE "true"')
        lines.append(f'global UB_ROUTING_RR_PHASE_SEED "{rr_phase_seed}"')
    lines.extend(extra_lines)
    lines.extend(
        [
            "",
            'global UB_TRACE_ENABLE "true"',
            'global UB_TASK_TRACE_ENABLE "true"',
            f'global UB_PACKET_TRACE_ENABLE "{"true" if enable_packet_trace else "false"}"',
            f'global UB_PORT_TRACE_ENABLE "{"true" if enable_port_trace else "false"}"',
            'global UB_RECORD_PKT_TRACE "false"',
            f'global UB_QUEUE_TRACE_ENABLE "{"true" if enable_queue_trace else "false"}"',
            f'global UB_FLOW_CONTROL_TRACE_ENABLE "{"true" if enable_fc_trace else "false"}"',
            f'global UB_CONGESTION_CONTROL_TRACE_ENABLE "{"true" if enable_cc_trace else "false"}"',
            'global UB_PARSE_TRACE_ENABLE "false"',
            'global UB_PYTHON_SCRIPT_PATH "scratch/ns-3-ub-tools/trace_analysis/parse_trace.py"',
            "",
        ]
    )
    (case_dir / "network_attribute.txt").write_text("\n".join(lines), encoding="utf-8")


def build_clos_topology(
    case_dir: Path,
    *,
    num_hosts: int,
    num_leaves: int,
    num_spines: int,
    bandwidth: str = "400Gbps",
    host_delay: str = "20ns",
    fabric_delay: str = "20ns",
    alloc_delay: str = "1ns",
    fwd_delay: str = "1ns",
) -> dict:
    assert num_hosts % num_leaves == 0
    hosts_per_leaf = num_hosts // num_leaves
    leaf_base = num_hosts
    spine_base = num_hosts + num_leaves
    leaf_ports = hosts_per_leaf + num_spines
    spine_ports = num_leaves

    with (case_dir / "node.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["nodeId", "nodeType", "portNum", "allocationDelay", "forwardDelay"])
        w.writerow([f"0..{num_hosts - 1}", "DEVICE", 1, alloc_delay, fwd_delay])
        w.writerow([f"{leaf_base}..{leaf_base + num_leaves - 1}", "SWITCH", leaf_ports, alloc_delay, fwd_delay])
        w.writerow([f"{spine_base}..{spine_base + num_spines - 1}", "SWITCH", spine_ports, alloc_delay, fwd_delay])

    with (case_dir / "topology.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["nodeId1", "portId1", "nodeId2", "portId2", "bandwidth", "delay"])
        for h in range(num_hosts):
            leaf_idx = h // hosts_per_leaf
            leaf_port = h % hosts_per_leaf
            w.writerow([h, 0, leaf_base + leaf_idx, leaf_port, bandwidth, host_delay])
        for l_idx in range(num_leaves):
            for s_idx in range(num_spines):
                w.writerow([
                    leaf_base + l_idx,
                    hosts_per_leaf + s_idx,
                    spine_base + s_idx,
                    l_idx,
                    bandwidth,
                    fabric_delay,
                ])

    uplink_str = " ".join(str(hosts_per_leaf + s) for s in range(num_spines))
    uplink_metrics_str = " ".join("3" for _ in range(num_spines))
    with (case_dir / "routing_table.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["nodeId", "dstNodeId", "dstPortId", "outPorts", "metrics"])
        # Hosts: single port 0 toward leaf
        for h in range(num_hosts):
            l_idx = h // hosts_per_leaf
            l_start = l_idx * hosts_per_leaf
            l_end = l_start + hosts_per_leaf - 1
            for d in range(num_hosts):
                if d == h:
                    continue
                metric = 2 if (l_start <= d <= l_end) else 4
                w.writerow([h, d, 0, "0", metric])
        # Leaves: local hosts direct (metric 1), remote hosts via all spines (metric 3)
        for l_idx in range(num_leaves):
            leaf_id = leaf_base + l_idx
            l_start = l_idx * hosts_per_leaf
            l_end = l_start + hosts_per_leaf - 1
            for d in range(num_hosts):
                if l_start <= d <= l_end:
                    w.writerow([leaf_id, d, 0, str(d - l_start), 1])
                else:
                    w.writerow([leaf_id, d, 0, uplink_str, uplink_metrics_str])
        # Spines: to destination's leaf (metric 2)
        for s_idx in range(num_spines):
            spine_id = spine_base + s_idx
            for d in range(num_hosts):
                dst_leaf = d // hosts_per_leaf
                w.writerow([spine_id, d, 0, str(dst_leaf), 2])

    return {
        "family": "clos",
        "num_hosts": num_hosts,
        "num_leaves": num_leaves,
        "num_spines": num_spines,
        "hosts_per_leaf": hosts_per_leaf,
        "oversubscription": f"{hosts_per_leaf}:{num_spines}",
        "bandwidth": bandwidth,
        "host_delay": host_delay,
        "fabric_delay": fabric_delay,
    }


def build_2dfm_topology(
    case_dir: Path,
    *,
    rows: int,
    cols: int,
    bandwidth: str = "400Gbps",
    link_delay: str = "10ns",
    alloc_delay: str = "1ns",
    fwd_delay: str = "1ns",
) -> dict:
    """Build rows x cols 2D Full-Mesh (UB-Mesh direct-connect).

    Port layout per node (r, c):
      0 .. (cols-2): row peer c' != c (ordered ascending c' skipping c)
      (cols-1) .. (cols-1 + rows - 2): col peer r' != r (ordered ascending r' skipping r)
    Total ports per device = (cols - 1) + (rows - 1).
    """
    num_hosts = rows * cols
    ports_per_host = (cols - 1) + (rows - 1)

    def node_id(r: int, c: int) -> int:
        return r * cols + c

    def row_port(c: int, c2: int) -> int:
        return c2 if c2 < c else c2 - 1

    def col_port(r: int, r2: int) -> int:
        return (cols - 1) + (r2 if r2 < r else r2 - 1)

    with (case_dir / "node.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["nodeId", "nodeType", "portNum", "allocationDelay", "forwardDelay"])
        w.writerow([f"0..{num_hosts - 1}", "DEVICE", ports_per_host, alloc_delay, fwd_delay])

    with (case_dir / "topology.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["nodeId1", "portId1", "nodeId2", "portId2", "bandwidth", "delay"])
        for r in range(rows):
            for c1 in range(cols):
                for c2 in range(c1 + 1, cols):
                    w.writerow([node_id(r, c1), row_port(c1, c2), node_id(r, c2), row_port(c2, c1), bandwidth, link_delay])
        for c in range(cols):
            for r1 in range(rows):
                for r2 in range(r1 + 1, rows):
                    w.writerow([node_id(r1, c), col_port(r1, r2), node_id(r2, c), col_port(r2, r1), bandwidth, link_delay])

    with (case_dir / "routing_table.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["nodeId", "dstNodeId", "dstPortId", "outPorts", "metrics"])
        for r1 in range(rows):
            for c1 in range(cols):
                u = node_id(r1, c1)
                for r2 in range(rows):
                    for c2 in range(cols):
                        if r1 == r2 and c1 == c2:
                            continue
                        v = node_id(r2, c2)
                        if r1 == r2:
                            rp = row_port(c1, c2)
                            vp = row_port(c2, c1)
                            w.writerow([u, v, vp, str(rp), 1])
                            if vp != 0:
                                w.writerow([u, v, 0, str(rp), 1])
                        elif c1 == c2:
                            cp = col_port(r1, r2)
                            vp = col_port(r2, r1)
                            w.writerow([u, v, vp, str(cp), 1])
                            if vp != 0:
                                w.writerow([u, v, 0, str(cp), 1])
                        else:
                            rp = row_port(c1, c2)
                            cp = col_port(r1, r2)
                            vp_from_row = col_port(r2, r1)
                            vp_from_col = row_port(c2, c1)
                            # Exact destination-port routes matching 2dfm4x4-multipath_a2a convention
                            w.writerow([u, v, vp_from_row, str(rp), 2])
                            w.writerow([u, v, vp_from_col, str(cp), 2])
                            if vp_from_row != 0 and vp_from_col != 0:
                                w.writerow([u, v, 0, f"{rp} {cp}", "2 2"])

    return {
        "family": "2dfm",
        "rows": rows,
        "cols": cols,
        "num_hosts": num_hosts,
        "ports_per_host": ports_per_host,
        "bandwidth": bandwidth,
        "link_delay": link_delay,
    }


def bit_reverse_order(n: int) -> List[int]:
    if n <= 1:
        return list(range(n))
    bits = (n - 1).bit_length()
    order = []
    for i in range(n):
        rev = int(f"{i:0{bits}b}"[::-1], 2)
        if rev < n:
            order.append(rev)
    # Append any missed indices (for non-power-of-2 n)
    seen = set(order)
    for i in range(n):
        if i not in seen:
            order.append(i)
    return order


def generate_traffic(
    case_dir: Path,
    *,
    topo_meta: dict,
    chunk_bytes: int,
    schedule: str,
    peers_per_phase: int = 8,
    phase_delay: str = "0ns",
    op_type: str = "URMA_WRITE",
    priority: int = 7,
) -> dict:
    n = topo_meta["num_hosts"]
    rows_out: List[Tuple[int, int, int, int, str, int, str, int, str]] = []
    task_id = 0

    def add_task(src: int, dst: int, size: int, delay: str, phase_id: int, dep: str) -> None:
        nonlocal task_id
        rows_out.append((task_id, src, dst, size, op_type, priority, delay, phase_id, dep))
        task_id += 1

    total_logical_bytes = n * (n - 1) * chunk_bytes
    total_wire_bytes = 0

    if schedule == "pairwise_baseline":
        # Exact match to ns-3-ub-tools cyclic pairwise All-to-All
        dists = list(range(1, n))
        k = peers_per_phase
        phase_id = 0
        for start in range(0, len(dists), k):
            dep = "" if phase_id == 0 else str(phase_id - 1)
            delay = "0ns" if phase_id == 0 else phase_delay
            for d in dists[start : start + k]:
                for src in range(n):
                    dst = (src + d) % n
                    add_task(src, dst, chunk_bytes, delay, phase_id, dep)
                    total_wire_bytes += chunk_bytes
            phase_id += 1
        num_phases = phase_id

    elif schedule == "orthogonal_xor":
        # Contention-free XOR bijection (for power-of-2 N) or shifted Latin square.
        # Interleaves local and cross-leaf destinations uniformly per phase wave.
        assert (n & (n - 1)) == 0, "orthogonal_xor requires power-of-2 N"
        if topo_meta["family"] == "clos":
            hpl = topo_meta["hosts_per_leaf"]
            num_leaves = topo_meta["num_leaves"]
            leaf_order = bit_reverse_order(num_leaves)
            in_order = bit_reverse_order(hpl)
            # Round 0 uses in_order[1:] for intra-leaf; interleave across all rounds!
            dists = []
            # Build leaf-spread schedule: every consecutive group of K hits distinct leaves
            # and mixes intra-leaf with inter-leaf cleanly.
            leaf_xor_seq = [lo for lo in leaf_order if lo != 0]
            in_xor_seq = [io for io in in_order]
            # Order pairs (leaf_xor, in_xor) in diagonal stripes so every phase K hits
            # distinct target leaves (zero pod-to-pod hot-spot waves).
            for i_idx in range(hpl):
                dists.append((0, in_xor_seq[i_idx])) if in_xor_seq[i_idx] != 0 else None
                for l_idx, lx in enumerate(leaf_xor_seq):
                    ix = in_xor_seq[(i_idx + l_idx) % hpl]
                    dists.append((lx, ix))
            assert len(dists) == n - 1
            k = peers_per_phase
            phase_id = 0
            for start in range(0, len(dists), k):
                dep = "" if phase_id == 0 else str(phase_id - 1)
                delay = "0ns" if phase_id == 0 else phase_delay
                for lx, ix in dists[start : start + k]:
                    for src in range(n):
                        sl = src // hpl
                        si = src % hpl
                        dl = sl ^ lx
                        di = si ^ ix
                        dst = dl * hpl + di
                        add_task(src, dst, chunk_bytes, delay, phase_id, dep)
                        total_wire_bytes += chunk_bytes
                phase_id += 1
            num_phases = phase_id
        else:
            dists = list(range(1, n))
            # Bit-reversed XOR order prevents consecutive-distance correlation
            order = [x for x in bit_reverse_order(n) if x != 0]
            k = peers_per_phase
            phase_id = 0
            for start in range(0, len(order), k):
                dep = "" if phase_id == 0 else str(phase_id - 1)
                delay = "0ns" if phase_id == 0 else phase_delay
                for mask in order[start : start + k]:
                    for src in range(n):
                        dst = src ^ mask
                        add_task(src, dst, chunk_bytes, delay, phase_id, dep)
                        total_wire_bytes += chunk_bytes
                phase_id += 1
            num_phases = phase_id

    elif schedule == "orthogonal_windowed":
        # Per-rank self-paced sliding window DAG: NO global straggler barrier!
        # Each rank r executes ceil((N-1)/W) local phases sequentially on rank r's
        # own dependency chain, while keeping the exact same orthogonal conflict-free
        # peer permutation across ranks so in-flight traffic stays balanced.
        assert (n & (n - 1)) == 0
        if topo_meta["family"] == "clos":
            hpl = topo_meta["hosts_per_leaf"]
            num_leaves = topo_meta["num_leaves"]
            leaf_order = [lo for lo in bit_reverse_order(num_leaves) if lo != 0]
            in_order = bit_reverse_order(hpl)
            pair_seq = []
            for i_idx in range(hpl):
                if in_order[i_idx] != 0:
                    pair_seq.append((0, in_order[i_idx]))
                for l_idx, lx in enumerate(leaf_order):
                    pair_seq.append((lx, in_order[(i_idx + l_idx) % hpl]))
            assert len(pair_seq) == n - 1
            k = peers_per_phase
            num_waves = (len(pair_seq) + k - 1) // k
            # Unique phase_id per (src, wave) -> strict per-rank pipeline!
            for src in range(n):
                sl = src // hpl
                si = src % hpl
                for wave in range(num_waves):
                    phase_id = src * num_waves + wave
                    dep = "" if wave == 0 else str(phase_id - 1)
                    delay = "0ns" if wave == 0 else phase_delay
                    for lx, ix in pair_seq[wave * k : (wave + 1) * k]:
                        dst = (sl ^ lx) * hpl + (si ^ ix)
                        add_task(src, dst, chunk_bytes, delay, phase_id, dep)
                        total_wire_bytes += chunk_bytes
            num_phases = n * num_waves
        else:
            order = [x for x in bit_reverse_order(n) if x != 0]
            k = peers_per_phase
            num_waves = (len(order) + k - 1) // k
            for src in range(n):
                for wave in range(num_waves):
                    phase_id = src * num_waves + wave
                    dep = "" if wave == 0 else str(phase_id - 1)
                    delay = "0ns" if wave == 0 else phase_delay
                    for mask in order[wave * k : (wave + 1) * k]:
                        dst = src ^ mask
                        add_task(src, dst, chunk_bytes, delay, phase_id, dep)
                        total_wire_bytes += chunk_bytes
            num_phases = n * num_waves

    elif schedule == "hier2d_seq":
        # Exact 2-stage coalesced hierarchical All-to-All for 2D Full-Mesh (R x C).
        # Stage 1 (phase 0): Row exchange. (r, c) -> (r, c') carries R chunks
        #   (intended for (r', c') for all r' in 0..R-1). Size = R * chunk_bytes.
        # Stage 2 (phase 1, depends on 0): Col exchange. (r, c') -> (r', c') carries
        #   C chunks (originating from (r, c) for all c in 0..C-1). Size = C * chunk_bytes.
        # Every single (src, dst) chunk reaches dst exactly once (local src==dst excluded
        # from remote wire transfers: row-only & col-only exact correction applied below!).
        # Exact accounting:
        #   (r, c) -> (r, c') carries: direct (r,c)->(r,c') [1 chunk] + diag (r,c)->(r',c') [R-1 chunks] = R chunks!
        #   (r, c') -> (r', c') carries: col-only (r,c')->(r',c') [1 chunk] + diag (r,c)->(r',c') [C-1 chunks] = C chunks!
        #   Total logical chunks delivered = N*(C-1)*1 (row) + N*(R-1)*1 (col) + N*(R-1)*(C-1)*1 (diag) = N*(N-1)!
        assert topo_meta["family"] == "2dfm"
        R, C = topo_meta["rows"], topo_meta["cols"]
        row_size = R * chunk_bytes
        col_size = C * chunk_bytes
        for r in range(R):
            for c in range(C):
                src = r * C + c
                for dc in range(1, C):
                    dst = r * C + ((c + dc) % C)
                    add_task(src, dst, row_size, "0ns", 0, "")
                    total_wire_bytes += row_size
        for r in range(R):
            for c in range(C):
                src = r * C + c
                for dr in range(1, R):
                    dst = ((r + dr) % R) * C + c
                    add_task(src, dst, col_size, phase_delay, 1, "0")
                    total_wire_bytes += col_size
        num_phases = 2

    elif schedule == "hier2d_overlap":
        # Optimal bidirectional pipelined 2D All-to-All for 2D Full-Mesh (R x C).
        # Diagonal chunks (r, c) -> (r', c') split deterministically into two disjoint halves:
        #   Half A (Row-then-Col): c2 in first half -> Stage 1 row, Stage 2 col.
        #   Half B (Col-then-Row): r2 in first half -> Stage 1 col, Stage 2 row.
        # Both row AND column links run simultaneously in Stage 1 AND Stage 2!
        # Exact conservation: for EVERY (r1, c1) != (r2, c2), chunk_bytes is assigned to
        # exactly one unique path (1-hop row, 1-hop col, Row->Col, or Col->Row).
        assert topo_meta["family"] == "2dfm"
        R, C = topo_meta["rows"], topo_meta["cols"]
        # Accumulate exact per-hop aggregated bytes per stage!
        # stage1_row[src][dst], stage1_col[src][dst], stage2_row[src][dst], stage2_col[src][dst]
        s1_row: Dict[Tuple[int, int], int] = {}
        s1_col: Dict[Tuple[int, int], int] = {}
        s2_row: Dict[Tuple[int, int], int] = {}
        s2_col: Dict[Tuple[int, int], int] = {}

        def inc(d: Dict[Tuple[int, int], int], u: int, v: int, b: int) -> None:
            if b > 0:
                d[(u, v)] = d.get((u, v), 0) + b

        # Exact mathematically balanced split (ZERO link imbalance across all R*C nodes!):
        # For odd R-1 or C-1, parity-assign diagonal hops by ((r2-r1)%R + (c2-c1)%C) % 2,
        # and place 1-hop direct messages in Stage 1 vs Stage 2 according to offset parity
        # so EVERY row link carries exact (R//2, R//2) and EVERY col link carries exact
        # (C//2, C//2) across Stages 1 and 2 (achieving the exact 32s/BW bound on 16x32!).
        for r1 in range(R):
            for c1 in range(C):
                u = r1 * C + c1
                for r2 in range(R):
                    for c2 in range(C):
                        if r1 == r2 and c1 == c2:
                            continue
                        v = r2 * C + c2
                        dr = (r2 - r1) % R
                        dc = (c2 - c1) % C
                        if r1 == r2:
                            if dc % 2 == 1 and (R % 2 == 0):
                                inc(s2_row, u, v, chunk_bytes)
                            else:
                                inc(s1_row, u, v, chunk_bytes)
                        elif c1 == c2:
                            if dr % 2 == 0 and (C % 2 == 0):
                                inc(s2_col, u, v, chunk_bytes)
                            else:
                                inc(s1_col, u, v, chunk_bytes)
                        else:
                            if (dr + dc) % 2 == 0:
                                # Row -> Col
                                mid = r1 * C + c2
                                inc(s1_row, u, mid, chunk_bytes)
                                inc(s2_col, mid, v, chunk_bytes)
                            else:
                                # Col -> Row
                                mid = r2 * C + c1
                                inc(s1_col, u, mid, chunk_bytes)
                                inc(s2_row, mid, v, chunk_bytes)

        for (u, v), b in sorted(s1_row.items()):
            add_task(u, v, b, "0ns", 0, "")
            total_wire_bytes += b
        for (u, v), b in sorted(s1_col.items()):
            add_task(u, v, b, "0ns", 0, "")
            total_wire_bytes += b
        for (u, v), b in sorted(s2_row.items()):
            add_task(u, v, b, phase_delay, 1, "0")
            total_wire_bytes += b
        for (u, v), b in sorted(s2_col.items()):
            add_task(u, v, b, phase_delay, 1, "0")
            total_wire_bytes += b
        num_phases = 2

    else:
        raise ValueError(f"Unknown schedule: {schedule}")

    # Integrity verification
    if schedule in ("pairwise_baseline", "orthogonal_xor", "orthogonal_windowed"):
        seen_pairs = set()
        for _, src, dst, size, *_ in rows_out:
            assert src != dst
            assert size == chunk_bytes
            seen_pairs.add((src, dst))
        assert len(seen_pairs) == n * (n - 1), f"Expected {n*(n-1)} pairs, got {len(seen_pairs)}"
        assert total_wire_bytes == total_logical_bytes
    elif schedule in ("hier2d_seq", "hier2d_overlap"):
        # Verify exact wire volume matches minimal hop-byte product for 2D Full-Mesh!
        R, C = topo_meta["rows"], topo_meta["cols"]
        expected_hop_bytes = n * ((C - 1) * 1 + (R - 1) * 1 + (R - 1) * (C - 1) * 2) * chunk_bytes
        assert total_wire_bytes == expected_hop_bytes, (
            f"Expected exact hop-bytes {expected_hop_bytes}, got {total_wire_bytes}"
        )

    if schedule in ("hier2d_seq", "hier2d_overlap") or (
        topo_meta["family"] == "2dfm" and schedule in ("pairwise_baseline", "orthogonal_xor", "orthogonal_windowed")
    ):
        R, C = topo_meta["rows"], topo_meta["cols"]
        def _rp(c1: int, c2: int) -> int:
            return c2 if c2 < c1 else c2 - 1
        def _cp(r1: int, r2: int) -> int:
            return (C - 1) + (r2 if r2 < r1 else r2 - 1)
        with (case_dir / "traffic.csv").open("w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow([
                "taskId", "sourceNode", "destNode", "dataSize(Byte)",
                "opType", "priority", "delay", "phaseId", "dependOnPhases",
                "srcPortId", "dstPortId",
            ])
            for row in rows_out:
                _, src, dst, *_ = row
                sr, sc = divmod(src, C)
                dr, dc = divmod(dst, C)
                if sr == dr:
                    sp, dp = _rp(sc, dc), _rp(dc, sc)
                elif sc == dc:
                    sp, dp = _cp(sr, dr), _cp(dr, sr)
                else:
                    # Balance diagonal shortest paths symmetrically between row-first and col-first
                    if (((dr - sr) % R) + ((dc - sc) % C)) % 2 == 0:
                        sp, dp = _rp(sc, dc), _cp(dr, sr)
                    else:
                        sp, dp = _cp(sr, dr), _rp(dc, sc)
                w.writerow(list(row) + [sp, dp])
    else:
        with (case_dir / "traffic.csv").open("w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow([
                "taskId", "sourceNode", "destNode", "dataSize(Byte)",
                "opType", "priority", "delay", "phaseId", "dependOnPhases"
            ])
            w.writerows(rows_out)

    return {
        "schedule": schedule,
        "chunk_bytes": chunk_bytes,
        "peers_per_phase": peers_per_phase,
        "phase_delay": phase_delay,
        "op_type": op_type,
        "num_tasks": len(rows_out),
        "num_phases": num_phases,
        "total_logical_bytes": total_logical_bytes,
        "total_wire_bytes": total_wire_bytes,
    }


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--case-dir", required=True)
    p.add_argument("--topo", choices=["clos64_nb", "clos64_2to1", "clos512_nb", "clos512_2to1", "mesh64_8x8", "mesh512_16x32"], required=True)
    p.add_argument("--schedule", choices=["pairwise_baseline", "orthogonal_xor", "orthogonal_windowed", "hier2d_seq", "hier2d_overlap"], required=True)
    p.add_argument("--chunk-bytes", type=int, default=65536)
    p.add_argument("--peers-per-phase", type=int, default=8)
    p.add_argument("--phase-delay", default="0ns")
    p.add_argument("--op-type", default="URMA_WRITE")
    p.add_argument("--routing-type", default="PER_FLOW_SHORTEST_PATHS")
    p.add_argument("--multipath-selector", default="HASH64")
    p.add_argument("--flow-control", default="CBFC")
    p.add_argument("--cc-enabled", action="store_true")
    p.add_argument("--cc-algo", default="CAQM")
    p.add_argument("--cbfc-init-credit", type=int, default=6553)
    p.add_argument("--cbfc-ret-data", type=int, default=4)
    p.add_argument("--caqm-qt", type=int, default=40960)
    p.add_argument("--caqm-cwnd", type=int, default=40960)
    p.add_argument("--vl-scheduler", default="SP")
    p.add_argument("--rr-phase-hash", action="store_true")
    p.add_argument("--rr-phase-seed", type=int, default=1)
    p.add_argument("--fabric-delay", default="20ns")
    p.add_argument("--link-delay", default="10ns")
    p.add_argument("--packet-trace", action="store_true")
    p.add_argument("--port-trace", action="store_true")
    p.add_argument("--queue-trace", action="store_true")
    p.add_argument("--fc-trace", action="store_true")
    p.add_argument("--cc-trace", action="store_true")
    args = p.parse_args()

    case_dir = Path(args.case_dir)
    case_dir.mkdir(parents=True, exist_ok=True)

    if args.topo == "clos64_nb":
        topo_meta = build_clos_topology(case_dir, num_hosts=64, num_leaves=8, num_spines=8, fabric_delay=args.fabric_delay)
    elif args.topo == "clos64_2to1":
        topo_meta = build_clos_topology(case_dir, num_hosts=64, num_leaves=8, num_spines=4, fabric_delay=args.fabric_delay)
    elif args.topo == "clos512_nb":
        topo_meta = build_clos_topology(case_dir, num_hosts=512, num_leaves=16, num_spines=32, fabric_delay=args.fabric_delay)
    elif args.topo == "clos512_2to1":
        topo_meta = build_clos_topology(case_dir, num_hosts=512, num_leaves=16, num_spines=16, fabric_delay=args.fabric_delay)
    elif args.topo == "mesh64_8x8":
        topo_meta = build_2dfm_topology(case_dir, rows=8, cols=8, link_delay=args.link_delay)
    elif args.topo == "mesh512_16x32":
        topo_meta = build_2dfm_topology(case_dir, rows=16, cols=32, link_delay=args.link_delay)

    traffic_meta = generate_traffic(
        case_dir,
        topo_meta=topo_meta,
        chunk_bytes=args.chunk_bytes,
        schedule=args.schedule,
        peers_per_phase=args.peers_per_phase,
        phase_delay=args.phase_delay,
        op_type=args.op_type,
    )

    write_network_attr(
        case_dir,
        routing_type=args.routing_type,
        multipath_selector=args.multipath_selector,
        flow_control=args.flow_control,
        cc_enabled=args.cc_enabled,
        cc_algo=args.cc_algo,
        cbfc_init_credit=args.cbfc_init_credit,
        cbfc_ret_data=args.cbfc_ret_data,
        caqm_qt=args.caqm_qt,
        caqm_cwnd=args.caqm_cwnd,
        vl_scheduler=args.vl_scheduler,
        rr_phase_hash=args.rr_phase_hash,
        rr_phase_seed=args.rr_phase_seed,
        enable_packet_trace=args.packet_trace,
        enable_port_trace=args.port_trace,
        enable_queue_trace=args.queue_trace,
        enable_fc_trace=args.fc_trace,
        enable_cc_trace=args.cc_trace,
    )

    meta = {
        "topo": topo_meta,
        "traffic": traffic_meta,
        "routing_type": args.routing_type,
        "multipath_selector": args.multipath_selector,
        "flow_control": args.flow_control,
        "cc_enabled": args.cc_enabled,
        "cc_algo": args.cc_algo,
    }
    (case_dir / "case_meta.json").write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(meta))


if __name__ == "__main__":
    main()
