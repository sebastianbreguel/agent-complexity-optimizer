"""The linter must not have the bug it reports: scan time grows with the size of a file, not with its square."""

import time

import pytest

from complexity_scanner.scanners import scan_source

COPIES = 400
GROWTH = 4  # linear code takes about 4 times longer on a file 4 times longer; quadratic code, up to 16
NOISE_MARGIN = 1.5


def scan_seconds(*, suffix: str, header: str, template: str, copies: int) -> float:
    text = header + "".join(template.replace("#", str(number)) for number in range(copies))
    timings = []
    for _ in range(3):
        started = time.process_time()
        scan_source(f"sample{suffix}", suffix, text, text.splitlines())
        timings.append(time.process_time() - started)
    return min(timings)


@pytest.mark.parametrize(
    ("suffix", "header", "template"),
    [
        pytest.param(".ts", "for (const row of rows) {\n", "  const share# = row.v / Math.max(...xs);\n", id="typescript-loop"),
        pytest.param(".ts", "function f(n) {\n", "  const x# = f(n - 1) + f(n - 2);\n", id="typescript-recursion"),
        pytest.param(".js", "", "a.filter(b);", id="javascript-one-line"),
        pytest.param(".rb", "rows.each do |row|\n", "  share# = row.v / xs.max\n", id="ruby-loop"),
        pytest.param(".py", "for row in rows:\n", "    share# = row.v / max(xs)\n    total# = sum(xs)\n", id="python-loop"),
        pytest.param(".py", "for row in rows:\n", "    row.v# = row.w / max(r.w for r in rows)\n", id="python-element-fields"),
        pytest.param(".py", "out = np.zeros(n)\nfor i in range(n):\n", "    out[i] = v[i] * #\n", id="python-array-loop"),
    ],
)
def test_scan_time_is_linear(suffix: str, header: str, template: str) -> None:
    short = scan_seconds(suffix=suffix, header=header, template=template, copies=COPIES)
    long = scan_seconds(suffix=suffix, header=header, template=template, copies=COPIES * GROWTH)
    assert long / short < GROWTH * NOISE_MARGIN
