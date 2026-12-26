# Contributing

Bug reports, false positives, missed bottlenecks and new rules are welcome.

## Setup

Python 3.10+ and Node 16+. The scanner has no dependencies; the tests need `pytest`. Go 1.22+ only to run the Go pairs and to rewrite docs/benchmarks.md.

```bash
pip install pytest
```

## Before opening a PR

Run the same checks as CI:

```bash
pytest tests/
python3 scripts/evaluate_rules.py
python3 scripts/render_rules.py --check
python3 scripts/sync_agents.py --check
node scripts/install.js --dry-run
```

## Reporting a false positive or a miss

1. Add a small file to `tests/cases/<language>/` that reproduces it.
2. Mark the line with `expect: <rule>` (must be reported), `todo: <rule>` (known miss) or `todo-fp: <rule>` (known false positive).
3. Run `python3 scripts/evaluate_rules.py` and fix the rule until the case passes.
4. Run `python3 scripts/render_rules.py` to update [docs/rules.md](docs/rules.md).

A new rule also needs its entry in `complexity_scanner/rules.py`: message, fix, before/after example and what to check first. Compare `python3 scripts/evaluate_prs.py --list benchmarks/prs-own.json --list benchmarks/prs-dev.json` before and after. Run `benchmarks/prs-heldout.json` once, when the rule is finished: tuning on it spoils the estimate.

It needs a runnable pair too: `benchmarks/rules/<rule>.py` (or `.js`, `.go`, `.sh`) with `before`, `after`, `make_input(n)` (`makeInput` in JavaScript and Go; shell pairs get `n` paths) and the size `N` to time. `pytest tests/test_rule_benchmarks.py` checks that the linter flags only `before` and that both return the same. Time it with `python3 scripts/benchmark_rules.py --rule <rule>`; without `--rule` the script measures every pair and rewrites [docs/benchmarks.md](docs/benchmarks.md). A rule whose cost is not the time of one call goes in `NOT_MEASURED` in `scripts/benchmark_rules.py`, with the reason.

## Changing the skill

Edit [`skills/complexity-optimizer/SKILL.md`](skills/complexity-optimizer/SKILL.md), then regenerate the agent configs:

```bash
python3 scripts/sync_agents.py
```

CI fails if `agents/` is out of sync.

## Changing the docs

`pytest tests/test_docs.py` checks that every relative link and every script path in the README and `docs/` points to a file that exists.

## Changing a showcased result

The README charts are SVGs generated from `RESULTS` in [`scripts/render_charts.py`](scripts/render_charts.py). Edit the numbers there and in the tables, then run:

```bash
python3 scripts/render_charts.py
```

`pytest tests/test_charts.py` fails if a chart is stale or if the charts and the README table cite different PRs.

## Adding a benchmark case

The [agent comparison](docs/evaluation.md#agents-with-and-without-the-skill) is planned. Open an issue with the upstream PR before building a case, so we can check its license.
