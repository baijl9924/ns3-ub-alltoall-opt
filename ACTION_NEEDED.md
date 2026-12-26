# Action Needed: 2026 UnifiedBus Challenge Track 2 Registration and Submission

Competition: 2026 灵衢互联技术与应用挑战赛 (Track 2: 大范围互联场景典型算子的系统优化, 512-card All-to-All optimization on UBSIM / ns-3-ub).
Cash pool for Track 2: 100,000 CNY total (1st: 50,000 CNY, 2nd: 30,000 CNY, 3rd: 20,000 CNY, per competition summary; verify exact breakdown on the official GCC portal).

## Critical Deadlines

- Public registration closes: 2027-01-05
- Final submission deadline: 2027-01-14
- Team format: 1 to 3 members, one team per participant

## Human Steps Required

1. Register a team for Track 2 on the Global Computing Consortium (GCC) / UnifiedBus community competition portal before 2027-01-05 (search "2026 灵衢互联技术与应用挑战赛" on comentropy.org.cn or unifiedbus.com).
2. Download the official Track 2 task book (赛道二赛题任务书), official evaluation topology/traffic files, and exact OJ scoring rubric from the portal or competition group.
3. Re-run `bench/gen_cases.py` or drop the official evaluation case directly into the patched `open-usim/ns-3-ub` binary:
   - Apply `patches/0001-o1-tp-connection-lookup.patch` and `patches/0002-cabr-and-bytedrr-multipath-selectors.patch` onto `open-usim/ns-3-ub` commit `b8a0047`.
   - Test both `PER_PACKET_SHORTEST_PATHS + CONGESTION_AWARE` (CABR) and `orthogonal_xor` / `hier2d_overlap` against the official task book constraints (especially confirming whether the official evaluator permits schedule changes, routing/protocol changes, or both).
4. Optional upstream contribution: `patches/0001-o1-tp-connection-lookup.patch` fixes an `O(T^2)` startup bottleneck in `src/unified-bus/examples/ub-case-runner.cc` (`findDriverOwnedConnections`), reducing 512-card All-to-All CSV load time from over 300 seconds to about 17 seconds with identical semantics.
5. Prepare the required submission package before 2027-01-14:
   - Code repository link (this GPL-2.0 repo)
   - Technical report (`OPTIMIZATION_REPORT.md` exported to PDF if requested)
   - Raw simulation outputs (`results/ablation_table.csv` and `results/all_results.json`, plus logs from the official test cases)
   - Post-award obligation: winning teams must keep competition code open-source (GPL-2.0 preserved) and publish a technical summary blog post.
