"""Syntax tests for calls that block, repeat or overbuild. PythonVisitor decides when each one applies."""

import ast
from collections.abc import Iterable

from .array_patterns import call_name
from .naming import is_constant_name, is_memory_name

HTTP_VERBS = ("get", "post", "put", "patch", "delete", "head", "request")
# Each one holds the event loop until it returns.
BLOCKING_CALLS = {
    "time.sleep",
    "os.system",
    "urllib.request.urlopen",
    *(f"subprocess.{name}" for name in ("run", "call", "check_call", "check_output")),
    *(f"{module}.{verb}" for module in ("requests", "httpx") for verb in HTTP_VERBS),
}
# Built to be shared: connections, clients with their own pool, engines.
SHARED_CLIENTS = {
    "requests.Session",
    "httpx.Client",
    "httpx.AsyncClient",
    "aiohttp.ClientSession",
    "boto3.client",
    "boto3.resource",
    "boto3.Session",
    "redis.Redis",
    "redis.from_url",
    "pymongo.MongoClient",
    "sqlalchemy.create_engine",
    "smtplib.SMTP",
    "openai.OpenAI",
    "openai.AsyncOpenAI",
    "anthropic.Anthropic",
    "anthropic.AsyncAnthropic",
}
# Starting one per item costs threads, processes or an event loop, whatever the arguments are.
EXECUTORS = {
    "asyncio.run",
    "multiprocessing.Pool",
    "concurrent.futures.ThreadPoolExecutor",
    "concurrent.futures.ProcessPoolExecutor",
}
PARSERS = {"json.loads", "yaml.safe_load", "yaml.load", "tomllib.loads", "pickle.loads"}
AGGREGATE_BUILTINS = {"max", "min", "sum"}
AGGREGATE_METHODS = {"max", "min", "sum", "mean", "std"}
# Calls that leave their arguments and receiver as they were; any other call may change them.
PURE_BUILTINS = {
    *("abs", "all", "any", "bool", "dict", "enumerate", "float", "frozenset", "int", "isinstance", "len", "list", "print"),
    *("range", "repr", "reversed", "round", "set", "sorted", "str", "tuple", "zip", *AGGREGATE_BUILTINS),
}
PURE_METHODS = {"values", "keys", "items", "get", "index", "count", "copy", *AGGREGATE_METHODS}
TEXT_METHODS = set(dir(str))
EDITING_METHODS = {
    *("append", "appendleft", "extend", "insert", "add", "update", "setdefault"),
    *("pop", "popitem", "remove", "discard", "clear", "sort", "reverse"),
}


def imported_names(nodes: list[ast.AST]) -> dict[str, str]:
    """What each imported name stands for: `from time import sleep` -> {"sleep": "time.sleep"}, `import numpy as np` -> {"np": "numpy"}."""
    names = {}
    for node in nodes:
        if isinstance(node, ast.Import):
            names |= {
                alias.asname or alias.name.split(".")[0]: alias.name if alias.asname else alias.name.split(".")[0] for alias in node.names
            }
        elif isinstance(node, ast.ImportFrom) and not node.level:
            names |= {alias.asname or alias.name: f"{node.module}.{alias.name}" for alias in node.names}
    return names


def imported_path(func: ast.AST, imports: dict[str, str]) -> str:
    """`rq.get` -> "requests.get" after `import requests as rq`; "" when the name wasn't imported."""
    attributes = []
    while isinstance(func, ast.Attribute):
        attributes.append(func.attr)
        func = func.value
    if not isinstance(func, ast.Name) or func.id not in imports:
        return ""
    return ".".join([imports[func.id], *reversed(attributes)])


def is_connect_function(path: str) -> bool:
    """`sqlite3.connect`: every Python database driver names its connection factory `connect` (PEP 249)."""
    return path.endswith(".connect") and path.count(".") == 1


def is_parser(path: str) -> bool:
    return path in PARSERS or path.startswith("pandas.read_")


def all_parameters(function: ast.FunctionDef | ast.AsyncFunctionDef | ast.Lambda) -> list[ast.arg]:
    """Every parameter with its own name: not `*args` or `**kwargs`."""
    return [*function.args.posonlyargs, *function.args.args, *function.args.kwonlyargs]


# -- recursion -----------------------------------------------------------------


def find_repeated_subproblem(function: ast.FunctionDef | ast.AsyncFunctionDef) -> ast.AST | None:
    """The expression that calls `function` twice on slightly smaller arguments: `fib(n - 1) + fib(n - 2)`.

    None when a name says results are remembered (`memo`, `cache`, `seen`) or a table is filled in."""
    parameters = {arg.arg for arg in all_parameters(function)}
    names = parameters | {node.id for node in ast.walk(function) if isinstance(node, ast.Name)}
    if any(map(is_memory_name, names)):
        return None
    if any(stores_result(node) for node in ast.walk(function)):
        return None
    for node in ast.walk(function):
        if isinstance(node, (ast.BinOp, ast.Call)):
            subproblems = [subproblem(call) for call in one_step_calls(node, function.name, parameters)]
            if len(set(subproblems)) < len(subproblems):
                return node
    return None


