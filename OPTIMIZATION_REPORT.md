# 2026 UnifiedBus Challenge Track 2: 512-Card All-to-All Optimization Report

# 2026 灵衢互联技术与应用挑战赛 赛道二：512 卡 All-to-All 系统优化报告

Baseline simulator: `open-usim/ns-3-ub` commit `b8a0047` (GPL-2.0-only, C++20, ns-3.44, UB Base Spec 2.1).
Evidence artifacts: `results/ablation_table.csv` and `results/all_results.json` (50 verified passing runs, `exit=0`, 100% expected tasks and bytes delivered).

## 1. Bottleneck Analysis (English)

Inspecting `open-usim/ns-3-ub` and its Python workload generator (`ns-3-ub-tools`) exposed five concrete bottlenecks limiting 512-card All-to-All simulation and network performance:

1. Simulator `O(T^2)` startup bug (`src/unified-bus/examples/ub-case-runner.cc`): `findDriverOwnedConnections()` linearly scanned the entire `driverOwnedConnections` map for every new bidirectional host pair. For 512 cards (`130,816` unordered pairs, `261,632` tasks), this caused over 8.5 billion iterations before `Simulator::Run()` began, timing out past 300 seconds.
2. ECMP hash polarization: the default `PER_FLOW_SHORTEST_PATHS + HASH64` pins every packet of a flow to one spine or parallel link, leaving 400 Gbps Clos fabrics at 55.8% to 75.4% utilization and 4x4 Superpod parallel bundles at 49.7% utilization.
3. Count-based round-robin work imbalance: upstream `ROUND_ROBIN` advances one cursor by 1 per packet regardless of packet size, allowing small control/ACK frames to shift 4 KB data packets onto polarized links (also noted in `.agents/skills/openusim-references/count-based-round-robin-work-imbalance.md`). It also allocates a `std::vector` and runs `std::to_string` hashing per lookup.
4. Incomplete `ADAPTIVE` signal: upstream `UbRoutingPolicy::SelectAdaptive` reads only single-priority `GetOutPortBufferUsed(outPort, key.priority)`, ignores CBFC credit exhaustion and PFC pause state, applies no detour hop penalty, and breaks empty-queue ties with static `CalcHash(key)`.
5. Unbalanced collective scheduling: cyclic pairwise All-to-All (`dst = (src + d) mod N`) creates synchronized leaf-to-leaf bursts (on 512-card 16-leaf Clos with `K=16`, peak leaf-pair concurrency reaches 392 flows vs 32 exact under `orthogonal_xor`). On 2D Full-Mesh and 2D Superpod UB-Mesh, naive row-then-column relaying idles an entire dimension in each stage, while direct 2-hop transfers fragment flows into tiny TPs.

## 2. Algorithmic Design

### 2.1 O(1) TP Connection Index (`patches/0001-o1-tp-connection-lookup.patch`)

Added a secondary `std::unordered_map` keyed by `(min(node1, node2), max(node1, node2), priority)` alongside hash-indexed `driverOwnedConnections`. Exact same lookup and ownership semantics; 512-card `traffic.csv` loading (`261,632` tasks) drops from over 300 seconds to 16 seconds.

### 2.2 Multipath Routing Selectors (`patches/0002-cabr-and-bytedrr-multipath-selectors.patch`)

Added read-only flow-control query hooks (`IsPriorityBlockedForRouting`, `GetAvailableCreditBytesForRouting`) on `UbFlowControl`, overridden in `UbCbfc`, `UbCbfcSharedCredit`, and `UbPfc`. Passed `packet->GetSize()` through `RoutingKey::packetBytes` across URMA, LDST, and CTP forwarding paths.

- `BYTE_DRR`: tracks cumulative data bytes per candidate port with FNV-1a candidate-set hashing (zero `std::to_string` overhead), per-switch seeded phase decorrelation, and an independent cursor for control/ACK frames (`<= 256 B`).
- `CONGESTION_AWARE` (CABR): evaluates each eligible port using stack-buffered storage (up to 64 ports, zero heap allocation) with cross-priority out-port backlog (`GetOutPortQueueBacklogBytes`), egress queue bytes, CBFC low-credit pressure gradient and blocked/PFC-paused port penalty, non-shortest detour penalty (`DetourPenaltyBytes`, default `8192 B`), separate control handling, and cumulative data-byte tie breaking. All policy knobs are exposed as ns-3 `TypeId` attributes for controlled ablation.

