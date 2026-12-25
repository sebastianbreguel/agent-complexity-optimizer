"""Syntax tests for the array, sparse-matrix and numba rules. PythonVisitor decides when each one applies."""

import ast
from collections.abc import Iterator

from .naming import is_constant_name

ARRAY_MODULES = {"np", "numpy", "cp", "cupy", "jnp", "torch", "mx", "xp"}
MASK_CALLS = {"sum", "where", "flatnonzero", "nonzero", "argwhere", "count_nonzero", "any", "all", "mean"}
MASK_METHODS = {"sum", "any", "all", "nonzero", "mean", "astype"}
SET_CALLS = {"isin", "in1d", "intersect1d", "setdiff1d"}
AGGREGATES = {"sum", "min", "max", "mean", "prod", "nansum", "fsum"}
FULL_SORT_CALLS = {"argsort", "sorted", "sort"}
SPARSE_CONVERSIONS = {"tocsr", "tocsc", "tocoo", "tolil", "todok", "todense", "toarray"}
SPARSE_ROW_ATTRIBUTES = {"indices", "indptr"}
SCALAR_SYNC_METHODS = {"item", "cpu"}
STACKING_CALLS = {"dstack", "vstack", "hstack", "column_stack", "stack"}
STACK_REDUCERS = {"max", "min", "sum"}
JIT_NAMES = {"njit", "jit"}
MEMOIZERS = {"cache", "lru_cache", "cached_property"}


def names_in(node: ast.AST | None) -> set[str]:
    return {child.id for child in ast.walk(node) if isinstance(child, ast.Name)} if node is not None else set()


def called_name(node: ast.AST) -> str:
    func = node.func if isinstance(node, ast.Call) else node
    return func.id if isinstance(func, ast.Name) else func.attr if isinstance(func, ast.Attribute) else ""


def is_array_module_call(node: ast.Call, names: set[str]) -> bool:
    func = node.func
    return isinstance(func, ast.Attribute) and func.attr in names and isinstance(func.value, ast.Name) and func.value.id in ARRAY_MODULES


def mask_comparisons(node: ast.AST) -> Iterator[ast.Compare]:
    """The `==` comparisons a mask is made of: `(a == x) & (b > 1)` -> `a == x`."""
    if isinstance(node, ast.Compare):
        if len(node.ops) == 1 and isinstance(node.ops[0], ast.Eq):
            yield node
    elif isinstance(node, ast.BinOp) and isinstance(node.op, (ast.BitAnd, ast.BitOr)):
        yield from mask_comparisons(node.left)
        yield from mask_comparisons(node.right)
    elif isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Invert):
        yield from mask_comparisons(node.operand)
    elif isinstance(node, ast.Tuple):
        for element in node.elts:
            yield from mask_comparisons(element)


def compares_array_with_key(node: ast.AST, keys: set[str]) -> bool:
    """One side changes with the loop, the other is the same collection every time: `tree["parent"] == cluster`.

    An UPPER_CASE name is a constant, so `state[rows] == DONE` filters this iteration's data."""
    for comparison in mask_comparisons(node):
        left, right = comparison.left, comparison.comparators[0]
        for array, key in ((left, right), (right, left)):
            shared = names_in(array)
            if names_in(key) & keys and shared and not shared & keys and not all(map(is_constant_name, shared)):
                return True
    return False


def looks_up_parameter(node: ast.AST, parameters: set[str]) -> bool:
    """`tree.parent == node` in a recursive function: `node` is the parameter that changes on each call."""
    for comparison in mask_comparisons(node):
        left, right = comparison.left, comparison.comparators[0]
        for array, key in ((left, right), (right, left)):
            if isinstance(key, ast.Name) and key.id in parameters and isinstance(array, (ast.Attribute, ast.Subscript)):
                return True
    return False


def mask_operand(node: ast.Call) -> ast.AST | None:
    """The mask in `np.sum(labels == i)`, `(labels == i).sum()` or `np.where(labels == i)`."""
    if is_array_module_call(node, MASK_CALLS) and node.args:
        return node.args[0]
    if isinstance(node.func, ast.Attribute) and node.func.attr in MASK_METHODS:
        return node.func.value
    return None


