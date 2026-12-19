#!/usr/bin/env python3
"""Render the README charts (SVG, light and dark) from the measured results of the showcased PRs.

Every number comes from the PR's own benchmark description; docs/real-world-optimizations.md
gives the conditions. All ratios use the macOS arm64 numbers so the bars compare like with like.

Usage:
  python3 scripts/render_charts.py            # rewrite docs/assets/*.svg
  python3 scripts/render_charts.py --check    # exit 1 if any chart is out of date (tests)
"""

from __future__ import annotations

import argparse
import sys
from dataclasses import dataclass
from typing import Literal
from pathlib import Path
from xml.sax.saxutils import escape

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "docs" / "assets"

MERGED_OSS_PRS = 283
OSS_PROJECTS = 27


@dataclass(frozen=True)
class Result:
    project: str
    change: str
    metric: str
    kind: Literal["time", "memory"]
    before: float
    after: float
    unit: str
    pr_url: str

    @property
    def improvement_factor(self) -> float:
        return self.before / self.after

    @property
    def remaining_share(self) -> float:
        return self.after / self.before


RESULTS = [
    Result("datamapplot", "Cache compiled medoid kernels", "time, new process", "time", 2.71, 0.17, "s",
           "https://github.com/TutteInstitute/datamapplot/pull/233"),
    Result("fast_hdbscan", "Group tree rows by parent once", "time, 300k points", "time", 6.90, 0.53, "s",
           "https://github.com/TutteInstitute/fast_hdbscan/pull/108"),
    Result("clickhouse-connect", "Decode Map columns in Cython", "decode time, 200k rows", "time", 49.2, 18.3, "ms",
           "https://github.com/ClickHouse/clickhouse-connect/pull/1207"),
    Result("hdbscan", "DBCV without stacking matrices", "peak memory, 3 × 4,000 points", "memory", 2329, 922, "MiB",
           "https://github.com/scikit-learn-contrib/hdbscan/pull/762"),
    Result("hdbscan", "One typed loop for membership vectors", "time, 40k points", "time", 243, 130, "ms",
           "https://github.com/scikit-learn-contrib/hdbscan/pull/764"),
    Result("Bend", "Map.set in one walk of the trie", "time, 320k updates", "time", 1.29, 0.789, "s",
           "https://github.com/bendlang/bend/pull/2203"),
    Result("Mole", "Start Gatekeeper checks early", "time, mo slim --dry-run", "time", 18.15, 14.70, "s",
           "https://github.com/tw93/Mole/pull/2073"),
]

THEMES = {
    "light": {
        "surface": "#ffffff", "border": "#e4e7eb", "text": "#111418", "muted": "#626a73",
        "track": "#eef1f5", "series": "#257de0",
    },
    "dark": {
        "surface": "#0d1117", "border": "#262c36", "text": "#f0f3f6", "muted": "#9198a1",
        "track": "#1b222c", "series": "#338ced",
    },
}

FONT = "-apple-system, BlinkMacSystemFont, 'Segoe UI', Helvetica, Arial, sans-serif"
WIDTH = 880
MARGIN = 40
TRACK_HEIGHT = 10
ROW_HEIGHT = 58
HEADER_HEIGHT = 128
FOOTER_HEIGHT = 56
LABEL_WIDTH = 230
VALUE_COLUMN_WIDTH = 150
TRACK_LEFT = MARGIN + LABEL_WIDTH
TRACK_WIDTH = WIDTH - TRACK_LEFT - VALUE_COLUMN_WIDTH
SOURCE_NOTE = "Source: each PR's own benchmark, macOS arm64 medians"
REPO_NAME = "sebastianbreguel/agent-complexity-optimizer"


def text(x: float, y: float, content: str, *, size: int, fill: str, weight: int = 400, anchor: str = "start",
         letter_spacing: float = 0) -> str:
    spacing = f' letter-spacing="{letter_spacing}"' if letter_spacing else ""
    return (f'<text x="{x:.1f}" y="{y:.1f}" font-family="{FONT}" font-size="{size}" font-weight="{weight}" '
            f'fill="{fill}" text-anchor="{anchor}"{spacing}>{content}</text>')


def pill(x: float, y: float, width: float, fill: str) -> str:
    radius = TRACK_HEIGHT / 2
    return (f'<rect x="{x:.1f}" y="{y:.1f}" width="{max(width, TRACK_HEIGHT):.1f}" height="{TRACK_HEIGHT}" '
            f'rx="{radius}" fill="{fill}"/>')


def svg(height: int, theme: dict[str, str], title: str, body: list[str]) -> str:
    return "\n".join([
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{WIDTH}" height="{height}" viewBox="0 0 {WIDTH} {height}" '
        f'role="img" aria-label="{escape(title)}">',
        f"<title>{escape(title)}</title>",
        f'<rect x="0.5" y="0.5" width="{WIDTH - 1}" height="{height - 1}" rx="16" fill="{theme["surface"]}" '
        f'stroke="{theme["border"]}"/>',
        *body,
        "</svg>",
        "",
    ])


def eyebrow(theme: dict[str, str], label: str) -> str:
    return text(MARGIN, 46, escape(label.upper()), size=11, fill=theme["series"], weight=700, letter_spacing=1.4)


def header(theme: dict[str, str], label: str, title: str, subtitle: str) -> list[str]:
    return [
        eyebrow(theme, label),
        text(MARGIN, 78, escape(title), size=24, fill=theme["text"], weight=700),
        text(MARGIN, 102, escape(subtitle), size=14, fill=theme["muted"]),
    ]


