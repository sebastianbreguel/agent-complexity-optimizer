"""End-to-end tests of analyze_complexity.py: file selection, ranking, output formats, CI flags."""

from __future__ import annotations

import concurrent.futures
import json
import multiprocessing
import os
import subprocess
import sys
import threading
from pathlib import Path

import pytest
from complexity_scanner.discovery import is_test_path

from complexity_scanner import cli

SCANNER = Path(__file__).resolve().parent.parent / "skills" / "complexity-optimizer" / "scripts" / "analyze_complexity.py"
FIXTURES = Path(__file__).resolve().parent / "fixtures"

RUST_WITH_INLINE_TESTS = """
fn before(users: &[User]) {
    for user in users {
        let id = Regex::new("id-[0-9]+").unwrap();
    }
}

#[cfg(test)]
use crate::fixtures::{
    users,
};

fn between(users: &[User]) {
    for user in users {
        let id = Regex::new("id-[0-9]+").unwrap();
    }
}

#[cfg(test)]
use crate::fixtures::roles;

fn after(users: &[User]) {
    for user in users {
        let id = Regex::new("id-[0-9]+").unwrap();
    }
}

#[cfg(test)]
// These read the fixtures.
#[allow(dead_code)]
mod tests { // unit
    const JSON: &str = r#"{
}
"#;
    const CODE: &str = "fn main() {
    print(\\"}\\");
}
";
    const YAML: &str = indoc! {"
        size: 1
"};
    const ROOT: &[u8] = br"C:\\";

    fn helper() {
        for user in users() {
            let id = Regex::new("id-[0-9]+").unwrap();
        }
    }
}

fn last(users: &[User]) {
    for user in users {
        let id = Regex::new("id-[0-9]+").unwrap();
    }
}
"""


def run_scanner(target: Path, *flags: str, check: bool = True) -> subprocess.CompletedProcess:
    result = subprocess.run([sys.executable, str(SCANNER), str(target), *flags], capture_output=True, text=True)
    if check:
        assert result.returncode == 0, f"Scanner failed: {result.stderr}"
    return result


def scan_json(target: Path, *flags: str) -> dict:
    return json.loads(run_scanner(target, "--format", "json", "--max-findings", "1000", *flags).stdout)


def kinds_for(report: dict, filename: str) -> set[str]:
    return {f["kind"] for f in report["findings"] if f["path"].endswith(filename)}


def git(repo: Path, *args: str) -> None:
    subprocess.run(["git", *args], cwd=repo, check=True, capture_output=True)


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    git(tmp_path, "init", "-q", "-b", "main")
    git(tmp_path, "config", "user.email", "test@example.com")
    git(tmp_path, "config", "user.name", "test")
    (tmp_path / "old.py").write_text("def f(a, b):\n    for x in a:\n        for y in b:\n            print(x, y)\n")
    git(tmp_path, "add", ".")
    git(tmp_path, "commit", "-q", "-m", "init")
    return tmp_path


class TestFixtures:
    def test_detects_each_fixture_pattern(self):
        report = scan_json(FIXTURES)
        assert "nested-loop" in kinds_for(report, "nested_loops.py")
        assert "nested-loop" in kinds_for(report, "nested_loops.js")
        assert kinds_for(report, "n_plus_one.py") == {"io-or-query-in-loop"}
        assert "membership-in-loop" in kinds_for(report, "membership_in_loop.py")
        assert "sort-in-loop" in kinds_for(report, "sort_in_loop.py")
        assert "render-derived-work" in kinds_for(report, "render_path.tsx")

    def test_clean_code_has_no_findings(self):
        report = scan_json(FIXTURES)
        for clean in ("clean_code.py", "clean_code.js", "constants_module.ts"):
            assert not kinds_for(report, clean), clean

    def test_render_zone_closes_at_component_end(self):
        report = scan_json(FIXTURES)
        lines = [f["line"] for f in report["findings"] if f["path"].endswith("render_path.tsx")]
        assert lines and all(line <= 4 for line in lines), lines

    def test_confidence_follows_the_scanner(self):
        report = scan_json(FIXTURES)
        assert {f["confidence"] for f in report["findings"] if f["path"].endswith(".py")} == {"high"}
        assert {f["confidence"] for f in report["findings"] if f["path"].endswith(".js")} == {"low"}


