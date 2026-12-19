# Contributing

Bug reports, false positives, missed bottlenecks and new rules are welcome.

## Setup

Python 3.10+ and Node 16+. The scanner has no dependencies; the tests need `pytest`.

```bash
pip install pytest
```

## Before opening a PR

Run the same checks as CI:

```bash
pytest tests/
python3 scripts/evaluate_rules.py
python3 scripts/sync_agents.py --check
node scripts/install.js --dry-run
```

## Reporting a false positive or a miss

1. Add a small file to `tests/cases/<language>/` that reproduces it.
2. Mark the line with `expect: <rule>` (must be reported), `todo: <rule>` (known miss) or `todo-fp: <rule>` (known false positive).
3. Run `python3 scripts/evaluate_rules.py` and fix the rule until the case passes.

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

The [evaluation dataset](docs/evaluation.md) is planned. Open an issue with the upstream PR before building a case, so we can check its license.
