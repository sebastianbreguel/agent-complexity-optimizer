"""Syntax tests for the array, sparse-matrix and numba rules. PythonVisitor decides when each one applies."""

import ast
from collections.abc import Iterator

from .naming import is_constant_name

ARRAY_MODULES = {"np", "numpy", "cp", "cupy", "jnp", "torch", "mx", "xp"}
MASK_CALLS = {"sum", "where", "flatnonzero", "nonzero", "argwhere", "count_nonzero", "any", "all", "mean"}
MASK_METHODS = {"sum", "any", "all", "nonzero", "mean", "astype"}
SET_CALLS = {"isin", "in1d", "intersect1d", "setdiff1d"}
AGGREGATES = {"sum", "min", "max", "mean", "prod", "nansum", "fsum"}
SPARSE_CONVERSIONS = {"tocsr", "tocsc", "tocoo", "tolil", "todok", "todense", "toarray"}
SPARSE_ROW_ATTRIBUTES = {"indices", "indptr"}
SCALAR_SYNC_METHODS = {"item", "cpu"}
# The axis that runs across the stacked arrays; `np.stack` takes its own as an argument.
STACKED_AXES = {"vstack": {"0"}, "column_stack": {"1", "-1"}, "dstack": {"2", "-1"}}
STACK_REDUCERS = {"max", "min", "sum"}
JIT_NAMES = {"njit", "jit"}


def names_in(node: ast.AST | None) -> set[str]:
    return {child.id for child in ast.walk(node) if isinstance(child, ast.Name)} if node is not None else set()


def call_name(func: ast.AST) -> str:
    if isinstance(func, ast.Name):
        return func.id
    if isinstance(func, ast.Attribute):
        return func.attr
    return ""


def called_name(node: ast.AST) -> str:
    """Name behind a call or a bare reference: `@cache` and `@cache()` are both "cache"."""
    return call_name(node.func if isinstance(node, ast.Call) else node)


def is_array_module_call(node: ast.AST) -> bool:
    """Any function of an array module: `np.zeros(n)`, `np.max(xs)`."""
    func = node.func if isinstance(node, ast.Call) else None
    return isinstance(func, ast.Attribute) and isinstance(func.value, ast.Name) and func.value.id in ARRAY_MODULES


def calls_array_function(node: ast.Call, names: set[str]) -> bool:
    return call_name(node.func) in names and is_array_module_call(node)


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


def tests_equality(node: ast.Call, mask: ast.AST) -> bool:
    """`np.all(row == target)` asks whether two arrays are equal; `np.all(points == row, axis=1)` or `.all(1)` searches the array."""
    return called_name(node) == "all" and isinstance(mask, ast.Compare) and not axis_of(node, "")


def mask_operand(node: ast.Call) -> ast.AST | None:
    """The mask in `np.sum(labels == i)`, `(labels == i).sum()` or `np.where(labels == i)`."""
    if calls_array_function(node, MASK_CALLS) and node.args:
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
    if not isinstance(index, ast.Slice):
        return ast.unparse(index) in ("0", "-1")
    if index.step is not None:
        return False
    if index.lower is None and index.upper is not None:
        return not is_negative(index.upper) and not is_share_of_length(index.upper)
    if index.upper is None and index.lower is not None:
        return is_negative(index.lower) and not is_share_of_length(index.lower)
    return False


def is_share_of_length(bound: ast.AST) -> bool:
    """`n // 2` or `len(xs) - 1`: grows with the array, unlike a top-k."""
    return any(isinstance(node, (ast.Div, ast.FloorDiv)) or called_name(node) == "len" for node in ast.walk(bound))


def is_reversal(node: ast.AST) -> bool:
    return isinstance(node, ast.Subscript) and isinstance(node.slice, ast.Slice) and node.slice.step is not None and is_negative(node.slice.step)


def sorts_everything(node: ast.AST) -> bool:
    if is_reversal(node):  # `np.argsort(x)[::-1][:k]`
        node = node.value
    if not isinstance(node, ast.Call):
        return False
    if isinstance(node.func, ast.Name):
        return node.func.id == "sorted"
    return called_name(node) == "argsort" or calls_array_function(node, {"sort"})


def axis_of(node: ast.Call, default: str) -> str:
    """The axis of `np.all(x, 1)`, `x.all(1)` or `x.all(axis=1)`; torch spells it `dim`."""
    positional = node.args[1:2] if is_array_module_call(node) else node.args[:1]
    named = [keyword.value for keyword in node.keywords if keyword.arg in ("axis", "dim")]
    return next(map(ast.unparse, named + positional), default)


def stacks_to_reduce(node: ast.Call) -> bool:
    """`np.dstack([a, b]).max(axis=-1)` or `np.max(np.stack([a, b]), axis=0)`, over arrays written out one by one."""
    axis = axis_of(node, "")
    if called_name(node) not in STACK_REDUCERS or not axis:
        return False
    stacked = node.args[0] if calls_array_function(node, STACK_REDUCERS) and node.args else getattr(node.func, "value", None)
    if not isinstance(stacked, ast.Call) or not calls_array_function(stacked, {"stack", *STACKED_AXES}) or not stacked.args:
        return False
    if axis not in STACKED_AXES.get(called_name(stacked), {axis_of(stacked, "0")}):
        return False  # reduces along the arrays, not across them
    if ast.unparse(stacked.func).startswith("torch.") and called_name(node) != "sum":
        return False  # torch's max and min also return the index, which `torch.maximum` can't
    arrays = stacked.args[0]
    return isinstance(arrays, (ast.List, ast.Tuple)) and not any(isinstance(element, ast.Starred) for element in arrays.elts)


def numba_compilers(nodes: list[ast.AST]) -> set[str]:
    """How this file spells numba's compilers: `njit`, `numba.njit`, `nb.jit`. Empty when numba isn't imported."""
    spellings = set()
    for node in nodes:
        if isinstance(node, ast.Import):
            spellings |= {f"{a.asname or a.name}.{jit}" for a in node.names if a.name == "numba" for jit in JIT_NAMES}
        elif isinstance(node, ast.ImportFrom) and node.module == "numba":
            spellings |= {a.asname or a.name for a in node.names if a.name in JIT_NAMES}
    return spellings


def is_compiler(node: ast.AST, compilers: set[str]) -> bool:
    """`numba.njit` or `numba.njit(...)`, as a decorator or a call."""
    func = node.func if isinstance(node, ast.Call) else node
    return bool(compilers) and isinstance(func, (ast.Name, ast.Attribute)) and ast.unparse(func) in compilers


def takes_function(node: ast.Call) -> bool:
    """`njit(kernel)`; not `njit()` or `njit("f8(f8)")`, whose argument is a signature."""
    return bool(node.args) and not isinstance(node.args[0], ast.Constant)


def compiles_function(node: ast.Call, compilers: set[str]) -> bool:
    """`numba.njit(kernel)` or `numba.njit(cache=True)(kernel)`; `numba.njit(cache=True)` alone compiles nothing yet."""
    configured = isinstance(node.func, ast.Call) and not takes_function(node.func)
    return takes_function(node) and is_compiler(node.func if configured else node, compilers)


def compiles_without_cache(node: ast.AST) -> bool:
    """No cache argument at all; `cache=False`, `cache=FLAG` and `**options` are decisions someone made."""
    return not (isinstance(node, ast.Call) and any(kw.arg in ("cache", None) for kw in node.keywords))