class TestFileSelection:
    def test_tests_are_skipped_by_default(self):
        report = scan_json(FIXTURES)
        assert not any("__tests__" in f["path"] for f in report["findings"])
        assert report["skipped"]["tests"] >= 1

    def test_include_tests(self):
        report = scan_json(FIXTURES, "--include-tests")
        assert any("__tests__" in f["path"] for f in report["findings"])

    def test_test_folders_of_other_ecosystems(self):
        assert is_test_path("Src/Json.FuzzTests/Writer.cs")
        assert is_test_path("app/src/androidTest/java/Login.kt")
        assert not is_test_path("plugins/Console/Commands/GenerateTest.php")  # a command that writes tests
        assert not is_test_path("src/latest/client.ts")
        assert not is_test_path("src/abTest/assign.ts")

    def test_rust_tests_inside_a_source_file(self, repo: Path):
        (repo / "lib.rs").write_text(RUST_WITH_INLINE_TESTS)

        def functions(*flags: str) -> set[str]:
            return {f["function"] for f in scan_json(repo, *flags)["findings"] if f["path"] == "lib.rs"}

        assert functions() == {"before", "between", "after", "last"}
        assert functions("--include-tests") == {"before", "between", "helper", "after", "last"}

    def test_minified_files_are_skipped(self):
        report = scan_json(FIXTURES)
        assert not any(f["path"].endswith(".min.js") for f in report["findings"])
        assert report["skipped"]["generated"] >= 1

    def test_gitignored_files_are_skipped(self, repo: Path):
        (repo / ".gitignore").write_text("build_output/\n")
        (repo / "build_output").mkdir()
        (repo / "build_output" / "bundle.py").write_text((repo / "old.py").read_text())
        report = scan_json(repo)
        assert {f["path"] for f in report["findings"]} == {"old.py"}

    def test_changed_only_scans_the_diff(self, repo: Path):
        (repo / "new.py").write_text("def g(ids, db):\n    for i in ids:\n        db.query(i)\n")
        report = scan_json(repo, "--changed", "main")
        assert {f["path"] for f in report["findings"]} == {"new.py"}

    def test_changed_with_unknown_base_fails_cleanly(self, repo: Path):
        result = run_scanner(repo, "--changed", "no-such-branch", check=False)
        assert result.returncode == 2
        assert "--changed" in result.stderr


class TestRanking:
    def test_findings_are_sorted_by_score(self):
        scores = [f["score"] for f in scan_json(FIXTURES)["findings"]]
        assert scores == sorted(scores, reverse=True)

    def test_io_outranks_membership(self):
        findings = scan_json(FIXTURES)["findings"]
        score = {f["kind"]: f["score"] for f in findings}
        assert score["io-or-query-in-loop"] > score["membership-in-loop"]

    def test_hotspots_group_by_function(self):
        hotspots = scan_json(FIXTURES)["hotspots"]
        assert {"load_all_profiles", "fetch_avatars", "find_matches"} <= {h["function"] for h in hotspots}

    def test_one_off_paths_rank_lower(self, repo: Path):
        (repo / "scripts").mkdir()
        (repo / "scripts" / "backfill.py").write_text((repo / "old.py").read_text())
        findings = {f["path"]: f for f in scan_json(repo)["findings"]}
        assert findings["scripts/backfill.py"]["context"] == "one-off"
        assert findings["scripts/backfill.py"]["score"] < findings["old.py"]["score"]

    def test_suppression_comment(self, repo: Path):
        (repo / "old.py").write_text(
            "def f(a, b):\n    for x in a:\n        for y in b:  # complexity: ignore (tiny)\n            print(x, y)\n"
        )
        assert scan_json(repo)["findings"] == []

    def test_density_grows_with_findings(self, repo: Path):
        clean = repo / "clean"
        clean.mkdir()
        (clean / "ok.py").write_text("def f(a):\n    return sum(a)\n")
        assert scan_json(clean)["density"] == 0
        assert scan_json(repo)["density"] > 0

    def test_one_query_loop_outranks_many_cheap_findings(self, repo: Path):
        checks = "".join(f"        if x in names{i}:\n            print(x)\n" for i in range(5))
        (repo / "old.py").write_text(
            f"def many(items, names0, names1, names2, names3, names4):\n    for x in items:\n{checks}"
            "\n\ndef one(ids, db):\n    for i in ids:\n        db.query(i)\n"
        )
        report = scan_json(repo)
        assert [f["kind"] for f in report["findings"]].count("membership-in-loop") == 5
        assert [h["function"] for h in report["hotspots"]] == ["one", "many"]


