"""Syntax tests for calls that block, repeat or overbuild. PythonVisitor decides when each one applies."""

import ast

from .array_patterns import call_name
from .naming import is_hashed_name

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
PARSER_METHODS = {path.split(".")[-1] for path in PARSERS}
AGGREGATE_BUILTINS = {"max", "min", "sum"}
AGGREGATE_METHODS = {"max", "min", "sum", "mean", "std"}
# Calls that leave their arguments and receiver as they were; any other call may change them.
PURE_BUILTINS = {
    *("abs", "all", "any", "bool", "dict", "enumerate", "float", "frozenset", "int", "isinstance", "len", "list", "print"),
    *("range", "repr", "reversed", "round", "set", "sorted", "str", "tuple", "zip", *AGGREGATE_BUILTINS),
}
PURE_METHODS = {"values", "keys", "items", "get", "index", "count", "copy", *AGGREGATE_METHODS}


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


# -- recursion -----------------------------------------------------------------


def repeats_subproblems(function: ast.FunctionDef | ast.AsyncFunctionDef) -> ast.AST | None:
    """The expression that calls `function` twice on slightly smaller arguments: `fib(n - 1) + fib(n - 2)`.

    None when a name says results are remembered (`memo`, `cache`, `seen`) or a table is filled in."""
    parameters = {arg.arg for arg in function.args.args}
    names = parameters | {node.id for node in ast.walk(function) if isinstance(node, ast.Name)}
    if any("memo" in name.lower() or is_hashed_name(name) for name in names):
        return None
    if any(isinstance(node, ast.Subscript) and isinstance(node.ctx, ast.Store) for node in ast.walk(function)):
        return None
    for node in ast.walk(function):
        if isinstance(node, (ast.BinOp, ast.Call)) and shrinking_calls(node, function.name, parameters) > 1:
            return node
    return None


def shrinking_calls(node: ast.AST, name: str, parameters: set[str]) -> int:
    """Self-calls with a `parameter ± constant` argument that one evaluation of `node` makes."""
    if isinstance(node, ast.IfExp):  # only one branch runs
        branches = [shrinking_calls(branch, name, parameters) for branch in (node.body, node.orelse)]
        return shrinking_calls(node.test, name, parameters) + max(branches)
    if isinstance(node, (ast.Lambda, ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)):
        return 0
    own = isinstance(node, ast.Call) and call_name(node.func) == name and any(is_step(arg, parameters) for arg in node.args)
    return own + sum(shrinking_calls(child, name, parameters) for child in ast.iter_child_nodes(node))


def is_step(node: ast.AST, parameters: set[str]) -> bool:
    return (
        isinstance(node, ast.BinOp)
        and isinstance(node.op, (ast.Sub, ast.Add))
        and isinstance(node.left, ast.Name)
        and node.left.id in parameters
        and isinstance(node.right, ast.Constant)
    )


# -- work that is thrown away ---------------------------------------------------


def copies_to_read_first(node: ast.Subscript) -> bool:
    """`list(cache)[0]`, where `next(iter(cache))` reads one element."""
    return isinstance(node.value, ast.Call) and ast.unparse(node.value.func) == "list" and ast.unparse(node.slice) == "0"


def builds_all_to_read_one(node: ast.Subscript | ast.Compare | ast.Call) -> bool:
    """`[x for x in xs if p(x)][0]`, `len([...]) > 0`, `any([...])`: a generator stops at the first match."""
    if isinstance(node, ast.Subscript):
        return ast.unparse(node.slice) == "0" and isinstance(node.value, ast.ListComp)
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
    bound = {child.id for child in ast.walk(node) if isinstance(child, ast.Name) and isinstance(child.ctx, ast.Store)}
    return {ast.unparse(child) for child in ast.walk(node) if isinstance(child, (ast.Name, ast.Attribute))} - bound


def is_pure(node: ast.AST) -> bool:
    """No call that could return something else next time: `len(words)` and `prices.values()` are fine, `load()` isn't."""
    for child in ast.walk(node):
        if isinstance(child, ast.Call):
            allowed = PURE_BUILTINS if isinstance(child.func, ast.Name) else PURE_METHODS
            if call_name(child.func) not in allowed:
                return False
    return True


def mutated_paths(body: list[ast.stmt]) -> set[str]:
    """Variables a loop body may change in place: `xs.append(x)`, `xs[0] = x`, `self.total = x`, `heappush(xs, x)`."""
    changed = set()
    for statement in body:
        for node in ast.walk(statement):
            if isinstance(node, (ast.Subscript, ast.Attribute)) and not isinstance(node.ctx, ast.Load):
                changed.add(ast.unparse(node.value if isinstance(node, ast.Subscript) else node))
            elif isinstance(node, ast.Call):
                if isinstance(node.func, ast.Attribute) and node.func.attr not in PURE_METHODS:
                    changed.add(ast.unparse(node.func.value))
                only_reads = PURE_BUILTINS if isinstance(node.func, ast.Name) else PARSER_METHODS
                if call_name(node.func) not in only_reads:
                    changed |= set(map(ast.unparse, node.args))
    return changed
