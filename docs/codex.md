# Using it with Codex

Codex loads the skill from `skills/complexity-optimizer/`. The skill tells Codex to scan first, confirm each lead with a measurement, and only then change code.

## 1. Install

```bash
npx skills add sebastianbreguel/agent-complexity-optimizer -a codex -g -y
```

Codex then lists the skill as "Complexity Optimizer" (from [`skills/complexity-optimizer/agents/openai.yaml`](../skills/complexity-optimizer/agents/openai.yaml)).

## 2. Ask for a report

Call the skill by name in the prompt:

```text
Use $complexity-optimizer to analyze this codebase and give me a full complexity report.
```

Codex runs the scanner, triages each hotspot (how big n gets, how often the code runs, whether a fix is safe) and writes a report. Reports never edit project files.

## 3. Confirm one lead

Ask Codex to measure the top finding before touching it:

```text
Use $complexity-optimizer to confirm the top hotspot with a growth benchmark.
```

The skill uses [`measure_growth.py`](../skills/complexity-optimizer/scripts/measure_growth.py), which runs a command at growing input sizes and fits the growth exponent:

```bash
python3 skills/complexity-optimizer/scripts/measure_growth.py "python3 bench.py {n}" --sizes 4000 8000 16000 32000
```

## 4. Fix it

```text
Implement the lowest-risk optimization from the report, run the tests, and benchmark before vs after.
```

Codex changes one thing, runs the tests, and reruns the same benchmark on both versions.

## 5. Keep it from coming back

Save the current findings once, then fail CI only on new high-severity ones (`--fail-on medium` adds the medium rules, such as nested loops):

```bash
python3 skills/complexity-optimizer/scripts/analyze_complexity.py . --write-baseline complexity-baseline.json
python3 skills/complexity-optimizer/scripts/analyze_complexity.py . --baseline complexity-baseline.json --fail-on high
```

The same flow works in Claude Code and the other agents in the [README](../README.md#supported-agents); only the install step changes.
