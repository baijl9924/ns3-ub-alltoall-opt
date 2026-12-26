# ns3-ub-alltoall-opt

Algorithmic optimization suite for 2026 UnifiedBus Challenge Track 2 (512-card All-to-All on `open-usim/ns-3-ub`, commit `b8a0047`). Preserves GPL-2.0 licensing from upstream `ns-3-ub`.

## What Is Included

- `patches/0001-o1-tp-connection-lookup.patch`: fixes an `O(T^2)` bidirectional TP lookup scan in `src/unified-bus/examples/ub-case-runner.cc` (`findDriverOwnedConnections`), reducing 512-card All-to-All CSV load time (`261,632` tasks) from over 300 seconds to about 17 seconds with identical semantics.
- `patches/0002-cabr-and-bytedrr-multipath-selectors.patch`: adds two per-packet multipath routing selectors to `src/unified-bus/`:
  - `BYTE_DRR`: byte-deficit round-robin with FNV-1a candidate-set hashing (removing per-packet `std::to_string` heap allocation), per-switch phase decorrelation, and separate handling for control/ACK frames (`<= 256 B`).
  - `CONGESTION_AWARE` (CABR): scores candidate ports with cross-priority out-port VOQ backlog (`GetOutPortQueueBacklogBytes`), egress queue depth, read-only CBFC remaining credits and PFC pause signals, shortest-path detour cost penalty, and byte-balanced tie breaking.
- `bench/gen_cases.py`: pure-stdlib topology and schedule generator for 2-layer Clos (`clos64`, `clos128`, `clos512` non-blocking and 2:1 oversubscribed) and 2D Full-Mesh (`mesh64_8x8`), implementing `pairwise_baseline`, `orthogonal_xor`, `orthogonal_windowed`, `hier2d_seq`, and `hier2d_overlap` with byte-conservation assertions.
- `bench/gen_superpod512.py`: pure-stdlib 512-NPU 4x4 Superpod UB-Mesh generator (16 supernodes x 32 NPUs, 1 port per NPU for CNA16 compatibility, 4 parallel 400G optical links per edge) with exact balanced `hier2d_seq` and `hier2d_overlap` schedules.
- `bench/run_case.py` and `bench/analyze_run.py`: deterministic runner and trace verifier confirming 100% task and byte completion.
- `bench/reproduce_all.sh` and `bench/aggregate_results.py`: end-to-end reproduction and CSV/JSON aggregation scripts.
- `results/ablation_table.csv` and `results/all_results.json`: 50 verified passing runs (`exit=0`, 100% expected tasks and bytes delivered).
- `OPTIMIZATION_REPORT.md`: bilingual English and Chinese technical report.
- `ACTION_NEEDED.md`: Track 2 registration and submission checklist (registration deadline 2027-01-05, final submission 2027-01-14).

## Key Verified Results

All numbers come verbatim from `results/ablation_table.csv` (`exit=0`, 100% task and byte completion, `RngRun=10`, `400 Gbps` links, CBFC lossless backpressure).

- 512-card 4x4 Superpod UB-Mesh (`1,006,632,960 B` inter-supernode logical / `1,610,612,736 B` exact hop-bytes, 4 KB chunk): `hier2d_seq + HASH64` completes in `337.438 us` (`46.61 Gbps/host`, p99 `163.057 us`); `hier2d_overlap + BYTE_DRR` completes in `101.55 us` (`154.89 Gbps/host`, p99 `50.283 us`), a 3.32x speedup and 69.2% p99 tail reduction. On `hier2d_seq`, `CONGESTION_AWARE` (CABR) beats upstream `ROUND_ROBIN` across CCT (`174.422` vs `174.766 us`), p50 (`86.33` vs `87.152 us`), p99 (`86.894` vs `87.415 us`), and max (`87.22` vs `87.415 us`).
- 64-card 1:1 Clos (`264,241,152 B` logical, 64 KB chunk, theoretical wire floor `82.58 us`): `pairwise_baseline K=8 + HASH64` takes `147.779 us` (`223.51 Gbps/host`); `orthogonal_xor K=63 + CONGESTION_AWARE` takes `85.845 us` (`384.76 Gbps/host`, 96.2% of 400G line rate, p99 `85.844 us`), a 1.72x speedup over `K=8 HASH64` and 1.28x over `K=63 HASH64` (`109.567 us`).
- 64-card 2:1 oversubscribed Clos (`264,241,152 B` logical): at fixed `K=8` and identical `pairwise_baseline` schedule, `CONGESTION_AWARE` (`168.217 us`) beats upstream `ADAPTIVE` (`175.399 us`, -4.1%) and `ROUND_ROBIN` (`174.674 us`, -3.7%), and cuts CCT by 26.4% vs `HASH64` (`228.63 us`). Combining `orthogonal_xor K=63 + CONGESTION_AWARE` reaches `158.549 us` (`208.33 Gbps/host`).
- 128-card Clos scaling (`266,338,304 B` logical, 16 KB chunk): on 1:1 Clos, `orthogonal_xor K=127 + CONGESTION_AWARE` hits `43.615 us` (`381.66 Gbps/host`, 1.71x faster than `K=16 HASH64` at `74.558 us`, 1.16x faster than `K=127 HASH64` at `50.521 us`). On 2:1 Clos, `orthogonal_xor K=127 + CONGESTION_AWARE` hits `83.853 us` (`198.52 Gbps/host`, 1.37x faster than `K=16 HASH64` at `115.238 us`).
- 64-card 8x8 2D Full-Mesh (`264,241,152 B` logical, `469,762,048 B` hop-bytes): `pairwise_baseline K=8` takes `53.312 us` (`619.56 Gbps/host`), `hier2d_seq` takes `21.854 us` (`1511.42 Gbps/host`, 2.44x), and `hier2d_overlap` takes `10.993 us` (`3004.75 Gbps/host`, p50=p99=max=`5.446 us`, 4.85x vs `K=8` and 1.99x vs `hier2d_seq`).
- 512-card 2-layer Clos startup (`261,632` tasks): `patches/0001-o1-tp-connection-lookup.patch` cuts `traffic.csv` loading from over 300 seconds (timeout) to 16 seconds.

## Quick Start

```bash
git clone --depth 20 https://gitcode.com/open-usim/ns-3-ub.git
git -C ns-3-ub checkout b8a0047
git -C ns-3-ub apply /path/to/ns3-ub-alltoall-opt/patches/0001-o1-tp-connection-lookup.patch
git -C ns-3-ub apply /path/to/ns3-ub-alltoall-opt/patches/0002-cabr-and-bytedrr-multipath-selectors.patch

cmake -S ns-3-ub -B ns-3-ub/cmake-cache -G Ninja \
  -DCMAKE_BUILD_TYPE=Release \
  -DNS3_ENABLED_MODULES=unified-bus -DNS3_MTP=ON \
  -DNS3_WARNINGS_AS_ERRORS=OFF -DNS3_PRECOMPILE_HEADERS=OFF \
  -DNS3_SQLITE=OFF -DNS3_GSL=OFF -DNS3_GTK3=OFF \
  -DNS3_EIGEN=OFF -DNS3_VISUALIZER=OFF \
  -DNS3_OUTPUT_DIRECTORY="$(pwd)/ns-3-ub/build"
cmake --build ns-3-ub/cmake-cache --target scratch_ub-quick-example -j 3

bash bench/reproduce_all.sh "$(pwd)/ns-3-ub" ./cases_repro
```

## License

GPL-2.0-only, matching upstream `open-usim/ns-3-ub` (see [LICENSE](LICENSE)).
