"""Per-language scanners: the stdlib AST for Python and Cython, shell loops, regex heuristics for the rest."""

import ast
import warnings

from ..findings import MODULE_SCOPE, Finding
from .cython_source import parse_cython
from .python_ast import scan_python_tree
from .shell import scan_shell
from .text_heuristics import scan_text

SHELL_SUFFIXES = {".sh", ".bash"}
CYTHON_SUFFIXES = {".pyx", ".pxi"}
AST_SUFFIXES = {".py", *CYTHON_SUFFIXES}
READ_AS = {".mts": ".ts", ".cts": ".ts", ".rake": ".rb"}  # the same language under another suffix


def scan_source(path: str, suffix: str, text: str, lines: list[str]) -> list[Finding]:
    suffix = READ_AS.get(suffix, suffix)
    if suffix in SHELL_SUFFIXES:
        return scan_shell(path, lines)
    if suffix not in AST_SUFFIXES:
        return scan_text(path, suffix, lines)
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", SyntaxWarning)  # the scanned code's own warnings (`"\s"`) are not findings
            tree = parse_cython(text) if suffix in CYTHON_SUFFIXES else ast.parse(text)
        return scan_python_tree(path, tree)
    except (SyntaxError, ValueError, RecursionError) as exc:
        # Python 2 files, templates, NUL bytes, or expressions too deep for the recursive visitor
        # still get textual leads instead of aborting the whole scan.
        line = getattr(exc, "lineno", None) or 1
        return [Finding(path, line, MODULE_SCOPE, "parse-error", 1, "high"), *scan_text(path, suffix, lines)]
