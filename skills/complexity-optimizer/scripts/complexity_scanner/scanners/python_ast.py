"""Python scanner built on the stdlib AST (high confidence).

Loop depth only counts loops that grow with input: loops over small literals / range(<=10),
walks over an outer loop's element (`for cell in row`) or over data loaded in this iteration, and
pointers that only advance (`while times[i] <= now: i += 1`) don't multiply the cost.
"""

import ast
from collections import Counter
from dataclasses import dataclass, field
from functools import cached_property

from ..findings import MODULE_SCOPE, Finding
from . import array_patterns as arrays
from . import element_loops
from . import python_calls as calls
from .array_patterns import call_name, called_name, names_in
from .naming import (
    BOUNDED_ITERATION_LIMIT,
    is_batch_name,
    is_batch_size_name,
    is_constant_name,
    is_hashed_name,
    is_retry_name,
    is_sequential_name,
    name_tokens,
)

# Calls that are I/O whatever the receiver; query-like names need a client-looking receiver or a
# SQL string argument; generic verbs (get, filter, save, ...) always need a client-looking receiver.
IO_CALL_NAMES = {"fetch", "urlopen"}
STRONG_QUERY_NAMES = {"query", "execute", "executemany", "find_one", "find_many", "find_unique", "find_by", "scalars", "scalar"}
GENERIC_QUERY_NAMES = {
    "find",
    "select",
    "where",
    "filter",
    "exclude",
    "get",
    "post",
    "put",
    "patch",
    "delete",
    "request",
    "all",
    "first",
    "last",
    "count",
    "exists",
    "save",
    "create",
    "update",
    "insert",
    "upsert",
    "send",
    "get_object",
    "put_object",
    "filter_by",
    "commit",
}
# Django rows: `user.save()` writes one, `user.orders.filter(status="open")` asks for its relations.
ROW_WRITES = {"save", "delete"}
RELATION_QUERIES = {"filter", "exclude"}
CLIENT_RECEIVER_HINTS = {
    "db",
    "database",
    "session",
    "client",
    "conn",
    "connection",
    "cursor",
    "requests",
    "http",
    "httpx",
    "api",
    "repo",
    "repository",
    "collection",
    "engine",
    "orm",
    "supabase",
    "prisma",
    "redis",
    "s3",
    "dao",
}
# Flask-SQLAlchemy's `User.query.get(id)` and Django's `User.objects.filter(...)`. Matched exactly, since
# as a word inside names (`base_query_strategy`, `generic_objects`) they say nothing about I/O.
EXACT_CLIENT_RECEIVERS = {"query", "objects"}
CONSTANT_TIME_CONSTRUCTORS = {"set", "frozenset", "dict", "Counter", "defaultdict", "OrderedDict", "range"}
CONSTANT_TIME_METHODS = {"keys", "union", "intersection", "difference", "symmetric_difference"}
STRING_RETURNING_CALLS = {"str", "lower", "upper", "strip", "join"}
CONSTANT_TIME_TYPES = {
    "set",
    "Set",
    "frozenset",
    "FrozenSet",
    "AbstractSet",
    "MutableSet",
    "dict",
    "Dict",
    "Mapping",
    "MutableMapping",
    "Counter",
    "defaultdict",
    "DefaultDict",
    "OrderedDict",
    "KeysView",
}
OPTIONAL_WRAPPERS = {"Optional", "Union", "None"}
# Wrappers that keep the iterable's root: `enumerate(row)` still walks `row`.
ITERABLE_WRAPPERS = {"list", "tuple", "enumerate", "sorted", "reversed", "iter"}
FRONT_DROP_LIMIT = 10  # `xs[1:]` drops a few elements, `ids[5000:]` a batch
SHORT_STRING_LIMIT = 32
ROW_ITERATORS = {"iterrows", "itertuples"}
ACCUMULATING_CALLS = {"concat", "concatenate", "append", "vstack", "hstack", "union"}
BATCH_AWAIT_NAMES = {"gather", "sleep", "wait", "as_completed"}
# Their `key=` lambda runs once per element, so its body is effectively inside a loop.
KEY_FUNCTION_CALLS = {"sorted", "sort", "min", "max", "groupby", "nlargest", "nsmallest"}
DEEP_COPY_NAMES = {"deepcopy"}
GROWING_METHODS = {"append", "extend", "insert"}
# Methods only sets and dicts have: calling one tells what the name holds.
HASHED_METHODS = {"add", "discard", "items", "keys", "values", "get", "setdefault", "issubset", "issuperset", "intersection"}
COPYING_CONSTRUCTORS = {"set", "frozenset", "dict", "list", "tuple", "sorted"}
# Pairs, triples... of one collection, or every combination of several: nested loops under another name.
CROSS_ITERATORS = {"combinations", "permutations", "product", "combinations_with_replacement"}
ROW_ACCESSORS = {"iloc", "iat"}


@dataclass
class LoopFrame:
    kind: str  # "for", "while", "comprehension", "lambda"
    targets: set[str]
    counts: bool  # multiplies the cost; False for bounded loops, retries, walks over this iteration's data and advancing pointers
    per_item: bool = True  # runs once per data element: not a while/pagination, batch, retry or bounded loop
    fresh: set[str] = field(default_factory=set)  # names the body gives a new value: this iteration's data; not `ids = ids[n:]`
    restarted: set[str] = field(default_factory=set)  # names the body sets back to a constant: `line = b""`
    body: list[ast.stmt] = field(default_factory=list)
    changing: set[str] = field(default_factory=set)  # targets plus every name the body assigns
    iterable: ast.AST | None = None
    closures: dict[str, ast.AST] = field(default_factory=dict)  # functions defined next to the loop, by name
    imports: dict[str, str] = field(default_factory=dict)  # `calls.imported_names` of the file

    @cached_property
    def nodes(self) -> list[ast.AST]:
        """The body and the functions of the same scope it calls, which can change the same variables."""
        body = [node for statement in self.body for node in ast.walk(statement)]
        called = {node.func.id for node in body if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)}
        return body + [node for name in called & self.closures.keys() for node in ast.walk(self.closures[name])]

    @cached_property
    def mutated(self) -> set[str]:
        """What the body may change in place, as written: "xs", "self.values"."""
        return calls.mutated_paths(self.nodes, self.imports)

    @cached_property
    def edited(self) -> set[str]:
        """Names whose content the body certainly edits; `mutated` also has what an unknown call may change."""
        return calls.edited_names(self.nodes)

    @cached_property
    def written_fields(self) -> set[str]:
        return calls.element_fields(self.nodes, self.targets, ast.Store)

    @cached_property
    def methods_may_change_element(self) -> bool:
        """`account.withdraw(fee)`, `row.cells.append(cell)`: it may change any field."""
        return any(path.split(".")[0] in self.targets for path in calls.receivers_methods_may_change(self.nodes))

    def changes_elements(self, node: ast.AST) -> bool:
        """`account.balance -= fee` in a loop over `accounts`, when `node` reads the balance of every account."""
        if self.iterable is None or not calls.paths_read(self.iterable) & calls.paths_read(node):
            return False
        if self.methods_may_change_element:
            return True
        if not self.written_fields:
            return False
        read = calls.element_fields(ast.walk(node), calls.bound_names(node), ast.Load)
        return not read or bool(read & self.written_fields)


