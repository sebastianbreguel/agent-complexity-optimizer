# Evaluation

Does the linter flag the code that real performance PRs fixed? Measured on 300 merged PRs. Does the skill make an agent fix it better? Not measured yet.

## Linter against merged PRs

`scripts/evaluate_prs.py` scans the changed source files of each PR at its merge base and at its head.

- **Flagged:** a finding sits on a line the PR changed, or next to one.
- **Explained:** that finding is also gone after the PR, from its function and from the file's total for that rule. This is the stronger signal, but it is an upper bound: it does not prove the finding names the PR's exact cause.
- **Findings per 1,000 lines:** the reading cost of those hits.

| PRs | Version | Flagged | Explained | Findings / 1,000 lines |
|---|---|---|---|---|
| Maintainer's own (110) | `addda39` | 25 (23%) | 14 (13%) | 7.9 |
| Maintainer's own (110) | now | 53 (48%) | 39 (35%) | 7.1 |
| Other authors, held out (97) | `addda39` | 12 (12%) | 5 (5%) | 3.6 |
| Other authors, held out (97) | now | 13 (13%) | 9 (9%) | 2.8 |

`addda39` is the last commit before the new rules.

How to read it:

- **The older version read fewer files.** It skipped `.pyx` and `.sh`, so its findings per 1,000 lines come from less code.
- **The first two rows are optimistic.** The new rules were written from those same PRs. The held-out rows are the honest estimate: those PRs were never read while writing rules, and a change of 4 in 97 is small enough to be partly luck.
- **Most performance PRs match no pattern.** On a third list, 93 PRs by other authors that we did read (`benchmarks/prs-dev.json`), explained stayed at 5. Those PRs add a cache, load something lazily, skip work in a special case or tune one library call. No rule over source code sees that, which is why the skill profiles after linting instead of trusting the list.
- **The sample is not random.** PRs were picked by title (`perf`, "speed up", "faster") from popular repositories, and a finding on a changed line can be a coincidence.

Reproduce it (needs `gh` for the first download, then runs offline in seconds):

```bash
python3 scripts/evaluate_prs.py                                          # the three lists in benchmarks/
python3 scripts/evaluate_prs.py --list benchmarks/prs-heldout.json --details
python3 scripts/evaluate_prs.py --scanner OTHER/analyze_complexity.py    # compare another version
```

Keep `prs-heldout.json` out of rule work: once a rule is tuned on it, the estimate is gone.

## Linter against labeled cases

[`tests/cases/`](../tests/cases/) holds small files where each line says which finding it must produce. `python3 scripts/evaluate_rules.py` reports precision and recall per rule. Every `expect` line must pass (`todo` and `todo-fp` lines lower the score on purpose), so it proves that nothing regressed, not that the linter is right on real code.

## Before/after pair per rule

[`benchmarks/rules/`](../benchmarks/rules) has one runnable file per rule with the slow version, the fix and an input of any size. The tests prove for each one that the linter flags only the slow version and that both return the same, so a rule can't promise a fix that changes the result. The measured times, and the four rules without a pair, are in [benchmarks.md](benchmarks.md).

## Agents with and without the skill

**Planned, nothing measured.** Each case is the code before a PR, the code after it, and a benchmark that checks both give the same output.

### Layout of one case

```text
benchmarks/
├── fast-hdbscan-tree-lookup/
│   ├── before.py        # code at the PR's base commit (or a minimal extract)
│   ├── after.py         # code at the merge commit
│   ├── benchmark.py     # builds the input, times both, compares outputs
│   └── metadata.json    # upstream PR, license, input sizes, expected rule
├── hdbscan-dbcv-memory/
├── clickhouse-map-decoding/
└── results.json         # one row per case, per scanner version or agent
```

A case reuses upstream code only when its license allows it, and `metadata.json` records that license.

### Metrics

| Metric | Question it answers | How it is computed |
|---|---|---|
| Detection rate | Does the scanner flag the slow code? | Cases where `before.py` has a finding on the changed lines, over all cases |
| Precision | How many findings are real? | Confirmed findings over all findings, from [`verdicts.py`](../skills/complexity-optimizer/scripts/verdicts.py) |
| Fix rate | Does the agent fix it? | Runs where the agent's patch is faster than `before.py` by at least the noise margin |
| Correctness | Does the fix keep the behavior? | Runs where the patched output equals `before.py`'s output and the case's tests pass |
| Speedup | How much faster? | Median of interleaved before/after pairs, with the input size |
| Token cost | How much does the fix cost? | Input + output tokens the agent used |
| Time to fix | How long does it take? | Wall time from prompt to final patch |

### Result table

| Agent | Detection | Correctness | Speedup | Cost |
|---|---|---|---|---|
| Codex | — | — | — | — |
| Codex + skill | — | — | — | — |
| Claude Code | — | — | — | — |
| Claude Code + skill | — | — | — | — |

Each agent gets the same prompt, the same repository at the PR's base commit, and the same time limit. Only the skill changes.