def open_ended_slice_bound(node: ast.AST) -> ast.AST | None:
    """`xs[:i]` -> i, `xs[i:]` -> i; None for windows (`xs[i:i + k]`) and anything else."""
    if not (isinstance(node, ast.Subscript) and isinstance(node.slice, ast.Slice)) or node.slice.step is not None:
        return None
    lower, upper = node.slice.lower, node.slice.upper
    return (lower or upper) if (lower is None) != (upper is None) else None


def is_negative(node: ast.AST) -> bool:
    return isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub)


def keeps_top_k(index: ast.AST) -> bool:
    """`[0]`, `[-1]`, `[:k]`, `[-k:]`, `[:, :k]`; not `[1:]`, `[:-k]` or `[:n // 2]`, which keep most of the array."""
    if isinstance(index, ast.Tuple):
        return bool(index.elts) and keeps_top_k(index.elts[-1])
    if isinstance(index, ast.Slice):
        if index.step is not None or (index.lower is None) == (index.upper is None):
            return False
        bound = index.lower or index.upper
        if any(isinstance(n, (ast.Div, ast.FloorDiv)) or called_name(n) == "len" for n in ast.walk(bound)):
            return False
        return is_negative(bound) == (index.lower is not None)
    value = index.operand if is_negative(index) else index
    return isinstance(value, ast.Constant) and value.value == (1 if is_negative(index) else 0)


def is_reversal(node: ast.AST) -> bool:
    return isinstance(node, ast.Subscript) and isinstance(node.slice, ast.Slice) and node.slice.step is not None and is_negative(node.slice.step)


def sorts_everything(node: ast.AST) -> bool:
    if is_reversal(node):  # `np.argsort(x)[::-1][:k]`
        node = node.value
    if not isinstance(node, ast.Call):
        return False
    if isinstance(node.func, ast.Name):
        return node.func.id == "sorted"
    return called_name(node) == "argsort" or is_array_module_call(node, FULL_SORT_CALLS)


def stacks_to_reduce(node: ast.Call) -> bool:
    """`np.dstack([a, b]).max(axis=-1)` or `np.max(np.stack([a, b]), axis=0)`, over arrays written out one by one."""
    if called_name(node) not in STACK_REDUCERS or not any(kw.arg == "axis" for kw in node.keywords):
        return False
    stacked = node.args[0] if is_array_module_call(node, STACK_REDUCERS) and node.args else getattr(node.func, "value", None)
    return (
        isinstance(stacked, ast.Call)
        and is_array_module_call(stacked, STACKING_CALLS)
        and bool(stacked.args)
        and isinstance(stacked.args[0], (ast.List, ast.Tuple))
        and not any(isinstance(element, ast.Starred) for element in stacked.args[0].elts)
    )


def numba_compilers(tree: ast.AST) -> set[str]:
    """How this file spells numba's compilers: `njit`, `numba.njit`, `nb.jit`. Empty when numba isn't imported."""
    spellings = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            spellings |= {f"{a.asname or a.name}.{jit}" for a in node.names if a.name == "numba" for jit in JIT_NAMES}
        elif isinstance(node, ast.ImportFrom) and node.module == "numba":
            spellings |= {a.asname or a.name for a in node.names if a.name in JIT_NAMES}
    return spellings


def is_compiler(node: ast.AST, compilers: set[str]) -> bool:
    """`numba.njit` or `numba.njit(...)`, as a decorator or a call."""
    func = node.func if isinstance(node, ast.Call) else node
    return bool(compilers) and isinstance(func, (ast.Name, ast.Attribute)) and ast.unparse(func) in compilers


def compiles_without_cache(node: ast.AST) -> bool:
    """No cache argument at all; `cache=False`, `cache=FLAG` and `**options` are decisions someone made."""
    return not (isinstance(node, ast.Call) and any(kw.arg in ("cache", None) for kw in node.keywords))
