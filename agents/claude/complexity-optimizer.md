---
name: complexity-optimizer
description: Find and fix performance bottlenecks in any codebase, with a linter plus a measured workflow. Lints Python, Cython, JS/TS, React, Go, Java, Kotlin, C#, Ruby, Rust and shell for slow patterns (O(n^2) loops, N+1 queries, whole-array masks per key, sequential awaits, collections copied per iteration, kernels compiled per call), then profiles, fixes and proves the gain. Use when asked to scan or audit performance, find out why an endpoint, job, pipeline, CI run or command is slow, benchmark or profile code, review a diff for performance, reduce complexity, or find a performance PR to send to an open-source repo.
---

# Complexity Optimizer

One path for every request: **lint → profile → match → fix → prove**. The linter reads the code in seconds and says where to look. Only a measurement says what is slow, so a finding is a *lead* until step 2 confirms it.

Edit files only when the user asks to fix, optimize, implement or refactor. Otherwise stop after step 3 with a report that says no files were modified.

## Where to start

| Request | Path |
|---------|------|
| "scan / audit / find bottlenecks" | Steps 1-3, then report |
| "X is slow" | Step 2 on X first, then lint the files on its path |
| "review this diff for performance" | Step 1 with a baseline from the merge-base; triage only the findings with `status: new`, not `hotspots` (`~/.claude/complexity-optimizer/references/linter.md`) |
| "CI / build / tests are slow" | `~/.claude/complexity-optimizer/references/domains/ci-pipelines.md`, then step 2 |
| "ETL / notebook / data job is slow" | `~/.claude/complexity-optimizer/references/domains/data-pipelines.md`, then step 1 |
| "optimize / fix / implement" | All five steps |
| "find a perf PR for this open-source repo" | `~/.claude/complexity-optimizer/references/perf-scout/workflow.md`: its own steps 0-4 and measuring protocol, which replace the ones below |

## 1. Lint

```bash
python3 ~/.claude/complexity-optimizer/analyze_complexity.py <repo> --format json   # `hotspots`: functions ranked by strongest finding
python3 ~/.claude/complexity-optimizer/analyze_complexity.py --explain RULE         # before/after example, fix, and what to check first
```

Triage each top hotspot by reading the code around it:

- **How big does n get?** Trace the collection to its source: request payload, table, file, or a fixed constant.
- **How often does it run?** Per request, per render, per row, nightly, or once.
- **Is the fix cheap and safe?** Look for an index, cache or bulk helper the repo already has.

Drop a lead whose n is small and bounded, or whose path runs once. Flags, baselines, CI and blind spots: `~/.claude/complexity-optimizer/references/linter.md`.

Done when: every top hotspot is kept or dropped with a one-line reason. No findings is not a clean bill: most real slowdowns match no pattern, so go to step 2 anyway.

## 2. Profile

Run a realistic workload through the suspect code with a sampling profiler that sees native frames, or time growing sizes with `~/.claude/complexity-optimizer/measure_growth.py` (`~/.claude/complexity-optimizer/references/measuring.md`). Cross the profile with the leads:

- Lead at 5% of the total time or more → confirmed.
- Lead under 5% → drop it, however bad it looks.
- Hot function with no lead → the linter's blind spot, and often the real bottleneck.

Done when: each hot site has its share of time, waits or memory, and the command that measured it, and each finding you examined has a verdict (`~/.claude/complexity-optimizer/verdicts.py`, `~/.claude/complexity-optimizer/references/linter.md`). If the code can't run here, say so and mark every later number as an estimate.

## 3. Match

Name the pattern behind each hot site: the rule's `--explain`, then `~/.claude/complexity-optimizer/references/optimization-playbook.md`. For what no linter sees (ORM lazy loading, missing indexes, dtype copies, re-render churn), open the matching `~/.claude/complexity-optimizer/references/languages/<language>.md` and `~/.claude/complexity-optimizer/references/domains/<domain>.md`. For patterns proven in merged open-source PRs, `~/.claude/complexity-optimizer/references/perf-scout/patterns.md`.

Write one *fix card* per site: "line L of `f()` does X for each element of Y; do Z". Then grep for siblings with the same shape, and for a fast version the repo already has.

Done when: each hot site has a fix card or is marked "no known pattern". For a report, stop here and use `~/.claude/complexity-optimizer/references/report-template.md`.

## 4. Fix

1. **Pin the behavior first.** Find or add tests for the function: empty input, duplicates, order, ties, nulls, errors, permissions, pagination. If the behavior is ambiguous and untested, ask.
2. **Snapshot the original** for step 5.
3. **Change the shape of the work**, locally: an index instead of a scan, one bulk query, one pass, bounded concurrency, one accumulator, vectorized columns. Name the new step for what it is (`orders_by_customer`).

The result reads at least as clearly as the original. If the only faster version is much harder to read, report the trade-off with numbers and let the user decide. Global caches, monkey-patches and fast paths shaped like the benchmark don't count as fixes. Report a design-level change (schema, service) instead of applying it.

Check what the change could break: output order, shared references, tenant and permission filters in batched queries, cache invalidation, rate limits under concurrency.

Done when: the tests covering the edit pass, then the repo's wider checks. A failing test voids the speedup.

## 5. Prove

Alternate old and new runs on the same machine and data: at least 5 of each, in fresh processes, on 2 sizes, one of them not used while developing. Claim a win at 1.2x or more with non-overlapping ranges; below that it is noise unless a randomized A/B shows otherwise. Compare growth exponents with `measure_growth.py`, and peak memory when the fix trades memory for time.

Profile again, and repeat from step 3 while the same function dominates, up to 5 rounds. Keep the best measured version, not the last one.

Done when: the report has the exact command, sizes, ranges before and after, and tests run, and the verdict of each fixed finding is updated. "No change" is a valid result when the gain is within noise.
