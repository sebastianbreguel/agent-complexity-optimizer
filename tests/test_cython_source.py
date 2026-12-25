"""Cython is rewritten to parseable Python with the same line numbers, so findings point at the real line."""

import ast
import time

import pytest
from complexity_scanner.scanners.cython_source import parse_cython

SOURCE = """\
cimport numpy as np

cdef extern from "math.h":
    double sqrt(double x,
                double y)

cpdef np.ndarray[np.double_t, ndim=1] scale(np.ndarray[np.double_t, ndim=1] values, double factor=2.0):
    cdef np.intp_t i
    cdef double *raw = <double *> values.data
    for i from 0 <= i < values.shape[0]:
        raw[i] = <double> raw[i] * factor
    return values
"""


def test_functions_and_loops_keep_their_lines() -> None:
    tree = parse_cython(SOURCE)
    lines = {type(node).__name__: node.lineno for node in ast.walk(tree) if isinstance(node, (ast.FunctionDef, ast.For, ast.Return))}
    assert lines == {"FunctionDef": 7, "For": 10, "Return": 12}


def test_unparseable_lines_are_dropped_not_the_file() -> None:
    tree = parse_cython("def before():\n    return 1\n\n?? not cython ??\n\ndef after():\n    return 2\n")
    assert [node.name for node in tree.body if isinstance(node, ast.FunctionDef)] == ["before", "after"]


def test_hopeless_files_still_raise() -> None:
    with pytest.raises(SyntaxError):
        parse_cython("?? nope\n" * 200)


def test_two_comparisons_are_not_a_cast() -> None:
    tree = parse_cython("def f(int n, double eps):\n    while n < 3 and eps > 0:\n        n += 1\n    return <double> n\n")
    assert any(isinstance(node, ast.While) for node in ast.walk(tree))


def test_ctypedef_blocks_dont_hide_the_functions_after_them() -> None:
    tree = parse_cython("ctypedef fused real:\n    float\n    double\n\nctypedef struct Point:\n    double x\n\ndef scale(real x):\n    return x\n")
    assert [node.name for node in ast.walk(tree) if isinstance(node, ast.FunctionDef)] == ["scale"]


@pytest.mark.parametrize("repeated", ["except ", "-> int ", "noexcept ", "except + ", "except anogil "])
def test_corrupt_headers_dont_hang(repeated: str) -> None:
    started = time.perf_counter()
    parse_cython(f"cdef int f(int a) {repeated * 300};\n")
    assert time.perf_counter() - started < 2
