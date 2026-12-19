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


def test_every_chart_has_a_light_and_dark_version_in_the_readme() -> None:
    readme = (ROOT / "README.md").read_text()
    for name in ("hero", "speedups"):
        assert f"docs/assets/{name}-light.svg" in readme and f"docs/assets/{name}-dark.svg" in readme


def test_improvement_factors_match_the_readme_headlines() -> None:
    factors = {r.pr_url.rsplit("/", 3)[-3]: round(r.improvement_factor, 1) for r in render_charts.RESULTS}
    assert factors["fast_hdbscan"] == 13.0
    assert factors["datamapplot"] == 15.9