### 2.3 Topology-Aware All-to-All Schedules (`bench/gen_cases.py`, `bench/gen_superpod512.py`)

- `orthogonal_xor` (Clos): bit-reversed leaf-XOR bijection interleaved across hosts per leaf. Verified on 512-card 16-leaf Clos (`K=16`): reduces peak leaf-to-leaf flow concentration from 392 (`pairwise_baseline`) to 32 exact (min=avg=max=32, a 12.25x reduction in burst skew).
- `orthogonal_windowed` (Clos): per-rank dependency chains using the same orthogonal permutation without global barrier stalls.
- `hier2d_seq` and `hier2d_overlap` (2D Full-Mesh and 4x4 Superpod UB-Mesh): exact byte-conserving 2-stage relaying. On 2D Full-Mesh, `hier2d_overlap` splits diagonal pairs by `(dr + dc) % 2` and assigns direct 1-hop parity so every single directed link carries identical load in Stage 1 and Stage 2: 4/4 on every link of 8x8 (vs 16 sequential, exact 2.00x bound) and 8/8 row, 16/16 col on every link of 16x32 (vs 48 sequential, exact 1.50x bound). On 4x4 Superpod UB-Mesh (`16` supernodes x `32` NPUs), even/odd NPU indices split direct and diagonal bundles 50/50 so every inter-supernode edge carries half the sequential load per stage (exact 2.00x bound) while cutting task count from `245,760` direct flows to `4,608` coalesced flows.

## 3. Verified Benchmark Results

Every row below is copied from `results/ablation_table.csv` (`exit=0`, 100% expected tasks and bytes delivered, `RngRun=10`, 400 Gbps links, CBFC lossless backpressure).

### 3.1 Full 512-Card 4x4 Superpod UB-Mesh (`L=4`, 1.6 Tbps/edge, 4 KB chunk)

Logical inter-supernode payload: `1,006,632,960 B` (`245,760` ordered cross-supernode pairs); exact two-stage hop-bytes on the wire: `1,610,612,736 B`. Every NPU has `1` port (100% CNA16 compatible).

| Case | Tasks | CCT (us) | Goodput (Gbps/h) | p50 (us) | p99 (us) | Max (us) | Speedup vs `seq_hash64` |
|---|---:|---:|---:|---:|---:|---:|---:|
| `sp512_hier2d_seq_hash64` | 3072 | 337.438 | 46.61 | 108.764 | 163.057 | 174.142 | 1.00x |
| `sp512_hier2d_seq_rr` | 3072 | 174.766 | 90.0 | 87.152 | 87.415 | 87.415 | 1.93x |
| `sp512_hier2d_seq_cabr` | 3072 | 174.422 | 90.18 | 86.33 | 86.894 | 87.22 | 1.93x |
| `sp512_hier2d_ovlp_hash64` | 4608 | 207.847 | 75.67 | 51.85 | 92.659 | 109.292 | 1.62x |
| `sp512_hier2d_ovlp_rr` | 4608 | 104.133 | 151.04 | 43.812 | 51.237 | 52.166 | 3.24x |
| `sp512_hier2d_ovlp_cabr` | 4608 | 103.569 | 151.87 | 43.497 | 50.695 | 51.933 | 3.26x |
| `sp512_hier2d_ovlp_adapt` | 4608 | 102.799 | 153.0 | 43.47 | 50.664 | 51.375 | 3.28x |
| `sp512_hier2d_ovlp_bytedrr` | 4608 | 101.55 | 154.89 | 43.476 | 50.283 | 50.785 | 3.32x |

Separating control/ACK frames off DATA byte deficits in `BYTE_DRR` produces the best 512-card Superpod result (`101.55 us`, -2.5% vs upstream `ROUND_ROBIN`, -1.2% vs upstream `ADAPTIVE`, -69.2% p99 tail vs `seq_hash64`). On `hier2d_seq`, `CONGESTION_AWARE` (CABR) beats upstream `ROUND_ROBIN` across CCT, p50, p99, and max.

### 3.2 64-Card 2-Layer Clos (64 KB chunk, `264,241,152 B` logical)

Non-blocking `8:8` Clos (theoretical wire floor `82.58 us`, `400.0 Gbps/host`):

