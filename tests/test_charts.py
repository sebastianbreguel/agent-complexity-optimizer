"""README charts stay in sync with their data and with the results table."""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

import render_charts

ROOT = Path(__file__).resolve().parent.parent
PR_LINK = re.compile(r"https://github\.com/[\w.-]+/[\w.-]+/pull/\d+")


def readme_table_pr_urls() -> set[str]:
    readme = (ROOT / "README.md").read_text()
    section = readme.split("## Real-world optimizations", 1)[1].split("\n## ", 1)[0]
    return set(PR_LINK.findall(section))


def test_charts_are_up_to_date() -> None:
    result = subprocess.run([sys.executable, str(ROOT / "scripts" / "render_charts.py"), "--check"],
                            capture_output=True, text=True)
    assert result.returncode == 0, result.stderr


def test_charts_and_readme_table_cite_the_same_prs() -> None:
    assert {r.pr_url for r in render_charts.RESULTS} == readme_table_pr_urls()


def test_every_chart_is_embedded_in_light_and_dark() -> None:
    pages = (ROOT / "README.md").read_text() + (ROOT / "docs" / "real-world-optimizations.md").read_text()
    for name in render_charts.CHARTS:
        assert f"assets/{name}-light.svg" in pages and f"assets/{name}-dark.svg" in pages, name


def result_for(pr_url: str) -> render_charts.Result:
    return next(result for result in render_charts.RESULTS if result.pr_url == pr_url)


def test_headline_factors() -> None:
    assert round(result_for("https://github.com/TutteInstitute/fast_hdbscan/pull/108").improvement_factor, 1) == 13.0
    assert round(result_for("https://github.com/TutteInstitute/datamapplot/pull/233").improvement_factor, 1) == 15.9
    assert round(result_for("https://github.com/scikit-learn-contrib/hdbscan/pull/764").improvement_factor, 2) == 1.87


def test_hero_best_speedup_comes_from_a_time_result() -> None:
    best = max(render_charts.RESULTS, key=lambda result: result.improvement_factor)
    assert best.kind == "time"
