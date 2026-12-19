# Evaluation dataset

**Status: planned. No case, result or agent comparison below has been measured yet.**

The goal is to turn merged performance PRs into test cases for coding agents. Each case is the code before the fix, the code after it, and a benchmark that checks both give the same output. With that, we can ask two questions with numbers instead of opinions: does the scanner find the bottleneck, and does an agent with this skill fix it better than one without?

## Layout of one case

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

## Metrics

| Metric | Question it answers | How it is computed |
|---|---|---|
| Detection rate | Does the scanner flag the slow code? | Cases where `before.py` has a finding on the changed lines, over all cases |
| Precision | How many findings are real? | Confirmed findings over all findings, from [`verdicts.py`](../skills/complexity-optimizer/scripts/verdicts.py) |
| Fix rate | Does the agent fix it? | Runs where the agent's patch is faster than `before.py` by at least the noise margin |
| Correctness | Does the fix keep the behavior? | Runs where the patched output equals `before.py`'s output and the case's tests pass |
| Speedup | How much faster? | Median of interleaved before/after pairs, with the input size |
| Token cost | How much does the fix cost? | Input + output tokens the agent used |
| Time to fix | How long does it take? | Wall time from prompt to final patch |

## Agent comparison

Not measured yet.

| Agent | Detection | Correctness | Speedup | Cost |
|---|---|---|---|---|
| Codex | — | — | — | — |
| Codex + skill | — | — | — | — |
| Claude Code | — | — | — | — |
| Claude Code + skill | — | — | — | — |

Each agent gets the same prompt, the same repository at the PR's base commit, and the same time limit. Only the skill changes.

## What exists today

The scanner already has a labeled rule corpus in [`tests/cases/`](../tests/cases/): small files where each line says which finding it must produce. `python3 scripts/evaluate_rules.py` reports precision and recall per rule. The dataset above adds real code from real PRs on top of those synthetic cases.