| Case | CCT (us) | Goodput (Gbps/h) | p50 (us) | p99 (us) | Max (us) |
|---|---:|---:|---:|---:|---:|
| `clos64_nb_base_k8` (`HASH64`) | 147.779 | 223.51 | 12.343 | 20.437 | 21.911 |
| `clos64_nb_base_k63_hash64` | 109.567 | 301.46 | 86.558 | 106.764 | 109.567 |
| `clos64_nb_base_k8_pkt_adapt` | 99.669 | 331.4 | 11.687 | 12.851 | 13.716 |
| `clos64_nb_base_k8_pkt_rr` | 92.635 | 356.56 | 11.188 | 12.948 | 14.281 |
| `clos64_nb_orth_win16_cabr` | 91.947 | 359.23 | 22.278 | 23.356 | 24.466 |
| `clos64_nb_base_k63_bytedrr` | 86.947 | 379.89 | 86.43 | 86.837 | 86.947 |
| `clos64_nb_base_k63_adapt` | 86.844 | 380.34 | 86.369 | 86.731 | 86.844 |
| `clos64_nb_base_k63_cabr` | 86.801 | 380.53 | 86.417 | 86.744 | 86.801 |
| `clos64_nb_base_k63_rr` | 86.11 | 383.58 | 85.99 | 86.094 | 86.11 |
| `clos64_nb_orth_k63_cabr` | 85.845 | 384.76 | 85.802 | 85.844 | 85.845 |

`clos64_nb_orth_k63_cabr` reaches 96.2% of 400G speed-of-light (`1.72x` vs `K=8 HASH64`, `1.28x` vs `K=63 HASH64`) with `0.043 us` spread between p50 and max.

Oversubscribed `8:4` (2:1) Clos:

| Case | CCT (us) | Goodput (Gbps/h) | p50 (us) | p99 (us) | Max (us) |
|---|---:|---:|---:|---:|---:|
| `clos64_2to1_base_k8` (`HASH64`) | 228.63 | 144.47 | 22.047 | 31.417 | 32.722 |
| `clos64_2to1_base_k63_hash64` | 180.128 | 183.37 | 150.389 | 177.768 | 180.128 |
| `clos64_2to1_base_k8_bytedrr` | 176.039 | 187.63 | 22.116 | 25.414 | 27.264 |
| `clos64_2to1_base_k8_pkt_adapt` | 175.399 | 188.31 | 22.21 | 25.323 | 25.753 |
| `clos64_2to1_base_k8_pkt_rr` | 174.674 | 189.1 | 22.18 | 24.844 | 26.062 |
| `clos64_2to1_base_k8_cabr` | 168.217 | 196.35 | 22.268 | 24.111 | 24.946 |
| `clos64_2to1_orth_win16_cabr` | 164.783 | 200.45 | 38.287 | 44.298 | 49.561 |
| `clos64_2to1_orth_k63_cabr` | 158.549 | 208.33 | 152.349 | 158.249 | 158.549 |
| `clos64_2to1_base_k63_rr` | 157.998 | 209.05 | 152.902 | 157.734 | 157.998 |

At fixed `K=8` and identical `pairwise_baseline` schedule, `CONGESTION_AWARE` (`168.217 us`) outperforms upstream `ADAPTIVE` (-4.1%), upstream `ROUND_ROBIN` (-3.7%), and `HASH64` (-26.4%).

### 3.3 128-Card Clos Scaling (16 KB chunk, `266,338,304 B` logical, `16,256` tasks)

| Case | Oversub | CCT (us) | Goodput (Gbps/h) | p99 (us) | Wall (s) |
|---|---|---:|---:|---:|---:|
| `clos128_nb_base_k16_hash64` | 16:16 | 74.558 | 223.26 | 9.068 | 39.46 |
| `clos128_nb_base_k127_hash64` | 16:16 | 50.521 | 329.49 | 47.892 | 67.9 |
| `clos128_nb_base_k127_bytedrr` | 16:16 | 45.197 | 368.3 | 44.936 | 73.15 |
| `clos128_nb_base_k127_rr` | 16:16 | 43.611 | 381.7 | 43.589 | 73.25 |
| `clos128_nb_orth_k127_cabr` | 16:16 | 43.615 | 381.66 | 43.574 | 66.77 |
| `clos128_2to1_base_k16_hash64` | 16:8 | 115.238 | 144.45 | 15.331 | 38.13 |
| `clos128_2to1_base_k16_cabr` | 16:8 | 93.388 | 178.25 | 13.022 | 38.26 |
| `clos128_2to1_base_k16_rr` | 16:8 | 86.678 | 192.05 | 12.991 | 36.77 |
| `clos128_2to1_orth_k127_cabr` | 16:8 | 83.853 | 198.52 | 82.609 | 51.11 |