@dataclass
class ScopeFacts:
    """What one function (or the module) does with its names, collected before visiting it."""

    small_literals: set[str]  # `sides = ("base", "branch")`: walking it doesn't grow with input
    lists: set[str]  # only ever assigned a list: `visited = [start]`
    hashed: set[str]  # used as a set or dict: `plan.add(node)`, `labels.items()`
    views: set[str]  # `rest = memoryview(data)`: slicing it copies nothing
    immutable: dict[str, str]  # rule for growing it with `+=`: `body = b""` copies on every append, and so does a tuple
    index_names: set[str]  # used inside `[...]` or passed to a mask function: `points[members]`
    top_k_sorts: set[ast.AST]  # full sorts whose result is only read as `order[:k]`
    arrays: set[str]  # `weights = np.zeros(n)`, `weights: np.ndarray`
    recursive_parameters: set[str]  # parameters of a function that calls itself
    closures: dict[str, ast.AST]  # functions defined inside it, by name


def receiver_name(func: ast.AST) -> str:
    """Innermost attribute receiver: `self.db.get(...)` -> "db", `requests.get(...)` -> "requests"."""
    if isinstance(func, ast.Attribute):
        if isinstance(func.value, ast.Name):
            return func.value.id
        if isinstance(func.value, ast.Attribute):
            return func.value.attr
    return ""


def root_name(node: ast.AST | None) -> str:
    """Base variable of an expression: `row.cells[0]` -> "row", `enumerate(row.items())` -> "row"."""
    while True:
        if isinstance(node, ast.Call):
            if isinstance(node.func, ast.Name) and node.func.id in ITERABLE_WRAPPERS and node.args:
                node = node.args[0]
            elif isinstance(node.func, ast.Attribute):
                node = node.func.value
            else:
                return ""
        elif isinstance(node, (ast.Attribute, ast.Subscript, ast.Starred)):
            node = node.value
        elif isinstance(node, ast.BoolOp):  # `row.tags or []`
            node = node.values[0]
        elif isinstance(node, ast.IfExp):
            node = node.body
        elif isinstance(node, (ast.ListComp, ast.SetComp, ast.GeneratorExp, ast.DictComp)):  # `sorted(d for d in names)`
            node = node.generators[0].iter
        elif isinstance(node, ast.Name):
            return node.id
        else:
            return ""


def has_cache_decorator(function: ast.FunctionDef | ast.AsyncFunctionDef) -> bool:
    """`@lru_cache`, `@cached(ttl=60)`, `@memoize`. Django's `@never_cache` is the opposite."""
    names = {arrays.called_name(decorator).lower() for decorator in function.decorator_list} - {"never_cache"}
    return any("cache" in name or "memo" in name for name in names)


def iterates_batches(iterable: ast.AST | None) -> bool:
    """`chunked(ids, 100)`, `batched(...)`, or `range(0, n, batch_size)` yield batches, not elements."""
    if not isinstance(iterable, ast.Call):
        return False
    name = call_name(iterable.func)
    if name == "range" and len(iterable.args) == 3:
        return any(is_batch_size_name(step) for step in identifiers(iterable.args[2]))
    return is_batch_name(name)


def identifiers(node: ast.AST | None, include_callee: bool = True) -> set[str]:
    """Every variable, attribute and called name in `node`: `range(0, n, self.batch_size)` -> {"range", "n", "self", "batch_size"}."""
    if node is None:
        return set()
    skip = {id(node.func)} if isinstance(node, ast.Call) and not include_callee else set()
    names = set()
    for child in ast.walk(node):
        if id(child) in skip:
            continue
        if isinstance(child, ast.Name):
            names.add(child.id)
        elif isinstance(child, ast.Attribute):
            names.add(child.attr)
    return names


def is_bounded_iterable(node: ast.AST) -> bool:
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
        if node.func.id == "enumerate" and node.args:
            return is_bounded_iterable(node.args[0])
        if node.func.id == "zip":
            return any(map(is_bounded_iterable, node.args))  # stops at the shortest
        bounds = [a.value for a in node.args if isinstance(a, ast.Constant) and isinstance(a.value, int)]
        if node.func.id == "range" and bounds and len(bounds) == len(node.args):
            try:
                return len(range(*bounds)) <= BOUNDED_ITERATION_LIMIT
            except ValueError:
                return False
    if isinstance(node, (ast.Tuple, ast.List, ast.Set)):
        return len(node.elts) <= BOUNDED_ITERATION_LIMIT
    if isinstance(node, (ast.Name, ast.Attribute)):
        return is_constant_name(node.id if isinstance(node, ast.Name) else node.attr)
    return isinstance(node, ast.Constant) and isinstance(node.value, str) and len(node.value) <= SHORT_STRING_LIMIT


def is_string_literal(node: ast.AST) -> bool:
    return isinstance(node, ast.JoinedStr) or (isinstance(node, ast.Constant) and isinstance(node.value, str))


def is_zero(node: ast.AST) -> bool:
    return isinstance(node, ast.Constant) and node.value == 0


def outer_type_names(annotation: ast.AST) -> set[str]:
    """`dict[str, list[int]] | None` -> {"dict", "None"}; `Optional[set[str]]` -> {"set"}."""
    if isinstance(annotation, ast.BinOp) and isinstance(annotation.op, ast.BitOr):
        return outer_type_names(annotation.left) | outer_type_names(annotation.right)
    if isinstance(annotation, ast.Subscript):
        outer = outer_type_names(annotation.value)
        if outer & {"Optional", "Union"}:
            inner = annotation.slice.elts if isinstance(annotation.slice, ast.Tuple) else [annotation.slice]
            return set().union(*(outer_type_names(node) for node in inner))
        return outer
    if isinstance(annotation, ast.Name):
        return {annotation.id}
    if isinstance(annotation, ast.Attribute):
        return {annotation.attr}
    if isinstance(annotation, ast.Constant) and annotation.value is None:
        return {"None"}
    return set()


def is_constant_time_annotation(annotation: ast.AST | None) -> bool:
    names = outer_type_names(annotation) - OPTIONAL_WRAPPERS if annotation is not None else set()
    return bool(names) and names <= CONSTANT_TIME_TYPES


