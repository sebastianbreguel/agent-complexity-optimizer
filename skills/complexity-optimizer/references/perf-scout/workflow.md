
# Perf scout: find an upstream performance contribution

Use this mode to find a measurable time or memory win in an open-source repository and send it upstream. Every result in [docs/real-world-optimizations.md](https://github.com/sebastianbreguel/agent-complexity-optimizer/blob/main/docs/real-world-optimizations.md) was found and measured with this workflow.

Find a **hot path** in a realistic workload, match it against the playbook, measure the fix, and filter out wins a maintainer would not take. A finding is worth sending when it is measured on realistic use, matters to users of that repo, keeps behavior identical, and fits the repo's complexity budget. Zero surviving findings is a valid result.

Playbook: [patterns.md](patterns.md) (proven in merged PRs) and [general.md](general.md) (well-known leads per language). Protocol: [measure.md](measure.md) (how to prove it). Kit: [scripts/perf-scout/](../../scripts/perf-scout/), called `<kit>` below (installed for Claude Code at `~/.claude/complexity-optimizer/perf-scout/`).

## 0. Gate the repo

Read `CONTRIBUTING.md`, any `AI_POLICY.md` and the PR template first; resolve explicit restrictions before reviewing PR history. Then inspect the last 60 closed PRs (`gh api "repos/<o>/<r>/pulls?state=closed&per_page=60"`) for external performance contributions.

- Count external PRs merged and distinct external authors. A PR is a performance one when its title, labels or body claim a time or memory gain; external when its `author_association` is not `OWNER`, `MEMBER` or `COLLABORATOR`; merged when `merged_at` is set. Concentration in 3-4 authors is a screening signal (often the team without the member badge); treat affiliation as unknown unless metadata shows it.
- Record the exact submission route the project asks for: issue, discussion or PR, any required maintainer invitation, and the target branch. Draft that artifact (fastapi #15620-#15622 asked for a discussion and a PR only when the team requests it; OGGM #1891 asked to retarget `dev`, not `master`).
- The repo has an AI policy (disclosure required, or AI-assisted work restricted: scikit-learn, Ghostty, matplotlib, curl, Gentoo) → stop and ask the user how to proceed.
- CLA → the user signs it; note it.
- Search open issues and PRs for the area, so the work does not duplicate someone's.
- History questions (why is it like this, was it tried): when `git rev-parse --is-shallow-repository` prints true, `git log -S` and `git blame` stop at the clone boundary; read history with `gh api "repos/<o>/<r>/commits?path=<file>"` or `git fetch --unshallow` first.
- For each candidate (after step 2), check open issues and PRs, the default and development branches, merged PRs and release notes. Already implemented → drop; overlapping planned work → coordinate first. Already fixed upstream is a recurring close reason (Mole #773 "already addressed in commit 4b40bd0", BERTopic #2553).

Done when: you have recorded, with links, the policy conditions (AI, CLA), the submission route and target branch, and evidence of external perf acceptance, marking inferences as inferences. Explicit refusal → stop; insufficient evidence → report unknown, not rejection.

## 1. Find the hot path

1. Set up with the repo's own contributor instructions. Record commit, runtime and dependency versions, build mode, thread count and data source. Confirm the run executes the checked-out source (not an installed copy). Record a memory and time budget that fits the machine's free RAM; run builds, tests and benchmarks one at a time, keep test datasets at ≤300 points, and pick the affected test subset, reporting what was left out.
2. Identify the backend users actually run and any replacement the maintainers recommend; confirm which implementation executes (strict or no-fallback mode when available) and compare the candidate against that alternative before keeping it (clickhouse-connect #1152: the Rust codec under `native_codec="rust_strict"` already beat the Python change).
3. Build a **realistic workload**: the API or CLI path users call, on real-sized data within the budget (a large OSS repo, 1M rows, a real transcript). Save the exact command and its output as the reference. Maintainers reject toy inputs as theoretical.
4. Compare wall time with `user+sys`. Wall much larger than CPU suggests waiting (polling, locks, serial I/O, subprocesses: pattern F) or GPU work; parallel code can hide waits, so treat it as a hint.
5. Profile the right resource: CPU (`py-spy`, `cProfile`, Scalene for Python vs native time; Node `--cpu-prof`; Bun `--cpu-prof-md`; `cargo flamegraph`; shell: wrap each function with a timer), memory (memray, tracemalloc, peak RSS), or waits (timer per function, off-CPU); a native hot loop with a data-dependent `if` → branch-miss counters (general.md, *Badly predicted branch*).
6. No metric for the path yet → instrument it locally first (timer, counter, allocation trace), then measure. Leave permanent counters out of the patch unless something consumes them (context-mode #356).
7. Run at three or more input sizes. ~4x time at 2x input is a quadratic clue to confirm in the code, not proof.

Done when: the saved workload has a repeatable baseline and up to three attributed hot sites (CPU time, wait time or allocations), each with its metric. Report allocation attribution separately from aggregate peak RSS.

## 2. Match the playbook

For each hot site, walk [patterns.md](patterns.md) (proven in merged PRs) and name the pattern; when none fits, walk [general.md](general.md) (well-known leads per language), else mark it "unclassified". Then find **siblings**:

- Run the linter over the source (`python3 scripts/analyze_complexity.py <src> --format lines`, from this skill's directory, or the path in [linter.md](../linter.md#commands); it reads Cython and shell too) and grep for the same signature elsewhere (Bend: `Array.shift` in the channel, then the scheduler, then a linear `findIndex`).
- The fix changes a helper's contract → inspect every caller.
- The fix calls a helper the old code did not → read that helper's cost shape before measuring (a non-tail-recursive helper holds one stack frame per element: Bend #2110's `String.length`).
- Look for an already-optimized twin near the slow code; the repo's own fast version is the safest fix to copy (hdbscan `mst_linkage_core` vs `_vector`).
- A lint hit is a candidate only when it lands on a hot site from step 1 or on the sibling of a fixed one, and was not already proposed and closed upstream (step 0 PR history).

Done when: every candidate has a patterns.md letter, a general.md entry, or "unclassified", plus a file:line, the measured mechanism, and the siblings checked.

## 3. Filter

Drop a candidate when the evidence says a maintainer would not take it. Each rule comes from a real rejection.

- **Small user impact**: judge absolute and relative gain on the realistic workload against the maintenance cost. A few ms on a path dominated by seconds of network or LLM time does not move users (claude-agent-sdk `claude -v`: 9 ms of a multi-second query).
- **Complexity over benefit**: a new moving part (background job, cache with invalidation, flag) for a small win (tw93 closed Mole #1881: 1.3 s not worth a second job).
- **Maintenance cost**: for an algorithm rewrite or an added moving part, keep the candidate only when the diff stays small and reads at least as clearly as the original; for a cache over repeated lookups, first check whether removing the repeated work beats caching it (sentence-transformers #4297 and #4298, Bend #2037).
- **Intentional simplicity**: drop tuning of code maintainers explicitly keep simple (Bend #1916: reference JS runtime). When the slow code is generated or written in the repo's own language, look for the fix in the generator before adding a native fast path (Bend #2131: they fixed the compiler in #2134 instead of taking a new C intrinsic). **Runtime- or platform-specific gain**: keep only when other supported runtimes preserve behavior and do not regress; report which platforms were measured and which only inferred (Bun's `shift` is already O(1); xgboost #12832 measured a gain on macOS, neutral on Linux GCC, MSVC inferred from the code, and was closed as "a custom sort for a minor issue").
- **Behavior changes**: output, ordering, tie-breaking or numeric verdicts differ (umap #1273 argpartition picked other neighbors on duplicates, reverted in #1292; Bend #1920 loader diverged from the CLI). A fix that skips a check behind a precomputed flag must prove that flag on every input path; copying the optimized sibling does not prove it (xgboost #12830).
- **Cache or moved call outside its guard**: for a cached, batched or reordered call, check that the moved call keeps the same timeout and fallback, the key matches the consumer's granularity, and every write path invalidates it.
- **Invisible to the repo's benchmarks** (fastapi CodSpeed: "will not alter performance"): add a benchmark covering the path, or draft the artifact step 0 requires.

**Gate: no patch before this card is filled with measured values.** Most closed PRs behind this playbook fail one of its rows, and each row costs less to check than the patch.

| Row | Stop when | Closed for this |
|---|---|---|
| End-to-end gain: % of the whole realistic workload, from a throwaway edit | It is within noise, whatever the function's own speedup | clickhouse-connect #1208, #1209, #1211, #1212 |
| Incoming replacement: the backend or rewrite the maintainers recommend, run on the same workload | It already beats the fix | clickhouse-connect #1208, #1209, #1211, #1212 |
| Size: lines and new concepts the fix adds | The gain does not clearly pay for them | sentence-transformers #4297, #4298, xgboost #12832, Mole #1881 |
| Invitation: the route recorded in step 0 | The project wants a discussion or issue first: draft that with the measurements, and write no patch until they ask for one | fastapi #15620, #15638 |

Done when: each survivor has its card, and records its measured baseline cost, mechanism, simplest viable fix, the callers it affects, and the command or test that will verify behavior. No survivor is a valid result: report the workload examined and each rejection reason, without a patch.

## 4. Prove and hand off

0. Repeat the full step 0 candidate check before patching and immediately before any approved upstream submission; a maintainer may have fixed it while you worked.
1. Establish an executable behavior check before the smallest fix.
   - Bug fix: a regression check fails on base and passes on the branch, committed before the fix (toponymy #225). Pure optimization: the behavior checks pass on both sides and the benchmark shows the gain; an existing runnable check may suffice (xgboost #12816 "a test is not necessary for this small optimization"). Place any new test where the repo keeps its tests, in their style.
   - **Lifecycle check**, when the change moves who schedules, buffers or owns the work (background job, async, stream, shared reader): the check covers the cancellation, shutdown and consumer paths main handles that this change touches (two consumers only when the contract allows them), plus a separate test that goes red with the new path disabled: a passing equivalence test alone can skip the new path (Mole #1880, clickhouse-connect #1129, bullmq #5050).
2. Run the repo's tests, lint and typecheck; save commands and exit codes.
3. A second review (another agent or a person) before the final measurement, so its changes land in the measured code. Without one, say so.
4. Measure per [measure.md](measure.md) with the baseline workload and give a VERIFIED / REFUTED / UNVERIFIED verdict. VERIFIED needs preserved behavior and a repeatable gain in the target metric. Any code change after this step re-runs the cases the body cites (xgboost #12832 published macOS numbers from the pre-review code).
5. Review the final diff against the repo's contribution rules and this workflow's filters.
6. Volume: by default, one or two perf PRs per repo in flight. Group related changes when that shortens review (clickhouse-connect #1110: "Ten PRs is a lot to review separately", asked to fold them into groups), and follow the project's automation policy (joblib #1924 blocked a PR for automation signals).

Done when: each finding has a tested patch (only the draft when the route asks for a discussion or issue first), reproducible numbers, a verdict and a draft of the artifact step 0 requires, or an explicit blocker naming the missing evidence. Submission requires the project's policy conditions and the user's ok.