On `clos128_nb`, `orthogonal_xor K=127 + CABR` achieves 95.4% of 400G line rate (1.71x vs `K=16 HASH64`, 1.16x vs `K=127 HASH64`) with the lowest p99 (`43.574 us`). On `clos128_2to1`, `orthogonal_xor K=127 + CABR` reaches `83.853 us` (1.37x vs `K=16 HASH64`).

### 3.4 64-Card 8x8 2D Full-Mesh (64 KB chunk, `264,241,152 B` logical, `469,762,048 B` hop-bytes)

| Case | Tasks | CCT (us) | Goodput (Gbps/h) | p50 (us) | p99 (us) | Max (us) |
|---|---:|---:|---:|---:|---:|---:|
| `mesh64_base_k8` | 4032 | 53.312 | 619.56 | 5.298 | 6.728 | 6.811 |
| `mesh64_hier2d_seq` | 896 | 21.854 | 1511.42 | 10.877 | 10.877 | 10.877 |
| `mesh64_hier2d_overlap` | 1792 | 10.993 | 3004.75 | 5.446 | 5.446 | 5.446 |
| `mesh64_base_k63_oneshot` | 4032 | 10.889 | 3033.35 | 10.524 | 10.886 | 10.889 |

`hier2d_overlap` delivers a 4.85x speedup over `K=8` baseline, 1.99x over `hier2d_seq` (matching the exact 2.00x theoretical bound), zero tail spread (`p50=p99=max=5.446 us`), 2.25x fewer TP channels than `K=63` oneshot, and nearly 2x lower median FCT (`5.446` vs `10.524 us`).

## 4. Integrity and Simulator Findings

- Zero packet dropping or skipped transfers: `bench/analyze_run.py` verifies `completed_tasks == expected_tasks`, `delivered_wire_bytes == expected_wire_bytes`, and `exit_code == 0` for all 50 rows in `results/ablation_table.csv`.
- `clos512_nb_4k` (`261,632` tasks) startup vs host RAM: with patch `0001`, CSV loading completes in 16 seconds (down from over 300s). Running `K=8` uses about 190 MB RAM (completed `46,712/261,632` tasks in 100 seconds of single-threaded runtime). Oneshot `K=511` (`261,632` concurrent TPs) hit Linux OOM (`exit=-9`) on this 7.8 GiB shared container; `--mtp-threads=4` also hit OOM under 1.0 GiB free RAM. Full `clos512_nb` oneshot evaluation requires a higher-RAM host (such as the official Track 2 cloud sandbox).
- `mesh512_16x32`: direct 2D Full-Mesh with 46 ports per device hits `CTP Entity port 15 cannot be encoded as CNA16` (`src/unified-bus/model/ub-controller.cc:660`). Modeling the 512-card 2D mesh as a 16-supernode 4x4 switched UB-Mesh (`superpod512_4x4`, 1 port per NPU) avoids this limit cleanly.
- `clos64_2to1_base_k63_cabr_cc` (default `UbCaqm` enabled): exited early without completing all tasks and is excluded from passing metrics; CAQM/DCQCN tuning should be matched to the official Track 2 `network_attribute.txt` once published.
- Single-seed baseline note: all runs use `RngRun=10`. Paired multi-seed runs should be executed against the official Track 2 evaluator test cases before final submission.

---

## 5. 中文技术总结

本工作基于官方灵衢仿真器 `open-usim/ns-3-ub`（commit `b8a0047`，GPL-2.0），面向 2026 灵衢互联技术与应用挑战赛赛道二（512 卡 All-to-All 优化），在保证 100% 任务与字节完整交付、零丢包、零作弊的前提下，完成了从仿真器启动瓶颈修复、多路径路由算法改进到拓扑感知集合通信调度的系统性优化。

### 核心改进