def is_constant_time_value(node: ast.AST, set_returning: frozenset[str] = frozenset()) -> bool:
    """A set/dict literal, constructor, `.keys()`, or a call to a function of this file annotated to return one."""
    if isinstance(node, ast.Await):
        node = node.value
    if isinstance(node, ast.IfExp):
        return is_constant_time_value(node.body, set_returning) and is_constant_time_value(node.orelse, set_returning)
    if isinstance(node, (ast.Set, ast.Dict, ast.SetComp, ast.DictComp)):
        return True
    if isinstance(node, ast.BinOp) and isinstance(node.op, (ast.Sub, ast.BitAnd, ast.BitOr, ast.BitXor)):
        return True  # `before - now`: of the types these operators work on, only sets and dicts are searched with `in`
    if isinstance(node, ast.Call) and call_name(node.func) in STRING_RETURNING_CALLS:
        return True  # `"timeout" in str(error)` searches one text, not a collection
    if isinstance(node, ast.Call):
        name = call_name(node.func)
        return (
            name in CONSTANT_TIME_CONSTRUCTORS
            or name in set_returning
            or is_hashed_name(name)  # `OrderedSet()`, `users_by_id(rows)`
            or (isinstance(node.func, ast.Attribute) and name in CONSTANT_TIME_METHODS)
        )
    return False


def set_returning_functions(nodes: list[ast.AST]) -> frozenset[str]:
    return frozenset(
        node.name
        for node in nodes
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and is_constant_time_annotation(node.returns)
    )


def constant_time_attributes(nodes: list[ast.AST]) -> set[str]:
    """Attribute names that hold a set/dict anywhere in the file (assigned or annotated as one, or used like one: `self.plan.add(x)`)."""
    attrs = set()
    for node in nodes:
        if isinstance(node, ast.Assign) and is_constant_time_value(node.value):
            attrs |= {t.attr for t in node.targets if isinstance(t, ast.Attribute)}
        elif isinstance(node, ast.AnnAssign) and (
            is_constant_time_annotation(node.annotation) or (node.value and is_constant_time_value(node.value))
        ):
            if isinstance(node.target, ast.Attribute):
                attrs.add(node.target.attr)
        elif isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr in HASHED_METHODS:
            if isinstance(node.func.value, ast.Attribute):
                attrs.add(node.func.value.attr)
        elif isinstance(node, ast.ClassDef):
            # dataclass-style fields: `seen: set[str] = field(default_factory=set)` is used as `self.seen`.
            attrs |= {
                stmt.target.id
                for stmt in node.body
                if isinstance(stmt, ast.AnnAssign) and isinstance(stmt.target, ast.Name) and is_constant_time_annotation(stmt.annotation)
            }
    return attrs


def immutable_attributes(nodes: list[ast.AST]) -> dict[str, str]:
    """Attributes that start as a text, bytes or tuple somewhere in the file, with the rule for growing them."""
    return {
        target.attr: rule
        for node in nodes
        if isinstance(node, ast.Assign)
        for target in node.targets
        if isinstance(target, ast.Attribute) and (rule := immutable_growth_rule(node.value, is_local=False))
    }


def immutable_growth_rule(value: ast.AST, is_local: bool) -> str:
    """The rule for `name += more` when `name` starts as `value`; "" when that doesn't copy.

    CPython extends a local str in place, but not one held by an attribute (`self.text += part`)."""
    if isinstance(value, ast.Tuple):
        return "quadratic-accumulation"
    is_text = isinstance(value, ast.JoinedStr) or (isinstance(value, ast.Constant) and isinstance(value.value, str))
    is_bytes = isinstance(value, ast.Constant) and isinstance(value.value, bytes)
    return "string-concat-in-loop" if is_bytes or (is_text and not is_local) else ""


def module_constant_time_names(tree: ast.Module) -> set[str]:
    names = set()
    for stmt in tree.body:
        if isinstance(stmt, ast.Assign) and is_constant_time_value(stmt.value):
            names |= {t.id for t in stmt.targets if isinstance(t, ast.Name)}
        elif isinstance(stmt, ast.AnnAssign) and isinstance(stmt.target, ast.Name):
            if is_constant_time_annotation(stmt.annotation) or (stmt.value and is_constant_time_value(stmt.value)):
                names.add(stmt.target.id)
    return names


def stored_names(nodes: list[ast.stmt], skip: ast.AST | None = None) -> set[str]:
    """Names assigned anywhere in `nodes`, except inside `skip`."""
    names, pending = set(), list(nodes)
    while pending:
        node = pending.pop()
        if node is skip:
            continue
        if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store):
            names.add(node.id)
        pending += ast.iter_child_nodes(node)
    return names


def calls_itself(function: ast.FunctionDef | ast.AsyncFunctionDef, enclosing: str) -> bool:
    """`walk(child)`, `self.walk(child)` or, in `class Tree`, `Tree.walk(child)`; `super().__init__()` and `self.names.get(key)` call something else."""
    for node in ast.walk(function):
        if not isinstance(node, ast.Call) or call_name(node.func) != function.name:
            continue
        if isinstance(node.func, ast.Name) or (isinstance(node.func.value, ast.Name) and node.func.value.id in {"self", "cls", enclosing}):
            return True
    return False


def is_list_value(node: ast.AST) -> bool:
    return isinstance(node, (ast.List, ast.ListComp)) or (
        isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in {"list", "sorted"}
    )


def array_parameters(scope: ast.Module | ast.FunctionDef | ast.AsyncFunctionDef) -> set[str]:
    """`values` in `def f(values: np.ndarray)`."""
    parameters = calls.all_parameters(scope) if isinstance(scope, (ast.FunctionDef, ast.AsyncFunctionDef)) else []
    return {arg.arg for arg in parameters if arg.annotation and outer_type_names(arg.annotation) & {"ndarray", "NDArray"}}


