"""Cython is rewritten to parseable Python with the same line numbers, so findings point at the real line."""

import ast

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
