"""The linter must not have the bug it reports: scan time grows with the size of a file, not with its square."""

import time

import pytest

from complexity_scanner.scanners import scan_source

LINES = 400
GROWTH = 4  # linear code takes about 4 times longer on a file 4 times longer; quadratic code, up to 16


def scan_seconds(suffix: str, header: str, line: str, lines: int) -> float:
    text = header + "".join(line.replace("#", str(number)) for number in range(lines))
    timings = []
    for _ in range(3):
        started = time.process_time()
        scan_source(f"sample{suffix}", suffix, text, text.splitlines())
        timings.append(time.process_time() - started)
    return min(timings)


@pytest.mark.parametrize(
    ("suffix", "header", "line"),
    [
        pytest.param(".ts", "for (const row of rows) {\n", "  const share# = row.v / Math.max(...xs);\n", id="typescript-loop"),
        pytest.param(".ts", "function f(n) {\n", "  const x# = f(n - 1) + f(n - 2);\n", id="typescript-recursion"),
        pytest.param(".rb", "rows.each do |row|\n", "  share# = row.v / xs.max\n", id="ruby-loop"),
        pytest.param(".py", "for row in rows:\n", "    share# = row.v / max(xs)\n    total# = sum(xs)\n", id="python-loop"),
    ],
)
def test_a_long_body_scans_in_linear_time(suffix: str, header: str, line: str) -> None:
    ratio = scan_seconds(suffix, header, line, LINES * GROWTH) / scan_seconds(suffix, header, line, LINES)
    assert ratio < GROWTH * 1.5