def scope_facts(scope: ast.Module | ast.FunctionDef | ast.AsyncFunctionDef, enclosing: str = "") -> ScopeFacts:
    """`enclosing`: name of the class or function `scope` is defined in."""
    values: dict[str, list[ast.AST]] = {}
    stores: Counter[str] = Counter()
    loads: Counter[str] = Counter()
    grown, hashed, index_names = set(), set(), set()
    prefix_reads: list[tuple[str, set[str]]] = []  # `ordered[i, :k]` -> ("ordered", {"k"})
    loop_targets: set[str] = set()
    closures: dict[str, ast.AST] = {}
    subscripted, tested = set(), set()  # (collection, key) of `vectors[word]` and of `word in vectors`
    for node in ast.walk(scope):
        if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
            values.setdefault(node.targets[0].id, []).append(node.value)
        elif isinstance(node, ast.Name):
            (stores if isinstance(node.ctx, ast.Store) else loads)[node.id] += 1
        elif isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and node.attr in GROWING_METHODS | HASHED_METHODS:
            (grown if node.attr in GROWING_METHODS else hashed).add(node.value.id)
        elif isinstance(node, ast.Subscript):
            index_names |= names_in(node.slice)
            if isinstance(node.value, ast.Name):
                subscripted.add((node.value.id, ast.unparse(node.slice)))
            if isinstance(node.value, ast.Name) and isinstance(node.ctx, ast.Load) and arrays.keeps_top_k(node.slice):
                bound = node.slice.elts[-1] if isinstance(node.slice, ast.Tuple) else node.slice
                prefix_reads.append((node.value.id, names_in(bound)))
        elif isinstance(node, (ast.For, ast.AsyncFor, ast.comprehension)):
            loop_targets |= names_in(node.target)
        elif isinstance(node, ast.Call) and node.args and arrays.calls_array_function(node, arrays.MASK_CALLS):
            index_names |= names_in(node.args[0])
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node is not scope:
            closures[node.name] = node
        elif isinstance(node, ast.Compare) and isinstance(node.ops[0], (ast.In, ast.NotIn)):
            tested.add((ast.unparse(node.comparators[0]), ast.unparse(node.left)))
    hashed |= {collection for collection, _ in subscripted & tested}  # `if word in vectors: vectors[word]` is a dict
    # One sort serves every size in `[ordered[:k] for k in sizes]`, so those reads are not a top-k.
    top_k_reads = Counter(name for name, bound in prefix_reads if not bound & loop_targets)
    # Assigned only through plain `name = value`: a loop target or `+=` may hold anything.
    plain = {name: found for name, found in values.items() if stores[name] == len(found)}
    recursive = isinstance(scope, (ast.FunctionDef, ast.AsyncFunctionDef)) and calls_itself(scope, enclosing)
    return ScopeFacts(
        small_literals={
            name
            for name, found in plain.items()
            if name not in grown and all(isinstance(v, (ast.Tuple, ast.List)) and v.elts and is_bounded_iterable(v) for v in found)
        },
        lists={name for name, found in plain.items() if all(is_list_value(v) for v in found)},
        hashed=hashed,
        views={name for name, found in values.items() if any(isinstance(v, ast.Call) and call_name(v.func) == "memoryview" for v in found)},
        arrays={name for name, found in values.items() if any(map(arrays.is_array_module_call, found))} | array_parameters(scope),
        immutable={name: rule for name, found in values.items() if (rule := immutable_growth_rule(found[0], is_local=True))},
        index_names=index_names,
        top_k_sorts={
            found[0]
            for name, found in plain.items()
            if len(found) == 1 and arrays.sorts_everything(found[0]) and 0 < loads[name] == top_k_reads[name]
        },
        recursive_parameters={arg.arg for arg in calls.all_parameters(scope)} if recursive else set(),
        closures=closures,
    )


