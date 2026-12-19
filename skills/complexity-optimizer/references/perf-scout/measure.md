# Measuring a perf change

The numbers go into the PR body, so they must survive a maintainer rerunning them.

## Protocol

1. **Same command** before and after, saved verbatim in the body. Base and branch run from separate source directories with isolated installs or builds, each pinned to its recorded commit and confirmed to run its own source. Worktrees are optional; use the repo's existing layout.
2. **Interleave** the sides (A B A B, or pairs) so load and thermal drift hit both. hyperfine runs each command's batch in turn, so interleave with a small driver loop or alternate hyperfine calls.
3. **Runs**: at least 10 samples per side for every row, no exceptions, each in a fresh process. Report p50, p80 and p95 of wall time (with 10 samples p95 is the max: label it «p95 ≈ max, N=10»), of process CPU time (user+sys) **and** of peak RSS for base and branch. CPU shows what wall hides: a parallel change can lower wall while raising total CPU, and a change that only waits less lowers wall with CPU flat. Save every sample and the order. When startup or data loading dominates the process, the child also times the call itself and reports how much the call raised the peak RSS (`BENCH inner_s=… rss_delta_mib=…`, see the kit). That delta is how far the call pushed the process's all-time peak, not the call's own memory: 0 means unknown (an earlier phase such as data loading set a higher peak), and then the body reports the process peak instead. A run too slow for 10 samples → INCONCLUSIVE naming it; never report fewer. Before the 10 pairs, run a pilot of 1 pair per case, tell the user the estimated total, and order the cases so the ones the body cites finish first.
4. **Memory**: peak RSS of every sample (the kit records it; by hand, `/usr/bin/time -l` on macOS or GNU `/usr/bin/time -v` on Linux), with units, as p50 / p80 / p95. memray (Python plus native allocations) or tracemalloc (Python only) attribute allocations; label them apart from RSS. Say whether worker processes and GPU memory are included. Report memory even when unchanged.
5. **Scaling table**: 3-4 input sizes (e.g. 1k, 10k, 100k, 1M), up to the largest representative input that fits the memory budget (workflow.md step 1), stopping before swap or OOM, with time **and** peak RSS for each size. It shows the complexity change, where the gain starts, and memory regressions that only appear at size (Bend #2110: equal RSS at 10k chars, +160 MB at 20M).
6. **End-to-end**: the user-facing command, not only the function, on a median and a largest workload with the settings users run. For each resource setting the optimization affects (chunk size, batch size, thread count), compare base and branch at a supported low-resource value as well as the usual one, and report absolute timings and any regression per setting (sentence-transformers #4297: median at `query_chunk_size=100` went from 2.89 s to 7.58 s). State the share: "0.26-0.30 s of a 0.47 s query". For a path under a timeout, read that path's timeout in the code and report the cold-run margin against it; a timed-out run is an incomplete result, not a latency sample. Label estimates as estimates. An I/O change measures a regular file, a pipe and stdin, and checks identical output on each, not only speed (bend #2157).
7. **Environments**: every case of the table runs on native macOS AND in Docker Linux, base and branch, per the section below. Report time and peak RSS rows per environment per case. Compare base vs branch inside each environment, never macOS vs Docker. A missing environment → INCONCLUSIVE, naming the blocker. A stopped Docker daemon is not a blocker: start it (`open -a Docker`, wait for `docker info`) once the free RAM fits `MEMORY`, and wait for RAM rather than skip Linux. Exceptions, only for code that cannot run in one of them: GPU/MPS-only code → the accelerator it targets; macOS-only (Mole) → macOS only; Linux-only → Docker only, stating it is a VM. When the changed code is not compiled into the benchmarked build of one environment (cite the preprocessor guard by file:line, or show both sides' libraries are byte-identical), that environment runs build and tests only, no timing matrix, and the body says why (xgboost #12832: GCC keeps `__gnu_parallel`). Also bash 3.2 and 5 for shell; CPU and MPS/CUDA for torch.
8. **Same behavior**: hash or diff the full output on realistic data, where the final consumer reads it; a matching digest on real data alone does not cover every input. A numeric rewrite must keep the same verdicts (thresholds, argmax, ties), an SQL rewrite the same rows, and an ordering change an explicit order; save the comparison command and result with the samples. State the existing behavior contract and prove the patch preserves it; use numeric tolerances only when that contract already permits them.
9. **Repo benchmarks**: run the project's suite when it has one (`asv continuous -f 1.1 upstream/main HEAD` in numpy/pandas-style repos, CodSpeed, `pytest-benchmark`). Add a benchmark when the path is uncovered.
10. **Kit that survives the session**: from the first measurement, keep the script, data or its generator with seed, versions, commands and raw samples in `<repo>/.scratch/perf/<branch>/`, one folder per run so nothing is overwritten, with `.scratch/` in `.git/info/exclude`. Docker reaches it through the `/base` or `/branch` mount, so `<repo>` is one of those two source directories (e.g. `/branch/.scratch/perf/<branch>/`); `docker_bench.sh` mounts nothing else, and its `/kit` is `scripts/perf-scout/`, not this folder. The session scratchpad gets deleted, and a rebuilt kit gives base numbers that no longer match the body (xgboost #12830: 349 vs 363-384 ms). Delete it after merge or close.
11. **Benchmark script**: put standalone reproduction scripts in the PR body or a comment, inside `<details>` (numba #10616 #10618 asked for them). Add maintained benchmarks to the repo's existing suite when its conventions or maintainers require it.

## Docker Linux

Kit in [scripts/perf-scout/](../../scripts/perf-scout/), tested on macOS and in Docker arm64:

- `bench_pairs.py --pairs N --base "CMD" --branch "CMD" [--base-cwd D --branch-cwd D] [--warmup K] --out F.csv`: interleaved pairs, alternating which side goes first, after K unreported warm-ups per side (`--warmup 0` for cold-start cases). Each side gets its own full command, so each side picks its own interpreter or build. Wall time is taken around the child process only. Exits 1 if any warm-up or run fails. Same script on macOS and Linux.
- `docker_bench.sh <Dockerfile> <context_dir> <base_dir> <branch_dir> -- <bench_pairs.py args>`: builds the image (run by immutable id) and runs `bench_pairs.py` inside it with base at `/base`, branch at `/branch`. `SETUP` env var runs once in each side's directory before measuring, e.g. `SETUP='python -m venv .venv-linux && .venv-linux/bin/pip install -q -e .'`; then `--base "/base/.venv-linux/bin/python bench.py"`. `CPUS` and `MEMORY` (default 4 and 8g), swap disabled; set `MEMORY` to the step 1 budget when the machine has less free RAM.
- `Dockerfile.python`: template; pin the Python and dependency versions the repo's CI uses. Sides are mounted, not copied.
- `--metrics inner_s,rss_delta_mib`: the child prints `BENCH inner_s=<s> rss_delta_mib=<MiB>` and the CSV keeps them per sample; a run missing one fails.
- `--digest`: the child also prints `DIGEST <hash>` of the output the user reads; every measured run of both sides must match, or the script prints "outputs differ" and exits 1. The CSV keeps each sample's digest. It checks exact output equality for the measured cases; it does not replace item 8's boundary and contract checks.
- `summarize.py <csv> <case> <environment>`: body-table rows, one per metric, with p50 / p80 / p95 per side and the p50 change; refuses fewer than 10 pairs, failed runs, invalid values, incomplete pairs, and missing or differing digests.

Rules:

- Each side runs its own install or build: one shared interpreter with both installed imports the same code. A macOS venv or compiled extension does not run in Linux; build it inside the container. Before timing, print the imported module path per side and confirm it.
- `--platform linux/arm64`. An extra `linux/amd64` run is labeled emulated and never counts as x86 evidence.
- Same image, `--cpus` and `--memory` for both sides; write them in the Environment cell.
- Build time is its own row if it matters; it is never inside the run time.
- Peak RSS is the largest single process (the child or the largest descendant it waited for), measured inside the container. It is not the summed memory of parallel workers and excludes GPU memory; say so when the code spawns workers, and measure the cgroup's `memory.peak` when total worker memory is the claim.
- The body says: "Linux arm64 VM on the same Apple Silicon Mac, not bare-metal Linux".

## Noise

- Quiet machine: on AC power, no builds in the background. Note the load average when high (Mole #1893 ran at load 14-26 and said so).
- CLIs: `hyperfine -N -w 3 -r 30 --export-json out.json '<cmd>'` (`-N` skips the shell; drop it for pipes or redirections). Python microbenchmarks: pyperf; `pyperf system tune` changes the machine, so ask first.
- Separate cold start, first-call compilation (numba, JIT) and steady state; each is its own row. Warm steady-state work inside the measured process and check timings stabilize. Repeated CLI launches warm OS caches, not a fresh process's JIT.
- GPU (CUDA/MPS) work is asynchronous: synchronize before reading the clock.
- Two runs that disagree by more than the claimed gain → UNVERIFIED.

## Body table

| Case | Environment | Samples per side | Metric | Base p50 / p80 / p95 | Branch p50 / p80 / p95 | p50 change |
|---|---|---:|---|---:|---:|---:|
| … | macOS arm64, native | 20 | process wall (s) | … | … | … |
| … | macOS arm64, native | 20 | call time (ms), with `--metrics inner_s` | … | … | … |
| … | macOS arm64, native | 20 | process CPU, user+sys (s) | … | … | … |
| … | macOS arm64, native | 20 | process peak RSS (MiB) | … | … | … |
| … | Docker Linux arm64, VM (4 CPU, 8 GiB) | 20 | process wall (s) | … | … | … |
| … | Docker Linux arm64, VM (4 CPU, 8 GiB) | 20 | call time (ms), with `--metrics inner_s` | … | … | … |
| … | Docker Linux arm64, VM (4 CPU, 8 GiB) | 20 | process CPU, user+sys (s) | … | … | … |
| … | Docker Linux arm64, VM (4 CPU, 8 GiB) | 20 | process peak RSS (MiB) | … | … | … |

`summarize.py` prints these rows. Every case has a time row, a CPU row and a RAM row in both environments.

Followed by: machine and OS, commit of each side, command, and what was compared to show behavior is unchanged.
