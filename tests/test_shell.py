import time

from complexity_scanner.findings import MODULE_SCOPE
from complexity_scanner.scanners.shell import scan_shell


def test_a_one_line_function_ends_on_its_line() -> None:
    script = ['log() { echo "$1"; }', "while read -r path; do", '  name=$(basename "$path")', "done < list"]
    assert [(finding.line, finding.function) for finding in scan_shell("a.sh", script)] == [(3, MODULE_SCOPE)]


def test_a_long_quoted_list_doesnt_hang() -> None:
    started = time.perf_counter()
    scan_shell("a.sh", [f'for x in "{"$(a)" * 300}*"; do'])
    assert time.perf_counter() - started < 2