class PythonVisitor(ast.NodeVisitor):
    def __init__(self, path: str, tree: ast.Module) -> None:
        self.path = path
        nodes = list(ast.walk(tree))  # one walk for every fact about the whole file
        self.set_returning = set_returning_functions(nodes)
        self.immutable_attributes = immutable_attributes(nodes)
        self.imports = calls.imported_names(nodes)
        self.in_async = False  # directly inside an `async def`, where a blocking call stops the event loop
        self.leaving_loop = False  # inside a `return` or `raise`: evaluated once, whatever the loop
        self.findings: list[Finding] = []
        self.loops: list[LoopFrame] = []
        self.scopes: list[str] = []
        self.constant_time_names = module_constant_time_names(tree)
        self.constant_time_attrs = constant_time_attributes(nodes)
        self.per_element_lambdas: set[ast.Lambda] = set()
        # Calls that run once per page or leave the loop (`return await ...`), not once per element.
        self.single_shot: set[ast.AST] = set()
        self.numba_compilers = arrays.numba_compilers(nodes)
        self.reported_uncached_jit = False
        self.function_depth = 0
        self.scopes_compiling_jit: set[str] = set()
        self.stored_for_reuse: set[ast.AST] = set()  # `KERNELS[key] = numba.njit(f)` or a `global` name: compiled once, kept
        self.names_by_value: dict[ast.AST, set[str]] = {}  # the names each value inside a loop goes to
        self.global_names: set[str] = set()
        self.compiled = path.endswith((".pyx", ".pxi"))  # inside Cython or numba code, where a loop per element is fine
        self.in_element_loop = False  # inside a loop already reported as array-element-loop
        self.memoized = False  # inside a function that runs once per distinct arguments (`@functools.cache`)

    @property
    def depth(self) -> int:
        return sum(frame.counts for frame in self.loops)

    def add(self, node: ast.AST, kind: str, depth: int | None = None) -> None:
        function = ".".join(self.scopes) or MODULE_SCOPE
        self.findings.append(Finding(self.path, getattr(node, "lineno", 1), function, kind, max(1, depth or self.depth), "high"))

    def open_targets(self) -> set[str]:
        return {target for frame in self.loops for target in frame.targets}

    def changing_names(self, names: set[str]) -> set[str]:
        """Those of `names` with another value on each iteration: `node` in `while node: ...; node = parent[node]` too."""
        return {name for name in names if any(name in frame.changing for frame in self.loops)}

    def is_derived(self, node: ast.AST) -> bool:
        """True when `node` comes from an enclosing loop's element, so walking it is not a cross product.

        `row.cells`, `graph[node]`, `index.get(key, [])` and `read_rows(path)` all qualify; `range(i + 1, n)`
        doesn't (that's the pairwise pattern, which is quadratic)."""
        targets = self.open_targets()
        if not targets:
            return False
        if root_name(node) in targets:
            return True
        if isinstance(node, ast.Subscript):
            # `xs[i + 1:]` / `xs[:i]` walk the rest of the collection (pairwise, quadratic); `xs[i:i + size]` is a chunk.
            if isinstance(node.slice, ast.Slice) and (node.slice.lower is None or node.slice.upper is None):
                return False
            return bool(names_in(node.slice) & targets)
        if isinstance(node, ast.Call) and call_name(node.func) != "range":
            arguments = [*node.args, *(kw.value for kw in node.keywords)]
            return any(root_name(arg) in targets or bool(names_in(arg) & targets) for arg in arguments)
        return False

    def holds_iteration_data(self, node: ast.AST) -> bool:
        """`rows = await load(page)` then `for row in rows`: each iteration walks its own data, not a shared collection."""
        fresh = {name for frame in self.loops for name in frame.fresh}
        if isinstance(node, ast.Call) and call_name(node.func) == "range":
            # `range(indptr[i], indptr[i + 1])` walks one group; `range(i + 1, n)` walks the rest (pairwise).
            own = fresh | self.open_targets()
            if len(node.args) == 1 and not isinstance(node.args[0], (ast.Name, ast.BinOp)):
                size = node.args[0]  # `range(len(row))`, `range(row.shape[0])`, `range(lengths[i])`; `range(i)` is pairwise
                measured = size.args[0] if isinstance(size, ast.Call) and call_name(size.func) == "len" else size
                return self.is_derived(measured) or self.holds_iteration_data(measured)
            return len(node.args) > 1 and all(names_in(bound) & own for bound in node.args[:2])
        return root_name(node) in fresh or (isinstance(node, ast.Subscript) and bool(names_in(node.slice) & fresh))

    def is_advancing_pointer(self, loop: ast.While) -> bool:
        """`while times[i] <= now: i += 1` inside a loop that never resets `i`: O(n + m) over both loops."""
        moved = names_in(loop.test) & stored_names(loop.body)
        return bool(moved) and not moved & (stored_names(self.loops[-1].body, skip=loop) | self.loops[-1].targets)

    def rebuilds_shared_collection(self, node: ast.AST) -> bool:
        """`x in set(ys)`: every test copies and hashes `ys` again, which costs more than searching it."""
        return (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id in COPYING_CONSTRUCTORS
            and len(node.args) == 1
            and not self.is_small_collection(node.args[0])
            and not self.holds_iteration_data(node.args[0])
        )

    def is_small_collection(self, node: ast.AST) -> bool:
        """`(0, 1)`, `range(3)` or `sides` after `sides = ("left", "right")`: walking it doesn't grow with input."""
        return is_bounded_iterable(node) or (isinstance(node, ast.Name) and node.id in self.facts.small_literals)

    def crosses_collections(self, iterable: ast.AST | None) -> bool:
        """`combinations(xs, 2)` and `product(xs, ys)`, unless at most one of the collections grows with input."""
        if not isinstance(iterable, ast.Call) or call_name(iterable.func) not in CROSS_ITERATORS or not iterable.args:
            return False
        if call_name(iterable.func) != "product":
            return not self.is_small_collection(iterable.args[0])
        growing = sum(not self.is_small_collection(arg) for arg in iterable.args)
        return growing > 1 or (growing == 1 and any(keyword.arg == "repeat" for keyword in iterable.keywords))

    def is_constant_time(self, node: ast.AST) -> bool:
        if self.rebuilds_shared_collection(node):
            return False
        if is_constant_time_value(node, self.set_returning) or self.is_small_collection(node):
            return True
        if isinstance(node, ast.Name):
            if node.id in self.constant_time_names:
                return True
            return (is_hashed_name(node.id) or node.id in self.facts.hashed) and node.id not in self.facts.lists
        if isinstance(node, ast.Attribute):
            # Attributes are matched by name alone (`self.seen`, `context.render_lines`): fields of this file's classes.
            return node.attr in self.constant_time_attrs or is_hashed_name(node.attr)
        return False

    # -- scopes ------------------------------------------------------------

    def visit_Module(self, node: ast.Module) -> None:
        self.facts = scope_facts(node)
        self.generic_visit(node)

    def visit_FunctionDef(self, node: ast.FunctionDef | ast.AsyncFunctionDef) -> None:
        # A nested def's body runs when called, not once per iteration of the loop that defines it.
        outer_loops, self.loops = self.loops, []
        outer_names = self.constant_time_names
        params = calls.all_parameters(node)
        self.constant_time_names = outer_names | {arg.arg for arg in params if is_constant_time_annotation(arg.annotation)}
        self.check_jit_decorators(node)
        outer_facts, self.facts = self.facts, scope_facts(node, self.scopes[-1] if self.scopes else "")
        outer_async, self.in_async = self.in_async, isinstance(node, ast.AsyncFunctionDef)
        outer_leaving, self.leaving_loop = self.leaving_loop, False
        cached = has_cache_decorator(node)
        outer_memoized, self.memoized = self.memoized, self.memoized or cached
        outer_compiled = self.compiled
        self.compiled = (
            outer_compiled
            or element_loops.is_compiled(node)
            or any(arrays.is_compiler(decorator, self.numba_compilers) for decorator in node.decorator_list)
        )
        self.scopes.append(node.name)
        if self.facts.recursive_parameters and not cached:
            repeated = calls.find_repeated_subproblem(node)
            if repeated is not None:
                self.add(repeated, "exponential-recursion")
        self.function_depth += 1
        for child in ast.iter_child_nodes(node):
            if child not in node.decorator_list:
                self.visit(child)
        self.scopes.pop()
        self.in_async, self.leaving_loop = outer_async, outer_leaving
        self.memoized, self.compiled = outer_memoized, outer_compiled
        self.facts = outer_facts
        self.constant_time_names = outer_names
        self.loops = outer_loops
        self.function_depth -= 1

    def add_jit_compiled_per_call(self, node: ast.AST) -> None:
        """Once per enclosing function: its kernels move to module level together."""
        scope = ".".join(self.scopes)
        if not self.memoized and scope not in self.scopes_compiling_jit:
            self.scopes_compiling_jit.add(scope)
            self.add(node, "jit-compile-per-call")

    def check_jit_decorators(self, node: ast.FunctionDef | ast.AsyncFunctionDef) -> None:
        for decorator in node.decorator_list:
            if not arrays.is_compiler(decorator, self.numba_compilers):
                continue
            if self.function_depth:
                self.add_jit_compiled_per_call(decorator)
            elif arrays.compiles_without_cache(decorator) and not self.reported_uncached_jit:
                self.reported_uncached_jit = True  # one fix covers the file; a finding per kernel would bury the rest
                self.add(decorator, "jit-without-cache")

    visit_AsyncFunctionDef = visit_FunctionDef

    def visit_ClassDef(self, node: ast.ClassDef) -> None:
        self.scopes.append(node.name)
        self.generic_visit(node)
        self.scopes.pop()

    def visit_Lambda(self, node: ast.Lambda) -> None:
        outer_async, self.in_async = self.in_async, False  # often handed to a thread
        self.visit_lambda_body(node)
        self.in_async = outer_async

    def visit_lambda_body(self, node: ast.Lambda) -> None:
        if node not in self.per_element_lambdas:
            self.generic_visit(node)
            return
        params = calls.all_parameters(node)
        names = {param.arg for param in params}
        self.loops.append(LoopFrame("lambda", names, True, changing=names))
        self.generic_visit(node)
        self.loops.pop()

    # -- loops -------------------------------------------------------------

    def enter_loop(
        self, node: ast.AST, kind: str, iterable: ast.AST | None, target: ast.AST | None, condition: ast.AST | None = None
    ) -> None:
        targets = names_in(target) if target else set()
        described_by = targets | identifiers(iterable if iterable is not None else condition)
        retry = any(is_retry_name(name) for name in described_by)
        bounded = iterable is not None and self.is_small_collection(iterable)
        if iterable is not None:
            follows_outer_loop = self.is_derived(iterable) or self.holds_iteration_data(iterable)
        else:
            follows_outer_loop = bool(self.loops) and isinstance(node, ast.While) and self.is_advancing_pointer(node)
        counts = not (retry or bounded or follows_outer_loop)
        batched = any(is_batch_name(name) for name in targets) or iterates_batches(iterable)
        crossed = self.crosses_collections(iterable)
        if counts and (self.depth or crossed):
            self.add(node, "nested-loop", self.depth + 1 + crossed)
        if isinstance(iterable, ast.Call) and call_name(iterable.func) in ROW_ITERATORS:
            self.add(node, "dataframe-row-loop", self.depth + 1)
        per_item = kind != "while" and not (batched or retry or bounded)
        body = node.body if isinstance(node, (ast.For, ast.AsyncFor, ast.While)) else []
        changing = targets | stored_names(body)
        self.loops.append(
            LoopFrame(
                kind,
                targets,
                counts,
                per_item,
                body=body,
                changing=changing,
                iterable=iterable,
                closures=self.facts.closures,
                imports=self.imports,
            )
        )

    def in_per_item_loop(self) -> bool:
        return any(frame.per_item for frame in self.loops)

    def visit_For(self, node: ast.For | ast.AsyncFor) -> None:
        self.visit(node.iter)  # evaluated once, in the enclosing scope
        if not (self.compiled or self.in_element_loop or self.is_small_collection(node.iter)):
            self.in_element_loop = element_loops.fills_array_by_element(node, self.facts.arrays, self.is_constant_time)
            if self.in_element_loop:
                self.add(node, "array-element-loop", self.depth + 1)
                self.visit_loop_body(node)
                self.in_element_loop = False
                return
        self.visit_loop_body(node)

    def visit_loop_body(self, node: ast.For | ast.AsyncFor) -> None:
        self.enter_loop(node, "for", node.iter, node.target)
        for child in node.body:
            self.visit(child)
        self.loops.pop()
        for child in node.orelse:
            self.visit(child)

    visit_AsyncFor = visit_For

    def visit_While(self, node: ast.While) -> None:
        self.enter_loop(node, "while", None, None, condition=node.test)
        self.visit(node.test)
        for child in node.body:
            self.visit(child)
        self.loops.pop()
        for child in node.orelse:
            self.visit(child)

    def visit_comprehension_node(self, node: ast.ListComp | ast.SetComp | ast.DictComp | ast.GeneratorExp) -> None:
        outer_leaving, self.leaving_loop = self.leaving_loop, False
        # Each `for` clause is its own loop level: `[x for a in A for b in B]` is O(|A|*|B|).
        for generator in node.generators:
            self.visit(generator.iter)
            self.enter_loop(generator.iter, "comprehension", generator.iter, generator.target)
            for condition in generator.ifs:
                self.visit(condition)
        for child in (node.key, node.value) if isinstance(node, ast.DictComp) else (node.elt,):
            self.visit(child)
        del self.loops[-len(node.generators) :]
        self.leaving_loop = outer_leaving

    visit_ListComp = visit_SetComp = visit_DictComp = visit_GeneratorExp = visit_comprehension_node

    # -- statements and expressions -----------------------------------------

    def visit_Global(self, node: ast.Global) -> None:
        self.global_names |= set(node.names)

    def visit_Assign(self, node: ast.Assign) -> None:
        if any(isinstance(t, ast.Subscript) or (isinstance(t, ast.Name) and t.id in self.global_names) for t in node.targets):
            self.stored_for_reuse.add(node.value)
        names = {t.id for t in node.targets if isinstance(t, ast.Name)}
        if self.depth:
            target = node.targets[0]
            innermost = self.loops[-1]
            # `cells = row.cells` above, or the loop's own `row.cells`: what it holds belongs to this iteration.
            this_iteration = innermost.fresh | innermost.targets
            if (rebuilds_itself(target, node.value) and root_name(target) not in this_iteration) or appends_row(target):
                self.add(node, "quadratic-accumulation")
            elif self.rebuilds_set(target, node.value):
                self.add(node, "invariant-work-in-loop", self.depth + 1)
            elif any(
                drops_first_elements(name, value, in_while=innermost.kind == "while") and root_name(name) not in this_iteration | self.facts.views
                for name, value in assigned_pairs(target, node.value)
            ):
                self.add(node, "list-shift-in-loop")
        if self.loops and self.is_derived(node.value):
            # `row = matrix[i]`, `batch = items[i:i + size]`: walking it later is part of this iteration.
            self.loops[-1].targets |= names
        if self.loops:
            frame = self.loops[-1]
            if not any(is_slice_of(name, node.value) for name in names):  # `ids = ids[n:]` goes on with the old value
                (frame.restarted if isinstance(node.value, ast.Constant) else frame.fresh).update(names)
            self.names_by_value[node.value] = names
        if self.depth and names & self.facts.index_names and arrays.compares_array_with_key(node.value, self.changing_names(names_in(node.value))):
            self.add(node, "mask-scan-in-loop")
        if node.value in self.facts.top_k_sorts:
            self.add(node, "full-sort-for-top-k")
        if any(is_batch_name(name) for name in names):
            self.mark_single_shot(node.value)
        if is_constant_time_value(node.value, self.set_returning):
            self.constant_time_names = self.constant_time_names | names
        else:
            self.constant_time_names = self.constant_time_names - names
        self.generic_visit(node)

    def rebuilds_set(self, target: ast.AST, value: ast.AST) -> bool:
        """`blocked = set(ids)` with the same `ids` every time. A copy the body then changes is needed."""
        if not (isinstance(target, ast.Name) and isinstance(value, ast.Call) and isinstance(value.func, ast.Name) and len(value.args) == 1):
            return False
        changes_copy = any(target.id in frame.mutated for frame in self.loops)
        builds_set = value.func.id in {"set", "frozenset"} and not self.is_small_collection(value.args[0])
        return builds_set and not changes_copy and self.is_invariant(value.args[0])

    def visit_AugAssign(self, node: ast.AugAssign) -> None:
        if self.depth and isinstance(node.op, ast.Add):
            rule = ""
            if isinstance(node.target, ast.Name) and node.target.id not in self.loops[-1].fresh | self.loops[-1].restarted:
                rule = self.facts.immutable.get(node.target.id, "")
            elif isinstance(node.target, ast.Attribute) and not self.is_derived(node.target) and root_name(node.target) not in self.loops[-1].fresh:
                rule = self.immutable_attributes.get(node.target.attr, "")
            if rule:
                self.add(node, rule)
        self.generic_visit(node)

    def visit_Delete(self, node: ast.Delete) -> None:
        for target in node.targets:
            if self.depth and isinstance(target, ast.Subscript) and is_zero(target.slice) and not self.is_derived(target.value):
                self.add(node, "list-shift-in-loop")
        self.generic_visit(node)

    def visit_AnnAssign(self, node: ast.AnnAssign) -> None:
        if isinstance(node.target, ast.Name):
            constant_time = is_constant_time_annotation(node.annotation) or (
                node.value is not None and is_constant_time_value(node.value, self.set_returning)
            )
            if constant_time:
                self.constant_time_names = self.constant_time_names | {node.target.id}
            else:
                self.constant_time_names = self.constant_time_names - {node.target.id}
        self.generic_visit(node)

    def mark_single_shot(self, value: ast.AST | None) -> None:
        if value is not None:
            self.single_shot.add(value)
            if isinstance(value, ast.Await):
                self.single_shot.add(value.value)

    def visit_Return(self, node: ast.Return) -> None:
        self.mark_single_shot(node.value)
        self.visit_exit(node)

    def visit_exit(self, node: ast.Return | ast.Raise) -> None:
        # The function's own loops end here, but `return [f(x) for x in xs]` opens new ones, visited with their frames.
        outer, self.leaving_loop = self.leaving_loop, True
        self.generic_visit(node)
        self.leaving_loop = outer

    visit_Raise = visit_exit

    def visit_Compare(self, node: ast.Compare) -> None:
        if calls.builds_all_to_read_one(node):
            self.add(node, "full-scan-for-first")
        searched = [comparator for op, comparator in zip(node.ops, node.comparators) if isinstance(op, (ast.In, ast.NotIn))]
        if any(map(calls.lists_keys_to_find_one, searched)):
            self.add(node, "key-list-for-lookup")
        elif self.depth:
            for op, comparator in zip(node.ops, node.comparators):
                # `"role" in payload` looks up a key or a substring: nobody searches a list for one literal per iteration.
                if not isinstance(op, (ast.In, ast.NotIn)) or is_string_literal(node.left):
                    continue
                if not self.is_constant_time(comparator) and not self.is_derived(comparator):
                    self.add(node, "membership-in-loop")
                    break
        self.generic_visit(node)

    def visit_Subscript(self, node: ast.Subscript) -> None:
        copied = calls.copied_to_read_one_end(node)
        # `self.blocks` keeps growing between calls, so a method that copies it is a loop too.
        if calls.builds_all_to_read_one(node) or (copied is not None and (self.depth or root_name(copied) == "self")):
            self.add(node, "full-scan-for-first")
        if self.depth and isinstance(node.value, ast.Attribute) and node.value.attr in ROW_ACCESSORS and self.picks_one_row(node):
            self.add(node, "dataframe-row-loop")
        if self.depth and arrays.compares_array_with_key(node.slice, self.changing_names(names_in(node.slice))):
            self.add(node, "mask-scan-in-loop")
        elif arrays.looks_up_parameter(node.slice, self.facts.recursive_parameters):
            self.add(node, "mask-scan-in-loop")
        if isinstance(node.ctx, ast.Load) and arrays.keeps_top_k(node.slice) and arrays.sorts_everything(node.value):
            self.add(node, "full-sort-for-top-k")
        self.generic_visit(node)

    def visit_Attribute(self, node: ast.Attribute) -> None:
        if self.depth and node.attr in arrays.SPARSE_ROW_ATTRIBUTES and self.picks_shared_element(node.value):
            self.add(node, "sparse-convert-in-loop")
        self.generic_visit(node)

    def picks_shared_element(self, node: ast.AST) -> bool:
        """`graph[i]`, where `graph` is the same on every iteration and `i` is the loop's element."""
        targets = self.changing_names(names_in(node))
        return isinstance(node, ast.Subscript) and root_name(node) not in targets and bool(names_in(node.slice) & targets)

    def picks_one_row(self, node: ast.Subscript) -> bool:
        """`df.iloc[i]` or `df.iloc[i, 0]`; `df.iloc[:, i]` is a column and `df.iloc[i:j]` a block."""
        row = node.slice.elts[0] if isinstance(node.slice, ast.Tuple) and node.slice.elts else node.slice
        return not isinstance(row, ast.Slice) and bool(names_in(row) & self.open_targets()) and not self.is_derived(node.value)

    def visit_Await(self, node: ast.Await) -> None:
        grouped = isinstance(node.value, ast.Call) and call_name(node.value.func) in BATCH_AWAIT_NAMES
        intended = node in self.single_shot or any(is_sequential_name(scope) for scope in self.scopes)
        if self.in_per_item_loop() and not grouped and not intended:
            self.add(node, "await-in-loop")
        self.generic_visit(node)

    def visit_Call(self, node: ast.Call) -> None:
        name = call_name(node.func)
        if self.depth:
            self.check_call_in_loop(node, name)
            self.check_array_call_in_loop(node, name)
            self.check_repeated_result(node)
        if self.in_async and calls.imported_path(node.func, self.imports) in calls.BLOCKING_CALLS:
            self.add(node, "blocking-call-in-async")
        if calls.builds_all_to_read_one(node):
            self.add(node, "full-scan-for-first")
        if joins_by_adding(node, name):
            self.add(node, "quadratic-accumulation", self.depth + 1)
        if arrays.stacks_to_reduce(node):
            self.add(node, "stack-to-reduce")
        if self.function_depth and node not in self.stored_for_reuse and arrays.compiles_function(node, self.numba_compilers):
            self.add_jit_compiled_per_call(node)
        if name == "apply" and any(
            kw.arg == "axis" and isinstance(kw.value, ast.Constant) and kw.value.value in (1, "columns") for kw in node.keywords
        ):
            self.add(node, "dataframe-row-loop", self.depth + 1)
        if name in KEY_FUNCTION_CALLS:
            self.per_element_lambdas |= {kw.value for kw in node.keywords if kw.arg == "key" and isinstance(kw.value, ast.Lambda)}
        if name in {"map", "filter"} and isinstance(node.func, ast.Name) and node.args and isinstance(node.args[0], ast.Lambda):
            self.per_element_lambdas.add(node.args[0])
        self.generic_visit(node)

    def check_call_in_loop(self, node: ast.Call, name: str) -> None:
        receiver = node.func.value if isinstance(node.func, ast.Attribute) else None
        subject = receiver if receiver is not None else (node.args[0] if node.args else None)
        derived = subject is not None and self.is_derived(subject)
        if name in {"sorted", "sort"} and not derived:
            self.add(node, "sort-in-loop")
        if name in {"filter", "map"} and receiver is None and len(node.args) > 1 and not self.is_derived(node.args[1]):
            self.add(node, "repeated-scan")
        if name in DEEP_COPY_NAMES:
            self.add(node, "deep-copy-in-loop")
        handles_batch = any(is_batch_name(arg) for arg in identifiers(node, include_callee=False))
        queries = is_query_call(node, name) or self.is_row_query(node, name)
        if queries and self.in_per_item_loop() and node not in self.single_shot and not handles_batch:
            self.add(node, "io-or-query-in-loop")
        if receiver is None or derived:
            return
        if name in {"pop", "insert"} and node.args and is_zero(node.args[0]):
            self.add(node, "list-shift-in-loop")
        elif name in {"index", "count", "remove"} and node.args and not is_string_literal(node.args[0]):
            if not self.is_constant_time(receiver) and not is_string_literal(receiver):
                self.add(node, "membership-in-loop")

    def is_row_query(self, node: ast.Call, name: str) -> bool:
        """`user.save()` or `user.orders.filter(status="open")`, where `user` is the loop's element."""
        receiver = node.func.value if isinstance(node.func, ast.Attribute) else None
        if root_name(receiver) not in self.open_targets():
            return False
        if name in ROW_WRITES:
            return isinstance(receiver, ast.Name) and not node.args
        return name in RELATION_QUERIES and isinstance(receiver, ast.Attribute) and bool(node.keywords)

    def check_repeated_result(self, node: ast.Call) -> None:
        """Calls that give the same result, or an equivalent object, on every iteration."""
        path = calls.imported_path(node.func, self.imports)
        if self.in_per_item_loop() and not self.leaving_loop:
            shared = path in calls.SHARED_CLIENTS or calls.is_connect_function(path)
            if path in calls.EXECUTORS or (shared and not self.changing_names(names_in(node))):
                self.add(node, "construct-in-loop")
        collection = calls.aggregated_collection(node)
        parses = calls.is_parser(path) and bool(node.args) and self.could_parse_once(node)
        if parses or (collection is not None and not self.is_small_collection(collection) and self.is_invariant(collection)):
            self.add(node, "invariant-work-in-loop", self.depth + 1)

    def could_parse_once(self, node: ast.Call) -> bool:
        """False for a `while` that reads a file until it changes, and for `config = json.loads(raw)` when each iteration edits its copy."""
        names = self.names_by_value.get(node, set())
        edits_copy = any(names & frame.edited for frame in self.loops)
        arguments = [*node.args, *(keyword.value for keyword in node.keywords)]
        return self.in_per_item_loop() and not edits_copy and all(map(self.is_invariant, arguments))

    def is_invariant(self, node: ast.AST) -> bool:
        """`node` has the same value on every iteration of the innermost loop, which doesn't end here."""
        if self.leaving_loop or not calls.is_pure(node):
            return False
        read = calls.paths_read(node)
        return not self.changing_names(read) and not any(read & frame.mutated or frame.changes_elements(node) for frame in self.loops)

    def check_array_call_in_loop(self, node: ast.Call, name: str) -> None:
        targets = self.changing_names(names_in(node))
        receiver = node.func.value if isinstance(node.func, ast.Attribute) else None
        mask = arrays.mask_operand(node)
        shared_operand = any(not names_in(arg) & targets for arg in node.args[:2])
        if mask is not None and arrays.compares_array_with_key(mask, targets) and not arrays.tests_equality(node, mask):
            self.add(node, "mask-scan-in-loop")
        elif arrays.calls_array_function(node, arrays.SET_CALLS) and len(node.args) > 1 and shared_operand:
            self.add(node, "mask-scan-in-loop")
        if name in arrays.AGGREGATES:
            is_method = receiver is not None and not node.args and not arrays.calls_array_function(node, arrays.AGGREGATES)
            subject = receiver if is_method else (node.args[0] if node.args else None)
            bound = arrays.open_ended_slice_bound(subject) if subject is not None else None
            if bound is not None and names_in(bound) & targets and root_name(subject) not in targets:
                self.add(node, "prefix-rescan-in-loop")
        if receiver is None or node.args:
            return
        if name in arrays.SPARSE_CONVERSIONS and not self.is_derived(receiver) and not self.holds_iteration_data(receiver):
            self.add(node, "sparse-convert-in-loop")
        elif name in arrays.SCALAR_SYNC_METHODS and self.picks_shared_element(receiver):
            self.add(node, "scalar-sync-in-loop")