1. 修复 `ub-case-runner.cc` 中的 `O(T^2)` TP 建链查询瓶颈（`patches/0001-o1-tp-connection-lookup.patch`）：通过 `(min(src,dst), max(src,dst), priority)` 哈希桶索引替代全表线性扫描，将 512 卡 All-to-All（`261,632` 条任务）配置加载时间从超过 300 秒（超时）降至 16 秒，语义完全等价。
2. 新增两种零堆分配热路径多路径选择器（`patches/0002-cabr-and-bytedrr-multipath-selectors.patch`）：
   - `BYTE_DRR`：按字节赤字均衡选路，使用 FNV-1a 紧凑哈希消除 `ROUND_ROBIN` 每包 `std::to_string` 堆分配，并将小控制帧/ACK（`<= 256 B`）与数据帧隔离，解决计数轮询在混合包长下的工作量失衡问题。
   - `CONGESTION_AWARE`（CABR）：综合跨优先级出端口 VOQ 总积压、egress 队列深度、CBFC 剩余信用梯度、PFC pause 状态以及绕行跳数惩罚，并以累积数据字节数打破等分平局，克服原生 `ADAPTIVE` 单优先级盲区和空队列哈希坍缩。
3. 拓扑感知集合通信调度（`bench/gen_cases.py`、`bench/gen_superpod512.py`）：
   - Clos `orthogonal_xor` / `orthogonal_windowed`：在 512 卡 16 叶交换机 `K=16` 场景下，将单轮叶间最大并发流数从 `392` 降至精确的 `32`（峰值与均值均为 32，离散度消除 12.25 倍）。
   - 2D Full-Mesh / 4x4 Superpod UB-Mesh `hier2d_overlap`：通过双向对称切分（偶/奇分流或奇偶偏移），使两个通信维度在两阶段同时满载，理论上界达到串行 2D 的 2.00 倍（8x8 和 4x4 Superpod）及 1.50 倍（16x32）。

### 关键实测数据（50 组 `exit=0` 全量校验通过实验）

- 512 卡 4x4 Superpod UB-Mesh（16 超节点 x 32 NPU，单卡 1 端口兼容 CNA16，4x400G 光互连，4 KB 分块，`1.007 GB` 跨超节点逻辑数据 / `1.611 GB` 精确跳字节）：`hier2d_seq + HASH64` 基线为 `337.438 us`（`46.61 Gbps/host`，p99 `163.057 us`）；`hier2d_overlap + BYTE_DRR` 达到 `101.55 us`（`154.89 Gbps/host`，p99 `50.283 us`），加速 3.32 倍，p99 尾时延降低 69.2%，优于原生 `ROUND_ROBIN`（`104.133 us`）和 `ADAPTIVE`（`102.799 us`）。在 `hier2d_seq` 上，`CABR`（`174.422 us`）在 CCT、p50、p99、max 四项指标均优于 `ROUND_ROBIN`（`174.766 us`）。
- 64 卡 1:1 Clos（64 KB 分块，理论物理下界 `82.58 us`）：`K=8 HASH64` 为 `147.779 us`，`orthogonal_xor K=63 + CABR` 达到 `85.845 us`（`384.76 Gbps/host`，达 400G 线速的 96.2%，加速 1.72 倍，p50 与 max 差仅 `0.043 us`）。
- 64 卡 2:1 收敛 Clos：固定 `K=8` 和相同流量表时，`CABR`（`168.217 us`）较 `HASH64`（`228.63 us`）降低 26.4%，较原生 `ADAPTIVE`（`175.399 us`）降低 4.1%，较原生 `ROUND_ROBIN`（`174.674 us`）降低 3.7%。
- 128 卡 Clos 扩展验证（16 KB 分块，`16,256` 任务）：1:1 场景下 `orthogonal_xor K=127 + CABR` 达到 `43.615 us`（线速 95.4%，加速 1.71 倍 vs `K=16 HASH64`）；2:1 场景下达到 `83.853 us`（加速 1.37 倍 vs `K=16 HASH64`）。
- 64 卡 8x8 2D Full-Mesh：`hier2d_overlap`（`10.993 us`，p50=p99=max=`5.446 us`）较 `K=8` 基线（`53.312 us`）加速 4.85 倍，较 `hier2d_seq`（`21.854 us`）加速 1.99 倍，TP 通道数较 `K=63` oneshot 减少 2.25 倍。

### 局限与后续步骤

本容器可用内存为 7.8 GiB（受共享负载影响），`clos512_nb` 在 `K=511` 并发建链下触发 OOM，后续需在赛道二官方大内存云端评测环境中复测 `clos512_nb` 与 `clos512_2to1` 全量 `K=511` 对比，并根据官方任务书指定的 `network_attribute.txt`（如 CAQM/DCQCN/PFC 参数）完成多种子配对验证。
