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
    Result("datamapplot", "Cache compiled medoid kernels", "time, new process", 2.71, 0.17, "s",
           "https://github.com/TutteInstitute/datamapplot/pull/233"),
    Result("fast_hdbscan", "Group tree rows by parent once", "time, 300k points", 6.90, 0.53, "s",
           "https://github.com/TutteInstitute/fast_hdbscan/pull/108"),
    Result("clickhouse-connect", "Decode Map columns in Cython", "decode time, 200k rows", 49.2, 18.3, "ms",
           "https://github.com/ClickHouse/clickhouse-connect/pull/1207"),
    Result("hdbscan", "DBCV without stacking matrices", "peak memory, 3 × 4,000 points", 2329, 922, "MiB",
           "https://github.com/scikit-learn-contrib/hdbscan/pull/762"),
    Result("hdbscan", "One typed loop for membership vectors", "time, 20k points", 120, 64, "ms",
           "https://github.com/scikit-learn-contrib/hdbscan/pull/764"),
    Result("Bend", "Map.set in one walk of the trie", "time, 320k updates", 1.29, 0.789, "s",
           "https://github.com/bendlang/bend/pull/2203"),
    Result("Mole", "Start Gatekeeper checks early", "time, mo slim --dry-run", 18.15, 14.70, "s",
           "https://github.com/tw93/Mole/pull/2073"),
]

THEMES = {
    "light": {
        "surface": "#ffffff", "text": "#191919", "muted": "#666666", "grid": "#e6e6e6",
        "series": "#257de0", "context": "#b4b4b4", "accent_soft": "#cce3fd",
    },
    "dark": {
        "surface": "#0d1117", "text": "#efefef", "muted": "#9c9c9c", "grid": "#262c36",
        "series": "#338ced", "context": "#6e7681", "accent_soft": "#0e3d7e",
    },
}

FONT = "-apple-system, BlinkMacSystemFont, 'Segoe UI', Helvetica, Arial, sans-serif"
WIDTH = 880
BAR_HEIGHT = 22
BAR_RADIUS = 4
ROW_HEIGHT = 56


def text(x: float, y: float, content: str, *, size: int, fill: str, weight: int = 400, anchor: str = "start") -> str:
    return (f'<text x="{x:.1f}" y="{y:.1f}" font-family="{FONT}" font-size="{size}" font-weight="{weight}" '
            f'fill="{fill}" text-anchor="{anchor}">{escape(content)}</text>')


def bar(x: float, y: float, width: float, fill: str) -> str:
    """A horizontal bar square at the baseline and rounded at its data end."""
    width = max(width, BAR_RADIUS)
    r = BAR_RADIUS
    h = BAR_HEIGHT
    return (f'<path d="M{x:.1f},{y:.1f} h{width - r:.1f} a{r},{r} 0 0 1 {r},{r} v{h - 2 * r} '
            f'a{r},{r} 0 0 1 -{r},{r} h-{width - r:.1f} z" fill="{fill}"/>')


def svg(height: int, theme: dict[str, str], title: str, body: list[str]) -> str:
    return "\n".join([
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{WIDTH}" height="{height}" viewBox="0 0 {WIDTH} {height}" '
        f'role="img" aria-label="{escape(title)}">',
        f"<title>{escape(title)}</title>",
        f'<rect width="{WIDTH}" height="{height}" rx="12" fill="{theme["surface"]}"/>',
        *body,
        "</svg>",
        "",
    ])


def format_factor(factor: float) -> str:
    return f"{factor:.1f}×"