def rebuilds_itself(target: ast.expr, value: ast.expr) -> bool:
    """`x = x + [..]`, `s = s | {y}`, `x = [*x, y]`, `x = {**x, k: v}`, `df = pd.concat([df, row])`, `a = np.append(a, v)`."""
    grown = ast.unparse(target)

    def is_self(node: ast.AST) -> bool:
        return ast.unparse(node) == grown

    if isinstance(value, ast.BinOp) and isinstance(value.op, (ast.Add, ast.BitOr)) and is_self(value.left):
        return isinstance(value.right, (ast.List, ast.ListComp, ast.Tuple, ast.Set, ast.SetComp, ast.Dict, ast.DictComp))
    if isinstance(value, (ast.List, ast.Tuple, ast.Set)):
        return any(isinstance(e, ast.Starred) and is_self(e.value) for e in value.elts)
    if isinstance(value, ast.Dict):
        return any(key is None and is_self(val) for key, val in zip(value.keys, value.values))
    if isinstance(value, ast.Call) and call_name(value.func) in ACCUMULATING_CALLS:
        if isinstance(value.func, ast.Attribute) and is_self(value.func.value):
            return True
        args = [e for a in value.args for e in (a.elts if isinstance(a, (ast.List, ast.Tuple)) else [a])]
        return any(is_self(a) for a in args)
    return False


