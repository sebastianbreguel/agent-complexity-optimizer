"""Finds Python loops that fill a NumPy array one element at a time, where one array operation does the whole loop."""

import ast
from collections.abc import Callable

from .array_patterns import ARRAY_MODULES, call_name, called_name, names_in

# Decorators that turn the loop into machine code, where it is the right way to write it.
COMPILING_DECORATORS = {"njit", "jit", "vectorize", "guvectorize", "stencil", "cfunc", "ccall", "boundscheck", "script", "kernel"}
ELEMENT_FUNCTIONS = {"abs", "bool", "float", "int", "len", "max", "min", "round", "range", "enumerate", "zip"}
SIMPLE_STATEMENTS = (ast.Assign, ast.AugAssign, ast.If, ast.For, ast.Continue)


def is_compiled(function: ast.FunctionDef | ast.AsyncFunctionDef) -> bool:
    return any(called_name(decorator) in COMPILING_DECORATORS for decorator in function.decorator_list)


def is_array_call(node: ast.AST) -> bool:
    """`np.zeros(n)`, `np.sort(xs)`."""
    func = node.func if isinstance(node, ast.Call) else None
    return isinstance(func, ast.Attribute) and isinstance(func.value, ast.Name) and func.value.id in ARRAY_MODULES


def fills_array_by_element(loop: ast.For, arrays: set[str], is_mapping: Callable[[ast.AST], bool]) -> bool:
    """`for i in range(n): out[i] = a[i] * b[i]`: only arithmetic, and no iteration reads what another one wrote.

    `arrays`: names known to be arrays. Others count when indexed with a tuple (`tree[i, 0]`) and not known to be a dict."""
    nodes = [node for statement in loop.body for node in ast.walk(statement)]
    if not all(isinstance(node, SIMPLE_STATEMENTS) for node in nodes if isinstance(node, ast.stmt)):
        return False
    if any(isinstance(node, ast.Call) and call_name(node.func) not in ELEMENT_FUNCTIONS and not is_array_call(node) for node in nodes):
        return False
    stored = [node for node in nodes if isinstance(node, ast.Subscript) and isinstance(node.ctx, ast.Store)]
    changing = names_in(loop.target) | {node.id for node in nodes if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store)}
    if not stored or carries_state(loop, nodes):
        return False
    # `rows[i] = row` copies a whole row at once.
    values = [node.value for node in nodes if isinstance(node, (ast.Assign, ast.AugAssign))]
    if not any(isinstance(part, (ast.BinOp, ast.Subscript)) for value in values for part in ast.walk(value)):
        return False
    written: dict[str, set[str]] = {}
    for target in stored:
        if not isinstance(target.value, ast.Name) or not picks_one_element(target.slice, changing):
            return False
        name = target.value.id
        if name not in arrays and not (isinstance(target.slice, ast.Tuple) and not is_mapping(target.value)):
            return False
        written.setdefault(name, set()).add(ast.unparse(target.slice))
    reads = [node for node in nodes if isinstance(node, ast.Subscript) and isinstance(node.value, ast.Name)]
    return all(ast.unparse(node.slice) in written[node.value.id] for node in reads if node.value.id in written)


def picks_one_element(index: ast.AST, changing: set[str]) -> bool:
    """`[i]`, `[i, 0]`, `[head[i]]`. `[i, :]` and `[i, order]` write a row at a time."""
    parts = index.elts if isinstance(index, ast.Tuple) else [index]
    return bool(names_in(index) & changing) and all(isinstance(part, ast.Constant) or names_in(part) & changing for part in parts)


def carries_state(loop: ast.For, nodes: list[ast.AST]) -> bool:
    """A variable keeps its value from one iteration to the next: `total += x[i]`, or read before it is assigned."""
    if any(isinstance(node, ast.AugAssign) and isinstance(node.target, ast.Name) for node in nodes):
        return True
    first_use: dict[str, tuple[int, int, bool]] = {}  # (statement line, line, is a store)
    for statement in loop.body:
        for node in ast.walk(statement):
            if isinstance(node, ast.Name):
                stores = isinstance(node.ctx, ast.Store)
                # The right side of an assignment runs first, although it is written after the target.
                position = (statement.lineno, node.lineno, stores)
                if node.id not in first_use or position < first_use[node.id]:
                    first_use[node.id] = position
    stored = {node.id for node in nodes if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store)} - names_in(loop.target)
    inner_targets = {name for node in nodes if isinstance(node, ast.For) for name in names_in(node.target)}
    return any(not first_use[name][2] for name in stored - inner_targets)
