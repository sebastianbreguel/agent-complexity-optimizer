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
- **The two newest rules moved nothing here.** `regex-compile-per-call` and `key-list-for-lookup` came from other merged PRs; on these 300 the totals are the same with and without them.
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

## Next to other linters

One scan of the same 32 public repositories (listed below), without tests or minified files. "Both" counts their findings that we also report at most two lines away.

| Linter, its performance rules | Reads | It reports | Both | We report there |
|---|---|---:|---:|---:|
| ruff 0.17.8 | Python, 11 repositories | 3,277 | 132 | 4,935 |
| oxlint 1.99.0 | JavaScript and TypeScript, 18 | 2,879 | 1,154 | 4,485 |
| rubocop-performance 1.27.0 | Ruby, 2 | 589 | 32 | 1,413 |
| PMD 7.30.0 | Java, 2 | 421 | 17 | 124 |

They answer different questions, so running both makes sense. A finding of either one is a lead, and more findings does not mean better.

- **What they see and we leave out:** a faster way to write one line, with the same gain at any size. `x in {"a", "b"}` instead of `x in ("a", "b")` is 2,738 of ruff's 3,277.
- **What we see and they leave out:** cost that grows with the data. Nested loops, searches inside a loop and queries or files read inside a loop are 70% of our findings. In Python and JavaScript, ruff and oxlint mark 4% of those.

Where both look for the same pattern:

| Their rule | They report | Both | What we skip |
|---|---:|---:|---|
| `no-await-in-loop` | 1,396 | 942 | retries, pagination, bundled files |
| `no-accumulating-spread` | 115 | 100 | fixed keys and bundled files, one miss; 9 more are reported at the copy, further down |
| `jsx-no-constructed-context-values` | 46 | 38 | a value that a variable or a call holds; a function written inline; `value` after another attribute (one miss) |
| `RUF015` (`list(x)[0]`) | 67 | 40 | read once, outside a loop |
| `prefer-array-find` | 27 | 10 | `filter(Boolean)` over the parts of one text; `filter` over several lines (missed) |
| `Performance/Detect` | 21 | 19 | blocks of several lines (missed) |
| `Performance/InefficientHashSearch` | 20 | 10 | `values.include?`, linear with or without the copy, and one constant |

This comparison found gaps of ours: copies inside `reduce` went from 36 to 100 of those 115, and contexts written as in React 19 (`<UserContext value={{ user }}>`) from 33 to 38 of those 46.

```bash
ruff check --isolated --preview --output-format json REPOSITORIES \
  --select PERF,RUF015,RUF017,SIM118,C413,C414,C419,FURB129,FURB142,FURB192,FURB145,ASYNC210,ASYNC220,ASYNC221,ASYNC222,ASYNC230,ASYNC251,PLR6201,PLC0206,PLR1730
oxlint --disable-nested-config --react-plugin --promise-plugin --import-plugin -A all -D perf -f json REPOSITORIES
rubocop --config rubocop.yml --format json REPOSITORIES   # the file below
pmd check -R category/java/performance.xml -f json -d REPOSITORIES
```

```yaml
plugins: [rubocop-performance]
AllCops: { DisabledByDefault: true, SuggestExtensions: false, TargetRubyVersion: 3.4 }
Performance: { Enabled: true }
```

Then drop the paths that `is_test_path` in `complexity_scanner/discovery.py` matches and those with `.min.`, and match by file and line. Ours: `analyze_complexity.py REPOSITORY --format json --max-findings 1000000`, one repository at a time.

<details><summary>Repositories and commits</summary>

BurntSushi/ripgrep 496a9db, django/django bb4be85, encode/httpx e347fb5, excalidraw/excalidraw c2afe49, google/gson e44a74a, home-assistant/core 256ccf52, JamesNK/Newtonsoft.Json 52fa3ae, laravel/framework 140cabc, mastodon/mastodon aa68118, nestjs/nest ae947f4, nlohmann/json f19ae72, pandas-dev/pandas f6b3856, prometheus/prometheus e358251, shadcn-ui/ui 7d685c2, square/okhttp 2fe847b, strapi/strapi 7e5b6ac, TanStack/query 2bd4cd0, tidyverse/dplyr 819c99f, tokio-rs/tokio 5b726c6, zulip/zulip c34b907, bitwarden/server 5b1d1c0, cli/cli 0c8853f, discourse/discourse 0251c030, etcd-io/etcd f85a0b3, jellyfin/jellyfin ffe8467, langgenius/dify af06951e, matomo-org/matomo d952076, netbox-community/netbox d0ccb7f, nushell/nushell d78bff3, saleor/saleor 30e9620, signalapp/Signal-Android c05596c, traefik/traefik b66bd2d.

</details>

Not compared: Clippy, staticcheck, Error Prone and the .NET analyzers. They have to build each project first, which runs its code.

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