def appends_row(target: ast.AST) -> bool:
    """`df.loc[len(df)] = row`: pandas copies the whole frame to add one row."""
    return (
        isinstance(target, ast.Subscript)
        and isinstance(target.value, ast.Attribute)
        and target.value.attr == "loc"
        and ast.unparse(target.slice) == f"len({ast.unparse(target.value.value)})"
    )


def assigned_pairs(target: ast.AST, value: ast.AST) -> list[tuple[ast.AST, ast.AST]]:
    """`chunk, data = data[:n], data[n:]` gives each name its own value."""
    if isinstance(target, ast.Tuple) and isinstance(value, ast.Tuple) and len(target.elts) == len(value.elts):
        return list(zip(target.elts, value.elts))
    return [(target, value)]


def is_slice_of(name: str, value: ast.AST) -> bool:
    return isinstance(value, ast.Subscript) and isinstance(value.slice, ast.Slice) and ast.unparse(value.value) == name


def drops_first_elements(target: ast.AST, value: ast.AST, *, in_while: bool) -> bool:
    """`xs = xs[1:]` copies everything that is left; `ids = ids[5000:]` drops a batch, `xs = xs[-n:]` keeps the last few.

    `data = data[size:]` takes one piece after another only in a `while`."""
    if not is_slice_of(ast.unparse(target), value):
        return False
    start = value.slice.lower
    if start is None or value.slice.upper is not None or value.slice.step is not None:
        return False
    if isinstance(start, ast.Constant):
        return isinstance(start.value, int) and start.value <= FRONT_DROP_LIMIT  # `df["2024-01-01":]` slices by label
    return in_while and not isinstance(start, ast.UnaryOp)