def stores_result(node: ast.AST) -> bool:
    """`table[n] = total`, `filled.add(cell)`."""
    if isinstance(node, ast.Subscript):
        return isinstance(node.ctx, ast.Store)
    return isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr in {"add", "setdefault"}


def one_step_calls(node: ast.AST, name: str, parameters: set[str]) -> list[ast.Call]:
    """Self-calls with a `parameter ± constant` argument that one evaluation of `node` makes."""
    if isinstance(node, ast.IfExp):  # only one branch runs
        branches = [one_step_calls(branch, name, parameters) for branch in (node.body, node.orelse)]
        return one_step_calls(node.test, name, parameters) + max(branches, key=len)
    if isinstance(node, (ast.Lambda, ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)):
        return []
    nested_calls = [call for child in ast.iter_child_nodes(node) for call in one_step_calls(child, name, parameters)]
    calls_itself = isinstance(node, ast.Call) and call_name(node.func) == name
    if calls_itself and any(is_step(argument, parameters) for argument in node.args):
        return [node, *nested_calls]
    return nested_calls


def is_step(node: ast.AST, parameters: set[str]) -> bool:
    return isinstance(node, ast.BinOp) and shifted_variable(node) in parameters and isinstance(node.right, ast.Constant)


def shifted_variable(node: ast.AST) -> str | None:
    """`n`, `n - 1` and `room - sizes[i]` are "n", "n" and "room"; None for anything else, such as `text + "a"` or `path + [x]`."""
    if isinstance(node, ast.BinOp) and isinstance(node.op, (ast.Sub, ast.Add)) and not is_text_or_list(node.right):
        node = node.left
    return node.id if isinstance(node, ast.Name) else None


def is_text_or_list(node: ast.AST) -> bool:
    is_text = isinstance(node, ast.JoinedStr) or (isinstance(node, ast.Constant) and isinstance(node.value, str))
    return is_text or isinstance(node, (ast.List, ast.Tuple))


def subproblem(call: ast.Call) -> tuple[str, ...]:
    """What the arguments are, whatever the step: `f(n - 1, k)` and `f(n - 2, k)` give ("n", "k") and both reach `f(n - 3, k)`.

    So do `f(n - 1, True)` and `f(n - 1, False)`: a literal takes few values, all of them reached again.
    `f(node.left, depth + 1)` and `f(node.right, depth + 1)` give different ones: they never meet."""
    arguments = [*call.args, *(keyword.value for keyword in call.keywords)]
    return tuple(
        "literal" if isinstance(argument, ast.Constant) else shifted_variable(argument) or ast.unparse(argument) for argument in arguments
    )


# -- work that is thrown away ---------------------------------------------------


ONE_END = {"0", "-1"}


def copied_to_read_one_end(node: ast.Subscript) -> ast.AST | None:
    """`cache` in `list(cache)[0]` or `list(cache)[-1]`, where `next(iter(cache))` or `next(reversed(cache))` reads one element."""
    copies = isinstance(node.value, ast.Call) and ast.unparse(node.value.func) == "list" and len(node.value.args) == 1
    return node.value.args[0] if copies and ast.unparse(node.slice) in ONE_END else None


def lists_keys_to_find_one(container: ast.AST) -> bool:
    """The `list(prices.keys())` of `name in list(prices.keys())`, where `name in prices` reads one entry."""
    if not (isinstance(container, ast.Call) and ast.unparse(container.func) in {"list", "tuple"} and len(container.args) == 1):
        return False
    keys = container.args[0]
    calls_keys = isinstance(keys, ast.Call) and isinstance(keys.func, ast.Attribute) and keys.func.attr == "keys" and not keys.args
    return calls_keys and not is_constant_name(call_name(keys.func.value))


def builds_all_to_read_one(node: ast.Subscript | ast.Compare | ast.Call) -> bool:
    """`[x for x in xs if p(x)][0]`, `len([...]) > 0`, `any([...])`: a generator stops at the first match."""
    if isinstance(node, ast.Subscript):
        return ast.unparse(node.slice) in ONE_END and isinstance(node.value, ast.ListComp)
    if isinstance(node, ast.Compare):
        asks_for_any = f"{type(node.ops[0]).__name__} {ast.unparse(node.comparators[0])}" in {"Gt 0", "Eq 0", "NotEq 0", "GtE 1"}
        return asks_for_any and isinstance(node.left, ast.Call) and call_name(node.left.func) == "len" and has_list_comprehension(node.left)
    # `all([form.is_valid() for form in forms])` may want every call to happen.
    return ast.unparse(node.func) in {"any", "all"} and has_list_comprehension(node) and is_pure(node.args[0])