class TestOutput:
    def test_json_shape(self):
        report = scan_json(FIXTURES)
        assert {"scanned_files", "scanned_lines", "skipped", "density", "total_findings", "hotspots", "findings"} <= set(report)
        expected = {
            "path",
            "line",
            "function",
            "kind",
            "severity",
            "score",
            "confidence",
            "depth",
            "context",
            "code",
            "message",
            "suggestion",
        }
        assert all(expected <= set(f) for f in report["findings"])

    def test_markdown_report(self):
        output = run_scanner(FIXTURES).stdout
        assert "# Complexity Hotspots" in output
        assert "**Density:" in output
        assert "## Top functions" in output
        assert "db.query(" in output  # code snippet of the finding

    def test_max_findings_keeps_hotspots_complete(self):
        report = scan_json(FIXTURES, "--max-findings", "1")
        assert len(report["findings"]) == 1
        assert len(report["hotspots"]) > 1


class TestLinterOutput:
    def test_lines_format_is_clickable(self):
        lines = run_scanner(FIXTURES, "--format", "lines").stdout.splitlines()
        assert any(line.startswith("n_plus_one.py:") and ": high io-or-query-in-loop " in line for line in lines)

    def test_rules_and_explain_need_no_repo(self, tmp_path: Path):
        missing = tmp_path / "missing"
        assert "mask-scan-in-loop" in run_scanner(missing, "--rules").stdout
        explained = run_scanner(missing, "--explain", "mask-scan-in-loop").stdout
        assert "TutteInstitute/fast_hdbscan#108" in explained

    def test_warnings_of_the_scanned_code_are_not_printed(self, tmp_path: Path):
        (tmp_path / "old_regex.py").write_text('PATTERN = "\\s+"\n')
        assert run_scanner(tmp_path).stderr == ""