def footer(theme: dict[str, str], height: int) -> list[str]:
    line_y = height - FOOTER_HEIGHT + 12
    return [
        f'<line x1="{MARGIN}" y1="{line_y}" x2="{WIDTH - MARGIN}" y2="{line_y}" stroke="{theme["border"]}"/>',
        text(MARGIN, height - 20, escape(SOURCE_NOTE), size=12, fill=theme["muted"]),
        text(WIDTH - MARGIN, height - 20, escape(REPO_NAME), size=12, fill=theme["muted"], anchor="end"),
    ]


def format_factor_number(factor: float) -> str:
    decimals = 2 if factor < 2 else 1
    return f"{factor:.{decimals}f}"


def emphasized_value(x: float, y: float, number: str, unit: str, theme: dict[str, str], *, size: int,
                     anchor: str = "start") -> str:
    return text(x, y, f'{escape(number)}<tspan fill="{theme["series"]}">{escape(unit)}</tspan>', size=size,
                fill=theme["text"], weight=700, anchor=anchor, letter_spacing=-0.5)


@dataclass(frozen=True)
class RankedRow:
    result: Result
    fill_share: float
    number: str
    unit: str
    caption: str


def ranked_rows(theme: dict[str, str], rows: list[RankedRow]) -> list[str]:
    body = []
    for index, row in enumerate(rows):
        result, fill_share, number, unit, caption = row.result, row.fill_share, row.number, row.unit, row.caption
        y = HEADER_HEIGHT + index * ROW_HEIGHT
        body.append(text(MARGIN, y + 20, escape(result.project), size=15, fill=theme["text"], weight=600))
        body.append(text(MARGIN, y + 39, escape(result.metric), size=12, fill=theme["muted"]))
        body.append(pill(TRACK_LEFT, y + 10, TRACK_WIDTH, theme["track"]))
        body.append(pill(TRACK_LEFT, y + 10, TRACK_WIDTH * fill_share, theme["series"]))
        body.append(emphasized_value(WIDTH - MARGIN, y + 24, number, unit, theme, size=26, anchor="end"))
        body.append(text(WIDTH - MARGIN, y + 42, escape(caption), size=12, fill=theme["muted"], anchor="end"))
    return body


def chart_height(row_count: int) -> int:
    return HEADER_HEIGHT + ROW_HEIGHT * row_count + FOOTER_HEIGHT


def best_time_result(results: list[Result]) -> Result:
    return max((result for result in results if result.kind == "time"), key=lambda result: result.improvement_factor)


def hero_chart(theme: dict[str, str]) -> str:
    best = best_time_result(RESULTS)
    height = 176
    stats = [
        (str(MERGED_OSS_PRS), "", "merged open-source pull requests"),
        (str(OSS_PROJECTS), "", "projects, from XGBoost to UMAP"),
        (format_factor_number(best.improvement_factor), "×", "best measured speedup"),
    ]
    stat_width = (WIDTH - 2 * MARGIN) / len(stats)
    body = [eyebrow(theme, "Agent complexity optimizer")]
    for index, (number, unit, label) in enumerate(stats):
        x = MARGIN + index * stat_width
        if index:
            body.append(f'<line x1="{x - 24:.1f}" y1="76" x2="{x - 24:.1f}" y2="140" stroke="{theme["border"]}"/>')
        body.append(emphasized_value(x, 116, number, unit, theme, size=48))
        body.append(text(x, 142, escape(label), size=14, fill=theme["muted"]))
    return svg(height, theme, f"{MERGED_OSS_PRS} merged PRs across {OSS_PROJECTS} projects", body)


def speedup_chart(theme: dict[str, str]) -> str:
    ranked = sorted(RESULTS, key=lambda result: result.improvement_factor, reverse=True)
    largest = ranked[0].improvement_factor
    rows = [
        RankedRow(result=result, fill_share=result.improvement_factor / largest,
                  number=format_factor_number(result.improvement_factor), unit="×",
                  caption="less memory" if result.kind == "memory" else "faster")
        for result in ranked
    ]
    height = chart_height(len(rows))
    body = [
        *header(theme, "Real-world results", "Merged fixes, measured before and after",
                "Before ÷ after on each project's own benchmark. Bars are scaled to the largest gain."),
        *ranked_rows(theme, rows),
        *footer(theme, height),
    ]
    return svg(height, theme, "Improvement factor per optimization", body)


def before_after_chart(theme: dict[str, str]) -> str:
    ranked = sorted(RESULTS, key=lambda result: result.remaining_share)
    rows = [
        RankedRow(result=result, fill_share=result.remaining_share, number=f"−{1 - result.remaining_share:.0%}",
                  unit="", caption=f"less {result.kind}")
        for result in ranked
    ]
    height = chart_height(len(rows))
    body = [
        *header(theme, "Before vs after", "How much each change cut its cost",
                "The track is the cost before the PR. The blue fill is what is left after it."),
        *ranked_rows(theme, rows),
        *footer(theme, height),
    ]
    return svg(height, theme, "How much each optimization cut its cost", body)


CHARTS = {"hero": hero_chart, "speedups": speedup_chart, "before-after": before_after_chart}


def rendered() -> dict[Path, str]:
    return {
        ASSETS / f"{name}-{mode}.svg": render(theme)
        for name, render in CHARTS.items()
        for mode, theme in THEMES.items()
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Render the README charts.")
    parser.add_argument("--check", action="store_true", help="exit 1 if a chart is out of date")
    args = parser.parse_args()
    stale = []
    for path, content in rendered().items():
        if args.check:
            if not path.exists() or path.read_text() != content:
                stale.append(path.relative_to(ROOT))
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content)
            print(f"  [rendered] {path.relative_to(ROOT)}")
    if stale:
        print("Out of date, run python3 scripts/render_charts.py:", *stale, sep="\n  ", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