def has_list_comprehension(call: ast.Call) -> bool:
    return bool(call.args) and isinstance(call.args[0], ast.ListComp)


# -- loop invariants --------------------------------------------------------------


def aggregated_collection(node: ast.Call) -> ast.AST | None:
    """The collection behind `max(xs)`, `sum(x.size for x in xs)` or `xs.mean()`; None for `max(a, b)`.

    None with a `key`: `min(buckets, key=load)` picks an object the loop then fills, so the next answer differs."""
    if any(keyword.arg == "key" for keyword in node.keywords):
        return None
    if isinstance(node.func, ast.Name) and node.func.id in AGGREGATE_BUILTINS and len(node.args) == 1:
        return node.args[0]
    if isinstance(node.func, ast.Attribute) and node.func.attr in AGGREGATE_METHODS and not node.args:
        return node.func.value
    return None


def paths_read(node: ast.AST) -> set[str]:
    """Every variable an expression reads, with its owners: `self.values[i]` -> {"self.values", "self", "i"}.

    Names a comprehension binds for itself are left out: `sum(x.size for x in xs)` reads `xs`."""
    return {ast.unparse(child) for child in ast.walk(node) if isinstance(child, (ast.Name, ast.Attribute))} - bound_names(node)


def is_pure(node: ast.AST) -> bool:
    """No call that could return something else next time: `len(words)` and `prices.values()` are fine, `load()` isn't."""
    for child in ast.walk(node):
        if isinstance(child, ast.Call):
            allowed = PURE_BUILTINS if isinstance(child.func, ast.Name) else PURE_METHODS
            if call_name(child.func) not in allowed:
                return False
    return True


def mutated_paths(nodes: list[ast.AST], imports: dict[str, str]) -> set[str]:
    """Variables that may change in place: `xs.append(x)`, `xs[0] = x`, `self.total = x`, `heappush(xs, x)`."""
    calls = [node for node in nodes if isinstance(node, ast.Call) and not only_reads_arguments(node.func, imports)]
    changed = [node for node in nodes if is_field_store(node)] + [argument for call in calls for argument in call.args]
    return receivers_methods_may_change(calls) | set(map(variable_path, changed))


def only_reads_arguments(func: ast.AST, imports: dict[str, str]) -> bool:
    return (isinstance(func, ast.Name) and func.id in PURE_BUILTINS) or is_parser(imported_path(func, imports))


def receivers_methods_may_change(nodes: list[ast.AST]) -> set[str]:
    """`account` in `account.withdraw(fee)`; not `name` in `name.strip()`, as a text never changes in place."""
    methods = [node.func for node in nodes if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)]
    return {variable_path(method.value) for method in methods if method.attr not in PURE_METHODS | TEXT_METHODS}


def edited_names(nodes: list[ast.AST]) -> set[str]:
    """Names whose content is edited: `config.name = name`, `config["name"] = name`, `config.update(extra)`."""
    edited = [node for node in nodes if is_field_store(node)]
    edited += [node.func.value for node in nodes if isinstance(node, ast.Call) and call_name(node.func) in EDITING_METHODS and isinstance(node.func, ast.Attribute)]
    return {variable_path(node).split(".")[0] for node in edited}


def is_field_store(node: ast.AST) -> bool:
    return isinstance(node, (ast.Subscript, ast.Attribute)) and not isinstance(node.ctx, ast.Load)


def variable_path(node: ast.AST) -> str:
    """`rows[i].total` -> "rows", `self.total` -> "self.total"."""
    return ast.unparse(node).split("[")[0]


def element_fields(nodes: Iterable[ast.AST], elements: set[str], context: type[ast.expr_context]) -> set[str]:
    """Fields of `elements` that `nodes` read or write: `account.balance` -> "balance", `row["n"]` -> "'n'"."""
    accesses = [node for node in nodes if isinstance(node, (ast.Attribute, ast.Subscript)) and isinstance(node.ctx, context)]
    return {
        node.attr if isinstance(node, ast.Attribute) else ast.unparse(node.slice)
        for node in accesses
        if isinstance(node.value, ast.Name) and node.value.id in elements
    }


def bound_names(node: ast.AST) -> set[str]:
    """Names a comprehension binds for itself: `sum(x.size for x in xs)` -> {"x"}."""
    return {child.id for child in ast.walk(node) if isinstance(child, ast.Name) and isinstance(child.ctx, ast.Store)}
