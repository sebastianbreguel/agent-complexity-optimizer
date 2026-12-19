"""The perf scout benchmark kit: interleaved pairs, output digests and the body-table summary."""

from __future__ import annotations

import csv
import shlex
import subprocess
import sys
from pathlib import Path

import pytest

KIT = Path(__file__).resolve().parent.parent / "skills" / "complexity-optimizer" / "scripts" / "perf-scout"
MIN_PAIRS_FOR_SUMMARY = 10


def child(output_line: str) -> str:
    """A command that prints one line, standing in for one side's benchmark."""
    return shlex.join([sys.executable, "-c", f"print({output_line!r})"])


def bench(tmp_path: Path, *, pairs: int, base: str, branch: str, extra: tuple[str, ...] = ()) -> tuple[subprocess.CompletedProcess, Path]:
    out = tmp_path / "samples.csv"
    result = subprocess.run(
        [sys.executable, str(KIT / "bench_pairs.py"), "--pairs", str(pairs), "--warmup", "0",
         "--base", base, "--branch", branch, *extra, "--out", str(out)],
        capture_output=True, text=True,
    )
    return result, out


def summarize(samples: Path) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(KIT / "summarize.py"), str(samples), "case", "test env"],
        capture_output=True, text=True,
    )


def test_pairs_alternate_sides_and_summary_prints_one_row_per_metric(tmp_path: Path) -> None:
    same = child("DIGEST abc")
    result, samples = bench(tmp_path, pairs=MIN_PAIRS_FOR_SUMMARY, base=same, branch=same, extra=("--digest",))
    assert result.returncode == 0, result.stderr

    rows = list(csv.DictReader(line for line in samples.read_text().splitlines() if not line.startswith("#")))
    assert len(rows) == 2 * MIN_PAIRS_FOR_SUMMARY
    assert [rows[0]["side"], rows[2]["side"]] == ["base", "branch"], "the side that runs first alternates per pair"

    table = summarize(samples)
    assert table.returncode == 0, table.stderr
    assert {"process wall (s)", "process CPU, user+sys (s)", "process peak RSS (MiB)"} <= {
        line.split(" | ")[3] for line in table.stdout.splitlines()
    }


def test_different_outputs_fail_the_run(tmp_path: Path) -> None:
    result, _ = bench(tmp_path, pairs=2, base=child("DIGEST abc"), branch=child("DIGEST xyz"), extra=("--digest",))
    assert result.returncode == 1
    assert "outputs differ" in result.stderr


def test_missing_child_metric_marks_the_sample_failed(tmp_path: Path) -> None:
    result, _ = bench(tmp_path, pairs=1, base=child("no metric"), branch=child("no metric"), extra=("--metrics", "inner_s"))
    assert result.returncode == 1
    assert "did not print BENCH inner_s" in result.stderr


def test_summary_refuses_fewer_pairs_than_its_percentiles_need(tmp_path: Path) -> None:
    same = child("ok")
    result, samples = bench(tmp_path, pairs=3, base=same, branch=same)
    assert result.returncode == 0, result.stderr

    table = summarize(samples)
    assert table.returncode != 0
    assert "at least 10" in table.stderr


@pytest.mark.parametrize("reserved", ["wall_s", "peak_rss_mib"])
def test_child_metrics_cannot_overwrite_kit_columns(tmp_path: Path, reserved: str) -> None:
    result, _ = bench(tmp_path, pairs=1, base=child("x"), branch=child("x"), extra=("--metrics", reserved))
    assert result.returncode == 2
    assert "cannot reuse" in result.stderr


def test_docker_wrapper_is_valid_bash() -> None:
    assert subprocess.run(["bash", "-n", str(KIT / "docker_bench.sh")]).returncode == 0


def test_summary_names_a_failed_run_before_comparing_digests(tmp_path: Path) -> None:
    header = "pair,side,wall_s,cpu_s,peak_rss_mib,digest,exit\n"
    good_rows = [f"{pair},{side},0.1,0.1,10.0,abc,0\n" for pair in range(2, MIN_PAIRS_FOR_SUMMARY + 1) for side in ("base", "branch")]
    failed_pair = ["1,base,0.1,0.1,10.0,,1\n", "1,branch,0.1,0.1,10.0,abc,0\n"]
    samples = tmp_path / "samples.csv"
    samples.write_text(header + "".join(failed_pair + good_rows))

    table = summarize(samples)
    assert table.returncode != 0
    assert "exited 1" in table.stderr
