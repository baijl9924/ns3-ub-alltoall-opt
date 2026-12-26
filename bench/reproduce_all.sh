#!/usr/bin/env bash
set -euo pipefail

# Reproduce the 2026 UnifiedBus Track 2 All-to-All benchmarks on open-usim/ns-3-ub (commit b8a0047).
# Usage: bash bench/reproduce_all.sh /path/to/ns-3-ub [output_cases_dir]

REPO_ROOT="${1:?Pass path to cloned open-usim/ns-3-ub}"
CASES_DIR="${2:-$(pwd)/cases_repro}"
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"

mkdir -p "$CASES_DIR"

echo "1. Apply patches (skip if already applied):"
echo "   git -C $REPO_ROOT apply $(cd "$SCRIPT_DIR/.." && pwd)/patches/0001-o1-tp-connection-lookup.patch"
echo "   git -C $REPO_ROOT apply $(cd "$SCRIPT_DIR/.." && pwd)/patches/0002-cabr-and-bytedrr-multipath-selectors.patch"
echo "2. Build Release binary:"
echo "   cmake -S $REPO_ROOT -B $REPO_ROOT/cmake-cache -G Ninja -DCMAKE_BUILD_TYPE=Release -DNS3_ENABLED_MODULES=unified-bus -DNS3_MTP=ON -DNS3_WARNINGS_AS_ERRORS=OFF -DNS3_PRECOMPILE_HEADERS=OFF -DNS3_SQLITE=OFF -DNS3_GSL=OFF -DNS3_GTK3=OFF -DNS3_EIGEN=OFF -DNS3_VISUALIZER=OFF -DNS3_OUTPUT_DIRECTORY=$REPO_ROOT/build"
echo "   cmake --build $REPO_ROOT/cmake-cache --target scratch_ub-quick-example -j 3"

run_spec() {
  local name="$1"; shift
  python3 "$SCRIPT_DIR/gen_cases.py" --case-dir "$CASES_DIR/$name" "$@" > /dev/null
  python3 "$SCRIPT_DIR/run_case.py" --repo-root "$REPO_ROOT" --case-dir "$CASES_DIR/$name" --rng-run 10 | grep -E '"case"|"completion_ok"|"cct_us"|"goodput_per_host_gbps"|"fct_p50_us"|"fct_p99_us"|"fct_max_us"'
}

# 64-card 1:1 Clos
run_spec clos64_nb_base_k8_hash64     --topo clos64_nb   --schedule pairwise_baseline --chunk-bytes 65536 --peers-per-phase 8  --routing-type PER_FLOW_SHORTEST_PATHS   --multipath-selector HASH64
run_spec clos64_nb_base_k63_hash64    --topo clos64_nb   --schedule pairwise_baseline --chunk-bytes 65536 --peers-per-phase 63 --routing-type PER_FLOW_SHORTEST_PATHS   --multipath-selector HASH64
run_spec clos64_nb_base_k63_rr        --topo clos64_nb   --schedule pairwise_baseline --chunk-bytes 65536 --peers-per-phase 63 --routing-type PER_PACKET_SHORTEST_PATHS --multipath-selector ROUND_ROBIN
run_spec clos64_nb_base_k63_adapt     --topo clos64_nb   --schedule pairwise_baseline --chunk-bytes 65536 --peers-per-phase 63 --routing-type PER_PACKET_SHORTEST_PATHS --multipath-selector ADAPTIVE
run_spec clos64_nb_base_k63_bytedrr   --topo clos64_nb   --schedule pairwise_baseline --chunk-bytes 65536 --peers-per-phase 63 --routing-type PER_PACKET_SHORTEST_PATHS --multipath-selector BYTE_DRR
run_spec clos64_nb_orth_k63_cabr      --topo clos64_nb   --schedule orthogonal_xor    --chunk-bytes 65536 --peers-per-phase 63 --routing-type PER_PACKET_SHORTEST_PATHS --multipath-selector CONGESTION_AWARE

# 64-card 2:1 Oversubscribed Clos
run_spec clos64_2to1_base_k8_hash64   --topo clos64_2to1 --schedule pairwise_baseline --chunk-bytes 65536 --peers-per-phase 8  --routing-type PER_FLOW_SHORTEST_PATHS   --multipath-selector HASH64
run_spec clos64_2to1_base_k8_adapt    --topo clos64_2to1 --schedule pairwise_baseline --chunk-bytes 65536 --peers-per-phase 8  --routing-type PER_PACKET_SHORTEST_PATHS --multipath-selector ADAPTIVE
run_spec clos64_2to1_base_k8_rr       --topo clos64_2to1 --schedule pairwise_baseline --chunk-bytes 65536 --peers-per-phase 8  --routing-type PER_PACKET_SHORTEST_PATHS --multipath-selector ROUND_ROBIN
run_spec clos64_2to1_base_k8_cabr     --topo clos64_2to1 --schedule pairwise_baseline --chunk-bytes 65536 --peers-per-phase 8  --routing-type PER_PACKET_SHORTEST_PATHS --multipath-selector CONGESTION_AWARE
run_spec clos64_2to1_orth_k63_cabr    --topo clos64_2to1 --schedule orthogonal_xor    --chunk-bytes 65536 --peers-per-phase 63 --routing-type PER_PACKET_SHORTEST_PATHS --multipath-selector CONGESTION_AWARE

# 64-card 8x8 2D Full-Mesh (UB-Mesh)
run_spec mesh64_base_k8               --topo mesh64_8x8  --schedule pairwise_baseline --chunk-bytes 65536 --peers-per-phase 8  --routing-type PER_FLOW_SHORTEST_PATHS   --multipath-selector HASH64
run_spec mesh64_base_k63_oneshot      --topo mesh64_8x8  --schedule pairwise_baseline --chunk-bytes 65536 --peers-per-phase 63 --routing-type PER_FLOW_SHORTEST_PATHS   --multipath-selector HASH64
run_spec mesh64_hier2d_seq            --topo mesh64_8x8  --schedule hier2d_seq        --chunk-bytes 65536                      --routing-type PER_FLOW_SHORTEST_PATHS   --multipath-selector HASH64
run_spec mesh64_hier2d_overlap        --topo mesh64_8x8  --schedule hier2d_overlap    --chunk-bytes 65536                      --routing-type PER_FLOW_SHORTEST_PATHS   --multipath-selector HASH64

# 512-card 1:1 Clos (exact user_topo_2layer_clos.py geometry, 261,632 tasks)
run_spec clos512_nb_4k_base_k511_hash64 --topo clos512_nb --schedule pairwise_baseline --chunk-bytes 4096 --peers-per-phase 511 --routing-type PER_FLOW_SHORTEST_PATHS   --multipath-selector HASH64
run_spec clos512_nb_4k_base_k511_rr     --topo clos512_nb --schedule pairwise_baseline --chunk-bytes 4096 --peers-per-phase 511 --routing-type PER_PACKET_SHORTEST_PATHS --multipath-selector ROUND_ROBIN
run_spec clos512_nb_4k_orth_k511_cabr   --topo clos512_nb --schedule orthogonal_xor    --chunk-bytes 4096 --peers-per-phase 511 --routing-type PER_PACKET_SHORTEST_PATHS --multipath-selector CONGESTION_AWARE
