# agent-complexity-optimizer

[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
[![npm](https://img.shields.io/npm/v/agent-complexity-optimizer)](https://www.npmjs.com/package/agent-complexity-optimizer)
[![Agents](https://img.shields.io/badge/agents-13+-green)](#supported-agents)
[![CI](https://github.com/sebastianbreguel/agent-complexity-optimizer/actions/workflows/ci.yml/badge.svg)](https://github.com/sebastianbreguel/agent-complexity-optimizer/actions)

**Find performance bottlenecks. Prove they matter. Verify the fix.**

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/hero-dark.svg">
  <img alt="283 merged open-source pull requests across 27 projects; best measured speedup 15.9x" src="docs/assets/hero-light.svg">
</picture>

An open-source performance toolkit for AI coding agents. It is built on the method behind 283 merged pull requests across 27 open-source projects, including XGBoost, clickhouse-connect, UMAP and HDBSCAN ([how that is counted](docs/real-world-optimizations.md#how-the-pr-count-is-measured)).

Two parts, one path:

```text
 LINTER (seconds, no setup)          SKILL (your agent)
 analyze_complexity.py <repo>
 ┌──────────────┐   leads   ┌─────────┐   ┌───────┐   ┌─────┐   ┌───────┐
 │ 32 rules,    │ ────────> │ profile │ ─>│ match │ ─>│ fix │ ─>│ prove │
 │ 17 languages │           └─────────┘   └───────┘   └─────┘   └───────┘
 └──────────────┘            is it hot?   which one?   safely    old vs new
```

The linter finds known slow patterns. Most real slowdowns match no pattern ([measured on 300 merged PRs](docs/evaluation.md)), so the skill makes your agent profile before it touches code.

Works as a skill/plugin for **13 AI coding agents**, including OpenAI Codex, Claude Code and Cursor, or standalone via a dependency-free Python CLI.

> Extended from [codex-complexity-optimizer](https://github.com/Kappaemme-git/codex-complexity-optimizer) by [Kappaemme](https://github.com/Kappaemme-git). See [CREDITS.md](CREDITS.md) for full attribution and a breakdown of what this project adds.

## Demo

![What it does](https://raw.githubusercontent.com/sebastianbreguel/agent-complexity-optimizer/main/demo/promo.gif)

> Full-quality video: [demo/promo.mp4](https://github.com/sebastianbreguel/agent-complexity-optimizer/raw/main/demo/promo.mp4)

Given this code:

```python
def find_duplicates(users, transactions):
    duplicates = []
    for t in transactions:
        for u in users:                          # O(n*m) nested scan
            if u["id"] == t["user_id"]:
                duplicates.append(t)
    return duplicates

def get_user_orders(user_ids, db):
    results = []
    for uid in user_ids:
        order = db.query(f"SELECT * FROM orders WHERE user_id = {uid}")  # N+1
        results.append(order)
    return results
```

```ts
export async function notifyAll(users: User[], mailer: Mailer) {
  for (const user of users) {
    await mailer.send(user);
  }
}

export function indexById(items: Item[]) {
  return items.reduce((acc, item) => ({ ...acc, [item.id]: item }), {});
}
```

The scanner produces (trimmed):

```
# Complexity Hotspots

**Density: 23.8 points per 1,000 lines** · 2 files, 21 lines scanned · 4 findings

## Top functions

| # | Function          | Location        | Score | Findings               |
|---|-------------------|-----------------|-------|------------------------|
| 1 | `find_duplicates` | `example.py:4`  | 8.0   | nested-loop            |
| 2 | `get_user_orders` | `example.py:12` | 8.0   | io-or-query-in-loop    |
| 3 | `notifyAll`       | `notify.ts:3`   | 4.2   | await-in-loop          |
| 4 | `indexById`       | `notify.ts:8`   | 3.6   | quadratic-accumulation |

## Findings

### 1. HIGH io-or-query-in-loop · `example.py:12` · `get_user_orders`

    order = db.query(f"SELECT * FROM orders WHERE user_id = {uid}")  # N+1

- Finding: Database/API call inside a loop (possible N+1).
- Suggestion: Batch or preload (bulk fetch by IDs, join, dataloader) while preserving auth, filters, ordering, and error handling.
- score 8.0 · confidence high · loop depth 1
...
```

## Real-world optimizations

Merged pull requests by the maintainer that use the method this skill teaches. Each number comes from the PR's own benchmark; the [full table](docs/real-world-optimizations.md) gives the machine, input size and second environment for each one.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/speedups-dark.svg">
  <img alt="Improvement factor per optimization: datamapplot 15.9x, fast_hdbscan 13.0x, clickhouse-connect 2.7x, hdbscan 2.5x less memory, hdbscan 1.87x faster, Bend 1.63x, Mole 1.23x" src="docs/assets/speedups-light.svg">
</picture>

| Project | Optimization | Result | PR |
|---------|--------------|--------|----|
| fast_hdbscan | Group tree rows by parent once, not one scan per cluster | 13× faster `get_plot_data` (300k points) | [#108](https://github.com/TutteInstitute/fast_hdbscan/pull/108) |
| hdbscan | DBCV without stacking three square matrices | −60% peak memory (3 × 4,000 points, macOS) | [#762](https://github.com/scikit-learn-contrib/hdbscan/pull/762) |
| clickhouse-connect | Decode `Map` columns in Cython | −63% decode time (200k rows, macOS) | [#1207](https://github.com/ClickHouse/clickhouse-connect/pull/1207) |
| datamapplot | Cache the compiled medoid kernels | −94% time in a new process with the disk cache written (macOS) | [#233](https://github.com/TutteInstitute/datamapplot/pull/233) |
| hdbscan | One typed loop for membership vectors | 1.87× faster (20k-40k points) | [#764](https://github.com/scikit-learn-contrib/hdbscan/pull/764) |
| Bend | `Map.set` updates in one walk of the trie | −34% time, −28% peak RSS (320k updates, Linux VM) | [#2203](https://github.com/bendlang/bend/pull/2203) |
| Mole | Start each Gatekeeper check as soon as its app is planned | −19.8% time (one Mac, 17 apps) | [#2073](https://github.com/tw93/Mole/pull/2073) |

All seven were found and measured with the skill's [perf scout mode](skills/complexity-optimizer/references/perf-scout/workflow.md): gate the repo, profile a realistic workload, match the hot path to a [pattern playbook](skills/complexity-optimizer/references/perf-scout/patterns.md), and prove the fix with interleaved base/branch runs ([protocol](skills/complexity-optimizer/references/perf-scout/measure.md)). They were found by profiling; the linter flags two of the seven today ([details](docs/real-world-optimizations.md#what-the-results-have-in-common)).

## What It Detects

Every rule has a before/after example, a fix and what to check first, in [docs/rules.md](docs/rules.md) or offline with `--explain RULE`. 28 of the 32 also have a runnable before/after pair with its measured time, in [docs/benchmarks.md](docs/benchmarks.md).

| Languages | What the linter reads | Examples |
|-----------|-----------------------|--------------------|
| Python, Cython | The syntax tree | N+1 queries, sequential awaits, copies per iteration, nested loops, sorting or shifting in loops, row-by-row pandas, whole-array masks per key, full sort for top k, sparse conversions, numba kernels compiled per call or without a cache |
| JavaScript, TypeScript, React | Line heuristics | N+1 queries, sequential awaits, spread accumulation, `.includes` / `.find` per item, deep copies, regex per item, work redone on render |
| Go, Java, Kotlin, C#, Ruby, Rust, PHP, C++, Scala, Swift, Lua, R | Line heuristics | Nested loops, string building, linear lookups, front removal, regex per item (varies per language) |
| Shell | Line heuristics | A process or subshell per item |

Precision work so leads stay trustworthy on real repos:

- **Python is parsed with its AST** (high confidence). It knows that `for cell in row` walks the outer element (not a cross product), that loops over `range(3)` or `UPPER_CASE` constants are bounded, that `seen: set[str]`, `self.cache = {}` or `users_by_id` are O(1) lookups, and that `while` pagination, loops whose element is a chunk/batch/page (`for chunk in chunks`, `range(0, n, batch_size)`) and `return await` inside a loop are not per-element calls. Names are matched by whole tokens, so `entries` is not a retry and `webpage` is not a page.
- **The other languages** use line heuristics (low confidence) with the same ideas: strings and comments are blanked out, `Set`/`Map`/`HashSet` declarations are tracked, `repo.find({ where })` is a query and not a loop, and multi-line method chains and signatures are followed. An inner loop over `order.items`, `labels[order.id]` or a list loaded in the same iteration is not a cross product. Other listed extensions (Dart, Elixir, Zig, ...) get the generic patterns only.
- **Noise is filtered before ranking:** files ignored by `.gitignore`, tests (opt in with `--include-tests`; Rust's `#[cfg(test)]` modules too), and generated or minified files are skipped; migrations, seeds and scripts are ranked lower. Lines can be silenced with `complexity: ignore (reason)`.

## Install

### Claude Code (marketplace)

```bash
/plugin marketplace add sebastianbreguel/agent-complexity-optimizer
/plugin install complexity-optimizer@complexity-optimizer
```

### Codex

```bash
npx skills add sebastianbreguel/agent-complexity-optimizer -a codex -g -y
```

### All other agents (auto-detect)

```bash
npx agent-complexity-optimizer
```

Auto-detects installed agents (Cursor, Windsurf, Gemini CLI, Cline/Roo, Aider, OpenCode, Continue.dev, Amazon Q, Zed AI) and writes the correct config format for each. Preview with `--dry-run`.

**GitHub Copilot** reads instructions per-repository, so the installer can't set it up globally. Copy these into the repo you want to scan:

```bash
cp agents/copilot/copilot-instructions.md <your-repo>/.github/
mkdir -p <your-repo>/.github/complexity-optimizer
cp -R skills/complexity-optimizer/scripts/. <your-repo>/.github/complexity-optimizer/
```

### Standalone (no agent needed)

Python 3.10+, no dependencies. From a clone:

```bash
python3 skills/complexity-optimizer/scripts/analyze_complexity.py /path/to/repo                  # markdown report
python3 skills/complexity-optimizer/scripts/analyze_complexity.py /path/to/repo --format json    # for tools
python3 skills/complexity-optimizer/scripts/analyze_complexity.py /path/to/repo --changed main   # only files changed vs main
python3 skills/complexity-optimizer/scripts/analyze_complexity.py --explain mask-scan-in-loop    # example, fix, what to check
```

Or through npm (from the next release): `npx agent-complexity-optimizer lint /path/to/repo`, which prints one `path:line: severity rule message` per finding and takes the same flags.

## Supported Agents

| Agent | Install | Config format |
|-------|---------|---------------|
| Claude Code | marketplace / `npx skills add` | SKILL.md |
| Codex (OpenAI) | `npx skills add` | SKILL.md + openai.yaml |
| Pi | `npm install -g` | SKILL.md (pi.skills) |
| Cursor | auto-detect | `.mdc` rule |
| Windsurf | auto-detect | `.windsurfrules` |
| GitHub Copilot | manual (per-repo `.github/`) | `copilot-instructions.md` |
| Gemini CLI | auto-detect | `GEMINI.md` |
| Cline / Roo Code | auto-detect | `.clinerules` |
| Aider | auto-detect | `CONVENTIONS.md` |
| OpenCode | auto-detect | `AGENTS.md` |
| Continue.dev | auto-detect | Custom command YAML |
| Amazon Q | auto-detect | Rules `.md` |
| Zed AI | auto-detect | Assistant rules |

Agent config files under `agents/` are generated from [`skills/complexity-optimizer/SKILL.md`](skills/complexity-optimizer/SKILL.md) and a condensed template — edit the source, then run `python3 scripts/sync_agents.py` (CI fails on drift).

## Usage

Ask your agent naturally:

```
Find the performance bottlenecks in this repo and give me a report.
```

```
The /orders endpoint is slow. Find out why.
```

```
Review this branch for performance regressions.
```

To look for a performance contribution in an open-source repository:

```
Scout this repo for a performance PR worth sending upstream.
```

Reports are read-only by default. To apply a fix:

```
Implement the lowest-risk optimization from the report, run the tests, and benchmark before vs after.
```

The skill follows five steps, each with its own done condition: lint, profile, match, fix, prove. The guides cover good and bad practices for [Python, JavaScript/TypeScript, React, Go, JVM, C#, Ruby, Rust](skills/complexity-optimizer/references/languages/), [SQL/ORMs, data pipelines, and CI pipelines](skills/complexity-optimizer/references/domains/), plus [how to measure](skills/complexity-optimizer/references/measuring.md).

### Measure the growth order

`measure_growth.py` runs a command at growing input sizes, subtracts process startup, and fits the exponent of the median run with a 95% confidence interval, so "this is O(n^2)" becomes a measurement. It also reports how peak memory grows:

```bash
python3 skills/complexity-optimizer/scripts/measure_growth.py "python3 bench.py {n}" --sizes 4000 8000 16000 32000
```

```
         n    seconds   peak MB  local exp
      4000     0.0336      16.0          —
      8000     0.1032      16.3          —
     16000     0.3678      16.9       1.95
     32000     1.4459      18.2       2.01

Startup (n=0): 0.0106 s and 15.7 MB, subtracted before fitting.
Time exponent: 1.98 (95% CI 1.90 to 2.00, R² 1.00) -> O(n^2) (from 3 of 4 sizes)
Memory: under 10 MB above startup at most sizes, too little to fit.
```

When the interval spans more than one class it answers "inconclusive" and lists them, instead of guessing. Memory growth under 10 MB above startup is too small to fit, as here.

### Record verdicts

Each rule's weight is a judgment call until real verdicts measure its precision. After triaging or fixing a finding, record whether it was real; the report gives precision per rule and language and flags noisy rules:

```bash
python3 skills/complexity-optimizer/scripts/verdicts.py add ~/.complexity-optimizer/verdicts/shop.jsonl "src/orders.py::load_all::io-or-query-in-loop" confirmed
python3 skills/complexity-optimizer/scripts/verdicts.py report ~/.complexity-optimizer/verdicts/*.jsonl
```

### Use it with Codex

A step-by-step flow from install to a CI guard: [docs/codex.md](docs/codex.md).

### Use it in CI

Save today's findings as a baseline, then fail only when a change adds new high-severity ones; `--fail-on medium` adds the medium rules, such as nested loops ([severity of each rule](docs/rules.md)) (`--changed` alone selects whole files, so combine it with a baseline from the merge-base to review a branch):

```bash
python3 analyze_complexity.py . --write-baseline complexity-baseline.json    # once, commit the file
python3 analyze_complexity.py . --baseline complexity-baseline.json --fail-on high
```

Findings are matched by file, function and pattern (not line number), so unrelated edits don't make old findings look new. The report also shows how many baseline findings were fixed.

## Improving the Rules

Every rule is measured against a labeled corpus in [`tests/cases/`](tests/cases/): source files in each language where lines carry `expect: <pattern>` (must be reported), `todo: <pattern>` (known miss), or `todo-fp: <pattern>` (known false positive). Every other reported line counts as a false positive.

```bash
python3 scripts/evaluate_rules.py
```

```
rule                       TP   FP   FN  precision   recall
await-in-loop               4    0    0       100%     100%
io-or-query-in-loop        23    0    0       100%     100%
nested-loop                18    0    0       100%     100%
...
```

Found a false positive or a missed bottleneck in a real repo? Add a small case reproducing it to `tests/cases/<language>/`, run the evaluator, fix the rule, and `pytest` keeps it from regressing.

## What This Project Adds

The [original project](https://github.com/Kappaemme-git/codex-complexity-optimizer) supported Codex only. This fork extends it to 13 agents and adds:

- **Universal installer** — auto-detects agents and writes native config formats
- **Claude Code marketplace** — first-class plugin support
- **Ranked hotspots** — findings scored by pattern, loop depth and confidence, grouped by function, with a density that tracks progress
- **More patterns** — [32 rules](docs/rules.md), including array, numba, Cython and shell patterns taken from merged PRs
- **Precision on real code** — Python AST data-flow hints, type and naming heuristics, `.gitignore`/test/generated filtering
- **Diff and CI modes** — `--changed`, baselines, `--fail-on`
- **Measurement** — `measure_growth.py` (time and memory exponents with confidence intervals), profiling and benchmarking guides per language
- **Verdicts** — `verdicts.py` records whether findings were real and reports precision per rule
- **A labeled rule corpus** — per-rule precision/recall to keep improving the scanner
- **Perf scout mode** — the workflow, pattern playbook, measurement protocol and benchmark kit behind the [real-world optimizations](docs/real-world-optimizations.md)

## Evaluation

On 97 merged performance PRs by other authors, held out while writing the rules, the linter flags changed code in 13 and explains 9, at 2.8 findings per 1,000 lines. On the maintainer's own 110 PRs, where the new rules come from, it explains 39. Agents with and without the skill are not compared yet. Method, caveats and a comparison with ruff, oxlint, RuboCop and PMD: [docs/evaluation.md](docs/evaluation.md).

## Roadmap

- [ ] Reproduce 25 real-world performance optimizations as benchmark cases.
- [ ] Publish a benchmark dataset from merged OSS contributions.
- [ ] Evaluate coding agents with and without the skill.
- [ ] Add automated performance regression reviews on GitHub.
- [ ] Publish benchmark results per release.

## Maintainer

Maintained by [Seba Breguel](https://github.com/sebastianbreguel). The rules and guides come from performance work merged in projects such as XGBoost, UMAP, HDBSCAN, fast_hdbscan, clickhouse-connect, Bend and Mole; see [real-world optimizations](docs/real-world-optimizations.md).

## Contributing

False positives, missed bottlenecks and new rules are welcome. See [CONTRIBUTING.md](CONTRIBUTING.md).

## License

MIT