def joins_by_adding(node: ast.Call, name: str) -> bool:
    """`sum(lists, [])` and `reduce(lambda a, b: a + b, lists, [])`: each addition copies the result so far."""
    collections = (ast.List, ast.Tuple)
    if name == "sum" and isinstance(node.func, ast.Name):
        return any(isinstance(start, collections) for start in [*node.args[1:], *(keyword.value for keyword in node.keywords)])
    if name == "reduce" and len(node.args) == 3 and isinstance(node.args[2], collections):
        combine = node.args[0]
        adds = isinstance(combine, ast.Lambda) and isinstance(combine.body, ast.BinOp)
        return adds or called_name(combine) in {"add", "concat"}
    return False


def is_query_call(node: ast.Call, name: str) -> bool:
    lowered = name.lower()
    if lowered in IO_CALL_NAMES:
        return True
    receiver = receiver_name(node.func)
    words = name_tokens(receiver)
    names_client = receiver in EXACT_CLIENT_RECEIVERS
    if lowered in STRONG_QUERY_NAMES:
        return names_client or bool(CLIENT_RECEIVER_HINTS & {*words, receiver.lower()}) or (bool(node.args) and is_string_literal(node.args[0]))
    # `get` and `filter` exist on dicts and lists too, so the client must be what the name is, not what it's about:
    # `user_repository.get(id)`, but not `repository_data.get("name")`.
    return lowered in GENERIC_QUERY_NAMES and (names_client or bool(CLIENT_RECEIVER_HINTS & {*words[-1:], receiver.lower()}))


def scan_python_tree(path: str, tree: ast.Module) -> list[Finding]:
    visitor = PythonVisitor(path, tree)
    visitor.visit(tree)
    return visitor.findings
