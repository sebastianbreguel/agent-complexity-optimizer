"""Every before/after pair in benchmarks/rules proves its rule: flagged before, silent after, same result."""

import json
import shutil
import subprocess
from pathlib import Path
from typing import Any

import pytest
from benchmark_rules import JS_RUNNER, NOT_MEASURED, RESULTS, TARGET, full_size, load_pair, pairs, render, run_go, run_shell, task
from complexity_scanner.rules import RULES
from complexity_scanner.scanners import scan_source

PAIRS = pairs()
SIZES = [0, 1, 2, 3, 10, 25]
# `before` runs these; every other pair has the slow pattern in `before` itself.
SLOW_HELPERS = {
    "await-in-loop": "one_by_one",
    "blocking-call-in-async": "blocking_handler",
    "regex-compile-per-call": "normalizeCompiling",
}


def plain(value: Any) -> Any:
    """NumPy arrays as lists, because `==` on two arrays compares element by element."""
    return value.tolist() if hasattr(value, "tolist") else value


def with_suffix(suffix: str) -> list:
    return [pytest.param(path, id=rule) for rule, path in PAIRS.items() if path.suffix == suffix]


def test_every_rule_has_a_pair_or_a_reason() -> None:
    assert set(PAIRS) | set(NOT_MEASURED) == set(RULES) - {"parse-error"}
    assert not set(PAIRS) & set(NOT_MEASURED)


@pytest.mark.parametrize("rule", PAIRS)
def test_linter_flags_only_the_slow_version(rule: str) -> None:
    text = PAIRS[rule].read_text(encoding="utf-8")
    findings = scan_source(PAIRS[rule].name, PAIRS[rule].suffix, text, text.splitlines())
    assert {finding.kind for finding in findings} == {rule}
    assert {finding.function for finding in findings} == {SLOW_HELPERS.get(rule, "before")}


@pytest.mark.parametrize("path", with_suffix(".py"))
def test_python_pair_returns_the_same(path: Path) -> None:
    try:
        pair = load_pair(path)
    except ModuleNotFoundError as missing:
        pytest.skip(f"needs {missing.name}")
    for n in SIZES:
        assert plain(pair.before(*pair.make_input(n))) == plain(pair.after(*pair.make_input(n))), f"n = {n}"


@pytest.mark.skipif(not shutil.which("node"), reason="needs node")
@pytest.mark.parametrize("path", with_suffix(".js"))
def test_javascript_pair_returns_the_same(path: Path) -> None:
    command = ["node", str(JS_RUNNER), "check", str(path), *map(str, SIZES)]
    checked = json.loads(subprocess.run(command, check=True, capture_output=True, text=True).stdout)
    assert checked == [{"n": n, "same": True} for n in SIZES]


@pytest.mark.skipif(not shutil.which("go"), reason="needs go")
@pytest.mark.parametrize("path", with_suffix(".go"))
def test_go_pair_returns_the_same(path: Path) -> None:
    assert run_go(path, "check", *map(str, SIZES)) == [{"n": n, "same": True} for n in SIZES]


@pytest.mark.skipif(not shutil.which("bash"), reason="needs bash")
@pytest.mark.parametrize("path", with_suffix(".sh"))
def test_shell_pair_prints_the_same(path: Path) -> None:
    for n in SIZES:
        assert run_shell(path, "before", 1, n).stdout == run_shell(path, "after", 1, n).stdout, f"n = {n}"


def test_every_pair_has_saved_times_for_its_task_and_size() -> None:
    saved = [(row["rule"], row["task"], row["full"]["n"]) for row in json.loads(RESULTS.read_text(encoding="utf-8"))["results"]]
    assert saved == [(rule, task(path), full_size(path)) for rule, path in PAIRS.items()], "Run: scripts/benchmark_rules.py"


def test_benchmarks_page_is_current() -> None:
    assert TARGET.read_text(encoding="utf-8") == render(json.loads(RESULTS.read_text(encoding="utf-8"))), "Run: scripts/benchmark_rules.py"