class TestLargeRepository:
    """Many files are scanned in several processes. Nothing in the report may show it."""

    @pytest.fixture
    def paths(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> list[Path]:
        monkeypatch.setattr(cli.os, "cpu_count", lambda: 2)
        for number in range(cli.MIN_FILES_TO_SPLIT):
            (tmp_path / f"orders_{number:03}.py").write_text("for order in orders:\n    for item in items:\n        print(order, item)\n")
        (tmp_path / "test_orders.py").write_text("for order in orders:\n    print(order)\n")
        (tmp_path / "orders_pb.py").write_text("# Code generated by protoc. DO NOT EDIT.\nx = 1\n")
        return sorted(tmp_path.iterdir())

    def test_same_result_as_one_process(self, tmp_path: Path, paths: list[Path]):
        split = cli.scan_in_processes(tmp_path, paths, include_tests=False)
        assert split == cli.scan_files(tmp_path, paths, include_tests=False)
        assert cli.scan_in_processes(tmp_path, paths, include_tests=True) == cli.scan_files(tmp_path, paths, include_tests=True)
        assert all(vars(split).values())  # an empty field proves nothing about how the batches are joined
        assert [f.path for f in split.findings] == [f"orders_{number:03}.py" for number in range(cli.MIN_FILES_TO_SPLIT)]

    def test_the_command_scans_in_other_processes(
        self, tmp_path: Path, paths: list[Path], monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ):
        for extra in paths[cli.MIN_FILES_TO_SPLIT :]:
            extra.unlink()
        this_process = os.getpid()

        def is_test_path(relpath: str) -> bool:
            assert os.getpid() != this_process
            return False

        monkeypatch.setattr(cli, "is_test_path", is_test_path)
        cli.main([str(tmp_path), "--format", "json"])
        assert json.loads(capsys.readouterr().out)["total_findings"] == cli.MIN_FILES_TO_SPLIT

    @pytest.mark.skipif("fork" not in multiprocessing.get_all_start_methods(), reason="only a forked worker is left waiting")
    @pytest.mark.parametrize("limit", ["processes", "threads"])
    def test_stops_the_processes_that_did_start(self, tmp_path: Path, paths: list[Path], monkeypatch: pytest.MonkeyPatch, limit: str):
        started = []
        start_process = multiprocessing.process.BaseProcess.start

        def start(process: multiprocessing.process.BaseProcess) -> None:
            if limit == "processes" and len(started) == 2:
                raise BlockingIOError("Resource temporarily unavailable")
            start_process(process)
            started.append(process)

        def start_thread(thread: threading.Thread) -> None:
            raise RuntimeError("can't start new thread")

        monkeypatch.setattr(cli.os, "cpu_count", lambda: 6)
        monkeypatch.setattr(multiprocessing.process.BaseProcess, "start", start)
        if limit == "threads":
            monkeypatch.setattr(threading.Thread, "start", start_thread)
        start_method = multiprocessing.get_start_method()
        multiprocessing.set_start_method("fork", force=True)
        try:
            result = cli.scan_in_processes(tmp_path, paths, include_tests=False)
            assert len(result.findings) == cli.MIN_FILES_TO_SPLIT
            assert started
            assert not any(process.is_alive() for process in started)
        finally:
            multiprocessing.set_start_method(start_method, force=True)
            for process in started:
                process.terminate()
                process.join()

    def test_scans_without_processes_where_they_cannot_start(self, tmp_path: Path, paths: list[Path], monkeypatch: pytest.MonkeyPatch):
        attempts = []

        def refuse(processes: int):
            attempts.append(processes)
            raise PermissionError("no semaphores in this sandbox")

        monkeypatch.setattr(concurrent.futures, "ProcessPoolExecutor", refuse)
        result = cli.scan_in_processes(tmp_path, paths, include_tests=False)
        assert len(attempts) == 1
        assert len(result.findings) == cli.MIN_FILES_TO_SPLIT

    def test_few_files_start_no_process(self, tmp_path: Path, paths: list[Path], monkeypatch: pytest.MonkeyPatch):
        monkeypatch.setattr(concurrent.futures, "ProcessPoolExecutor", lambda processes: pytest.fail("started processes"))
        few = paths[: cli.MIN_FILES_TO_SPLIT - 1]
        assert len(cli.scan_in_processes(tmp_path, few, include_tests=False).findings) == len(few)


class TestCiFlags:
    def test_fail_on_high(self, repo: Path):
        assert run_scanner(repo, "--fail-on", "high", check=False).returncode == 0  # nested-loop is medium
        assert run_scanner(repo, "--fail-on", "medium", check=False).returncode == 1
        (repo / "old.py").write_text("def f(ids, db):\n    for i in ids:\n        db.query(i)\n")
        assert run_scanner(repo, "--fail-on", "high", check=False).returncode == 1
        (repo / "old.py").write_text("def f(a):\n    return sum(a)\n")
        assert run_scanner(repo, "--fail-on", "high", check=False).returncode == 0

    def test_baseline_reports_new_and_fixed(self, repo: Path):
        baseline = repo / "baseline.json"
        run_scanner(repo, "--write-baseline", str(baseline))
        (repo / "new.py").write_text("def g(ids, db):\n    for i in ids:\n        db.query(i)\n")
        (repo / "old.py").write_text("def f(a):\n    return sum(a)\n")
        report = scan_json(repo, "--baseline", str(baseline))
        assert report["baseline"] == {"new": 1, "fixed": 1}
        assert [f["status"] for f in report["findings"]] == ["new"]

    def test_new_findings_are_listed_first(self, repo: Path):
        baseline = repo / "baseline.json"
        run_scanner(repo, "--write-baseline", str(baseline))
        (repo / "new.py").write_text("def g(ids, names):\n    for i in ids:\n        if i in names:\n            print(i)\n")
        findings = scan_json(repo, "--baseline", str(baseline))["findings"]
        assert [f["status"] for f in findings] == ["new", "known"]
        assert findings[0]["score"] < findings[1]["score"]

    def test_fail_on_ignores_known_findings(self, repo: Path):
        baseline = repo / "baseline.json"
        run_scanner(repo, "--write-baseline", str(baseline))
        assert run_scanner(repo, "--baseline", str(baseline), "--fail-on", "high", check=False).returncode == 0
        (repo / "new.py").write_text("def g(ids, db):\n    for i in ids:\n        db.query(i)\n")
        assert run_scanner(repo, "--baseline", str(baseline), "--fail-on", "high", check=False).returncode == 1

    def test_baseline_survives_line_shifts(self, repo: Path):
        baseline = repo / "baseline.json"
        run_scanner(repo, "--write-baseline", str(baseline))
        (repo / "old.py").write_text("import os\n\n\n" + (repo / "old.py").read_text())
        assert scan_json(repo, "--baseline", str(baseline))["baseline"] == {"new": 0, "fixed": 0}


class TestReviewRegressions:
    QUERY_LOOP = "def g(ids, db):\n    for i in ids:\n        db.query(i)\n"

    def test_prose_about_editing_is_not_a_generated_marker(self, repo: Path):
        (repo / "order.py").write_text("# Do not edit the order of these steps by hand.\n" + self.QUERY_LOOP)
        assert "order.py" in {f["path"] for f in scan_json(repo)["findings"]}

    def test_one_long_line_does_not_hide_a_file(self, repo: Path):
        (repo / "prompt.py").write_text(f'PROMPT = "{"x" * 1500}"\n' + self.QUERY_LOOP)
        assert "prompt.py" in {f["path"] for f in scan_json(repo)["findings"]}

    def test_tool_generated_files_are_skipped_and_listed(self, repo: Path):
        (repo / "api_pb2.py").write_text("# @generated by protoc\n" + self.QUERY_LOOP)
        report = scan_json(repo)
        assert "api_pb2.py" not in {f["path"] for f in report["findings"]}
        assert report["generated_files"] == ["api_pb2.py"]

    def test_missing_root_is_an_error(self, tmp_path: Path):
        result = run_scanner(tmp_path / "typo", "--fail-on", "high", check=False)
        assert result.returncode == 2
        assert "not a directory" in result.stderr

    def test_changed_with_baseline_only_counts_scanned_files_as_fixed(self, repo: Path):
        baseline = repo / "baseline.json"
        run_scanner(repo, "--write-baseline", str(baseline))
        git(repo, "add", ".")
        git(repo, "commit", "-q", "-m", "baseline")
        git(repo, "checkout", "-q", "-b", "feature")
        (repo / "new.py").write_text("# only a comment\n")
        report = scan_json(repo, "--changed", "main", "--baseline", str(baseline))
        assert report["baseline"] == {"new": 0, "fixed": 0}
        assert report["density"] is None

    def test_unparseable_python_falls_back_to_text(self, repo: Path):
        (repo / "nul.py").write_bytes(b"x = 1\x00\n" + self.QUERY_LOOP.encode())
        (repo / "deep.py").write_text("x = " + " + ".join(["1"] * 3000) + "\n")
        kinds = {f["path"]: f["kind"] for f in scan_json(repo)["findings"]}
        assert kinds.get("deep.py") in (None, "parse-error")
        assert "nul.py" in kinds