def hero_chart(theme: dict[str, str]) -> str:
    best = max(RESULTS, key=lambda r: r.improvement_factor)
    height = 200
    tiles = [
        (str(MERGED_OSS_PRS), "merged open-source pull requests", 56),
        (str(OSS_PROJECTS), "projects, from XGBoost to UMAP", 36),
        (format_factor(best.improvement_factor), "best measured speedup", 36),
    ]
    body = [
        text(40, 48, "Find bottlenecks. Prove they matter. Verify the fix.", size=20, fill=theme["text"], weight=600),
    ]
    tile_width = (WIDTH - 80) / len(tiles)
    for index, (value, label, size) in enumerate(tiles):
        x = 40 + index * tile_width
        body.append(f'<rect x="{x:.1f}" y="76" width="4" height="88" rx="2" fill="{theme["series"]}"/>')
        body.append(text(x + 20, 136, value, size=size, fill=theme["text"], weight=700))
        body.append(text(x + 20, 162, label, size=13, fill=theme["muted"]))
    return svg(height, theme, f"{MERGED_OSS_PRS} merged PRs across {OSS_PROJECTS} projects", body)


def speedup_chart(theme: dict[str, str]) -> str:
    ranked = sorted(RESULTS, key=lambda r: r.improvement_factor, reverse=True)
    label_width = 300
    plot_left = 40 + label_width
    plot_width = WIDTH - plot_left - 140
    top = 92
    height = top + ROW_HEIGHT * len(ranked) + 44
    largest = ranked[0].improvement_factor
    body = [
        text(40, 44, "How much better each change made its benchmark", size=20, fill=theme["text"], weight=600),
        text(40, 68, "Before ÷ after on the PR's own benchmark, macOS arm64. Each row names what was measured.",
             size=13, fill=theme["muted"]),
        f'<line x1="{plot_left}" y1="{top - 8}" x2="{plot_left}" y2="{top + ROW_HEIGHT * len(ranked) - 12}" '
        f'stroke="{theme["grid"]}" stroke-width="1"/>',
    ]
    for index, result in enumerate(ranked):
        y = top + index * ROW_HEIGHT
        factor = result.improvement_factor
        width = plot_width * (factor / largest)
        verb = "less memory" if "memory" in result.metric else "faster"
        body.append(text(40, y + 10, result.project, size=15, fill=theme["text"], weight=600))
        body.append(text(40, y + 30, result.metric, size=12, fill=theme["muted"]))
        body.append(bar(plot_left, y, width, theme["series"]))
        body.append(text(plot_left + width + 10, y + 16, f"{format_factor(factor)} {verb}", size=15,
                         fill=theme["text"], weight=700))
    body.append(text(40, height - 18, "Conditions and links: docs/real-world-optimizations.md", size=12,
                     fill=theme["muted"]))
    return svg(height, theme, "Improvement factor per optimization", body)


def before_after_chart(theme: dict[str, str]) -> str:
    ranked = sorted(RESULTS, key=lambda r: r.remaining_share)
    label_width = 300
    plot_left = 40 + label_width
    plot_width = WIDTH - plot_left - 90
    top = 116
    row = 64
    height = top + row * len(ranked) + 40
    body = [
        text(40, 44, "What is left of the original cost", size=20, fill=theme["text"], weight=600),
        text(40, 68, "Gray: before the PR (100%). Blue: after the PR, as a share of before.", size=13,
             fill=theme["muted"]),
        f'<rect x="40" y="84" width="12" height="12" rx="2" fill="{theme["context"]}"/>',
        text(58, 95, "Before", size=12, fill=theme["text"]),
        f'<rect x="120" y="84" width="12" height="12" rx="2" fill="{theme["series"]}"/>',
        text(138, 95, "After", size=12, fill=theme["text"]),
    ]
    for index, result in enumerate(ranked):
        y = top + index * row
        share = result.remaining_share
        body.append(text(40, y + 14, result.project, size=15, fill=theme["text"], weight=600))
        body.append(text(40, y + 34, result.change, size=12, fill=theme["muted"]))
        body.append(bar(plot_left, y, plot_width, theme["context"]))
        body.append(bar(plot_left, y + BAR_HEIGHT + 2, plot_width * share, theme["series"]))
        body.append(text(plot_left + plot_width + 10, y + BAR_HEIGHT + 18, f"−{1 - share:.0%}", size=15,
                         fill=theme["text"], weight=700))
    return svg(height, theme, "Share of the original cost left after each optimization", body)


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
