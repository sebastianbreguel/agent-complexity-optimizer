"""The rule catalog: every pattern the linter reports, with the fix, an example and the trap to check.

Single source for the report text, `--rules`, `--explain RULE` and docs/rules.md.
"""

from dataclasses import dataclass

SEVERITY_ORDER = {"high": 0, "medium": 1, "info": 2}


@dataclass(frozen=True)
class Rule:
    severity: str
    weight: int  # relative cost of the pattern; ranking multiplies it by loop depth and confidence
    message: str
    suggestion: str
    example_language: str = "python"  # of `bad` and `good`
    bad: str = ""
    good: str = ""
    trap: str = ""  # what silently changes when the fix is applied without looking
    merged_fixes: tuple[str, ...] = ()  # pull requests merged upstream that fixed this pattern


RULES = {
    "io-or-query-in-loop": Rule(
        "high",
        8,
        "Database/API call inside a loop (possible N+1).",
        "Batch or preload (bulk fetch by IDs, join, dataloader) while preserving auth, filters, ordering, and error handling.",
        example_language="javascript",
        bad="for (const id of ids) {\n  users.push(await db.user.findUnique({ where: { id } }));\n}",
        good="const users = await db.user.findMany({ where: { id: { in: ids } } });",
        trap="A bulk query returns rows in its own order and silently omits missing ids; re-key by id if callers rely on either.",
    ),
    "await-in-loop": Rule(
        "high",
        7,
        "Sequential await inside a for loop: each iteration waits for the previous one.",
        "If iterations are independent, run them together (Promise.all / asyncio.gather) with a concurrency limit; "
        "keep it sequential when order, transactions, or rate limits require it.",
        bad="for url in urls:\n    pages.append(await fetch(url))",
        good="async with asyncio.TaskGroup() as group:\n    tasks = [group.create_task(limited_fetch(url)) for url in urls]",
        trap="Unbounded concurrency moves the bottleneck to the server or trips a rate limit; always set a limit.",
    ),
    "quadratic-accumulation": Rule(
        "high",
        6,
        "Collection copied on every iteration (spread / concat / pd.concat into itself): O(n^2) total.",
        "Mutate one accumulator (push, append, assign a key), or collect the parts and concatenate once after the loop.",
        bad="for row in rows:\n    ids = np.vstack([ids, row])",
        good="ids = np.vstack(rows)",
        trap="np.vstack([]) raises while the loop version returned the empty initial array: keep the empty case and its dtype.",
        merged_fixes=("scikit-learn-contrib/fastcan#242",),
    ),
    "mask-scan-in-loop": Rule(
        "high",
        6,
        "Whole array compared with one key per iteration (`arr[keys == key]`): O(n * keys).",
        "Group once before the loop: a stable argsort plus searchsorted, np.bincount for counts and sums, a lookup array, or groupby.",
        bad='for cluster in clusters:\n    children = tree["child"][tree["parent"] == cluster]',
        good='order = np.argsort(tree["parent"], kind="stable")\nparents = tree["parent"][order]\n'
        'starts = np.searchsorted(parents, clusters, side="left")\nends = np.searchsorted(parents, clusters, side="right")\n'
        'for start, end in zip(starts, ends):\n    children = tree["child"][order[start:end]]',
        trap="The sort must be stable to keep the row order inside each group; keys with no rows must still yield an empty group.",
        merged_fixes=(
            "TutteInstitute/fast_hdbscan#95",
            "TutteInstitute/fast_hdbscan#96",
            "TutteInstitute/fast_hdbscan#108",
            "scikit-learn-contrib/hdbscan#708",
            "scikit-learn-contrib/hdbscan#723",
            "lmcinnes/umap#1272",
        ),
    ),
    "array-element-loop": Rule(
        "medium",
        4,
        "Array filled one element at a time from Python: every read and write crosses into C and back.",
        "Write it as one array operation: arithmetic on whole arrays, a lookup array for remaps, np.where for branches, np.add.at or np.bincount for sums.",
        bad="for i in range(len(values)):\n    out[i] = values[i] * weights[i]",
        good="out[:] = values * weights",
        trap="`out[idx] += x` with repeated indices keeps only the last one: use np.add.at or np.bincount. Whole-array math also needs the temporary memory.",
    ),
    "prefix-rescan-in-loop": Rule(
        "high",
        5,
        "Aggregate over a prefix or suffix (`sum(xs[:i])`) recomputed on every iteration: O(n^2).",
        "Keep a running value, or build the cumulative array once (np.cumsum, itertools.accumulate) and index it.",
        bad="for i in range(len(skipped)):\n    offset[i] = skipped[:i].sum()",
        good="offset = np.cumsum(skipped) - skipped",
        trap="Floating-point sums can differ in the last bits, and cumsum of small integer dtypes may widen or overflow differently.",
        merged_fixes=("scikit-learn-contrib/hdbscan#716",),
    ),
    "nested-loop": Rule(
        "medium",
        4,
        "Loop over an independent collection inside another loop, or over every pair (combinations, product): O(n*m) or worse.",
        "Index the inner collection once (map/set/grouping), or use sort + two pointers / sweep line for pairwise work.",
        bad="for order in orders:\n    for user in users:\n        if user.id == order.user_id:\n            order.user = user",
        good="user_by_id = {user.id: user for user in users}\nfor order in orders:\n    order.user = user_by_id.get(order.user_id)",
        trap="With duplicate keys the loop kept the last (or, with break, the first) match: build the index the same way.",
    ),
    "sort-in-loop": Rule(
        "high",
        5,
        "Sort inside a loop repeats O(n log n) work on every iteration.",
        "Sort once outside the loop, keep a heap, or use binary insertion if intermediate order is needed.",
        bad="for event in events:\n    queue.append(event)\n    queue.sort()",
        good="for event in events:\n    bisect.insort(queue, event)",
        trap="A heap pops ties in another order than a stable sort; add an insertion counter to the key if ties are visible.",
    ),
    "full-sort-for-top-k": Rule(
        "medium",
        2,
        "Everything is sorted to keep only a few elements: O(n log n) where O(n) or O(n log k) is enough.",
        "min/max for one element, heapq.nsmallest/nlargest for k, np.argpartition for arrays.",
        bad="nearest = np.argsort(distances, axis=1)[:, :k]",
        good="nearest = np.argpartition(distances, k - 1, axis=1)[:, :k]  # then sort only these k",
        trap="argpartition returns the k in no order and breaks ties differently: sort them afterwards, "
        "and leave the full sort when tied neighbours change the result (umap#1273 was reverted for that).",
        merged_fixes=("lmcinnes/umap#1262", "lmcinnes/umap#1266", "lmcinnes/umap#1267"),
    ),
    "sparse-convert-in-loop": Rule(
        "medium",
        4,
        "Sparse matrix converted, or its rows sliced into new matrices, on every iteration.",
        "Convert once before the loop (`.tocsr()`), then slice `indptr`/`indices`/`data` directly instead of building `X[i]`.",
        bad="for i in range(X.shape[0]):\n    use(X[i].indices, X[i].data)",
        good="for i in range(X.shape[0]):\n    row = slice(X.indptr[i], X.indptr[i + 1])\n    use(X.indices[row], X.data[row])",
        trap="The slices are views: writing to them writes to the matrix. Check for unsorted or duplicate indices first.",
        merged_fixes=("lmcinnes/umap#1260", "lmcinnes/umap#1263", "lmcinnes/umap#1275"),
    ),
    "scalar-sync-in-loop": Rule(
        "medium",
        3,
        "Array or tensor element pulled into Python one at a time (`.item()`, `.cpu()`); on a GPU each call waits for the device.",
        "Convert once before the loop (`.tolist()`), or keep the work on the device and move the result at the end.",
        bad="for i in range(len(durations)):\n    total += durations[i].item()",
        good="total = sum(durations.tolist())",
        trap="`.tolist()` materializes everything: for a huge array of which a few elements are read, index first.",
        merged_fixes=("Neywa-Labs/mlx-audio#1252",),
    ),
    "jit-compile-per-call": Rule(
        "high",
        6,
        "numba.njit applied inside a function: every call compiles the kernel again.",
        "Define the compiled function at module level and pass what it closed over as arguments.",
        bad="def transform(X):\n    kernel = numba.njit(inner)\n    return kernel(X)",
        good="kernel = numba.njit(cache=True)(inner)\n\ndef transform(X):\n    return kernel(X)",
        trap="Leave it if the function runs once per process or its result is kept. A closure freezes captured values at compile time; as arguments they join the signature.",
        merged_fixes=("lmcinnes/umap#1331",),
    ),
    "jit-without-cache": Rule(
        "medium",
        1,
        "numba functions compiled without cache=True: every new process pays the compilation again (reported once per file).",
        "Add cache=True to the decorators, then compare the time of the first call in a fresh process.",
        bad="@numba.njit()\ndef distance(a, b): ...",
        good="@numba.njit(cache=True)\ndef distance(a, b): ...",
        trap="The cache ignores changes in functions imported from other files, and cannot store kernels that take function arguments.",
        merged_fixes=("lmcinnes/umap#1351", "lmcinnes/pynndescent#291", "TutteInstitute/toponymy#237"),
    ),
    "stack-to-reduce": Rule(
        "medium",
        2,
        "Arrays stacked into a temporary only to reduce it again (`np.dstack([a, b]).max(axis=-1)`).",
        "Use the elementwise ufunc: np.maximum(a, b, out=...), np.minimum, np.add.",
        bad="reach = np.dstack([distances, core_a, core_b]).max(axis=-1)",
        good="reach = np.maximum(distances, core_a)\nnp.maximum(reach, core_b, out=reach)",
        trap="`out=` overwrites its target; use it only on an array this function created.",
        merged_fixes=("scikit-learn-contrib/hdbscan#762",),
    ),
    "list-shift-in-loop": Rule(
        "medium",
        4,
        "Front insert/remove on an array list (pop(0), insert(0, ...), shift(), unshift(), remove(0)) inside a loop "
        "shifts every element: O(n^2).",
        "Use a deque (collections.deque, ArrayDeque, VecDeque) or iterate by index.",
        bad="while queue:\n    node = queue.pop(0)",
        good="queue = deque(queue)\nwhile queue:\n    node = queue.popleft()",
        trap="A deque has O(n) access in the middle and no slicing; check the other uses of the list.",
        merged_fixes=("lmcinnes/umap#1264", "bendlang/bend#1859", "pydantic/httpx2#1127"),
    ),
    "dataframe-row-loop": Rule(
        "medium",
        4,
        "Row-by-row pandas iteration (iterrows / itertuples / apply(axis=1)) runs Python code per row.",
        "Vectorize with column operations, merge/groupby, or np.where; itertuples is the least-bad fallback.",
        bad='for _, row in df.iterrows():\n    total += row["price"] * row["units"]',
        good='total = (df["price"] * df["units"]).sum()',
        trap="iterrows upcasts mixed rows (ints become floats) and column operations skip NaN: compare results on data with nulls.",
        merged_fixes=("scikit-learn-contrib/hdbscan#715",),
    ),
    "string-concat-in-loop": Rule(
        "medium",
        4,
        "String built with += inside a loop; immutable strings are copied on every append: O(n^2).",
        "Use StringBuilder (Java/Kotlin), StringBuilder/string.Join (C#), strings.Builder (Go), or collect parts and join once.",
        example_language="java",
        bad='for (String part : parts) { out += part + ","; }',
        good='String out = String.join(",", parts);',
        trap="The loop version leaves a trailing separator; join does not.",
    ),
    "deep-copy-in-loop": Rule(
        "medium",
        3,
        "Deep copy (deepcopy / JSON.parse(JSON.stringify(...)) / structuredClone / a C++ element taken by value) on every iteration.",
        "Copy once before the loop, copy only the fields that change, or use immutable updates on the touched path.",
        bad="for variant in variants:\n    config = copy.deepcopy(base)\n    config.name = variant",
        good="for variant in variants:\n    config = dataclasses.replace(base, name=variant)",
        trap="A shallow copy shares nested objects: confirm nobody mutates them afterwards.",
    ),
    "regex-compile-in-loop": Rule(
        "medium",
        2,
        "Regular expression compiled inside a loop (new RegExp / Pattern.compile / regexp.MustCompile).",
        "Compile it once outside the loop (module constant or field) and reuse it.",
        example_language="go",
        bad='for _, line := range lines {\n    re := regexp.MustCompile(`\\d+`)\n}',
        good="var digits = regexp.MustCompile(`\\d+`)",
        trap="A shared JavaScript regex with the g or y flag keeps lastIndex between calls.",
    ),
    "regex-compile-per-call": Rule(
        "medium",
        1,
        "Regular expression with a fixed pattern compiled on every call of the function.",
        "Compile it once: a package variable (Go), a static final field (Java), a top-level val (Kotlin), "
        "a static readonly field or [GeneratedRegex] (C#), a LazyLock (Rust).",
        example_language="go",
        bad="func normalize(name string) string {\n    separators := regexp.MustCompile(`[-_.]+`)\n"
        '    return separators.ReplaceAllString(name, "-")\n}',
        good="var separators = regexp.MustCompile(`[-_.]+`)\n\nfunc normalize(name string) string {\n"
        '    return separators.ReplaceAllString(name, "-")\n}',
        trap="A package variable compiles at every start of the program, used or not, and a wrong pattern then fails at startup. "
        "In a function that runs once there is nothing to gain.",
        merged_fixes=("anchore/syft#4926", "kubernetes/autoscaler#10853", "DataDog/datadog-agent#57213", "infiniflow/ragflow#22851"),
    ),
    "membership-in-loop": Rule(
        "medium",
        3,
        "Linear search (in / includes / indexOf / find / index / count / remove) inside a loop: O(n*m).",
        "Build a set/dict/Map once before the loop if equality semantics allow it.",
        bad="for j in range(n_features):\n    if j in skip_indices: ...",
        good="skip_set = set(skip_indices.tolist())\nfor j in range(n_features):\n    if j in skip_set: ...",
        trap="A Set compares objects by identity in JavaScript and by hash in Python; a set built inside the loop is slower than the list.",
        merged_fixes=("scikit-learn-contrib/fastcan#239",),
    ),
    "repeated-scan": Rule(
        "medium",
        3,
        "Collection scanned again (filter / map / some / count) for every element of another one: O(n*m).",
        "Precompute an index or grouping, or combine passes.",
        example_language="javascript",
        bad="users.map(u => orders.filter(o => o.userId === u.id))",
        good="const ordersByUser = Map.groupBy(orders, o => o.userId);\nusers.map(u => ordersByUser.get(u.id) ?? [])",
        trap="A missing key returns undefined where filter returned an empty array.",
    ),
    "render-derived-work": Rule(
        "medium",
        2,
        "Collection transform in a likely UI component render path (runs on every render).",
        "For large collections, memoize the derived value, derive it server-side, or virtualize the list.",
        example_language="javascript",
        bad="return rows.filter(isActive).sort(byName).map(renderRow)",
        good="const visible = useMemo(() => rows.filter(isActive).sort(byName), [rows]);",
        trap="useMemo with a dependency rebuilt on every render never hits; check the dependencies first.",
    ),
    "process-per-item": Rule(
        "medium",
        4,
        "Shell loop forks per item (`$(echo ... | sed ...)`, `$(basename ...)`, a captured function), which often costs more than the work itself.",
        "Use parameter expansion or a builtin, have your functions set a variable instead of printing, or pass the whole list to one awk/sed/xargs call.",
        example_language="bash",
        bad='while read -r path; do\n  name=$(basename "$path")\ndone < list',
        good='while read -r path; do\n  name=${path##*/}\ndone < list',
        trap="basename drops a trailing slash and ${path##*/} returns an empty string for it; "
        "keep the script's oldest supported shell in mind (macOS ships bash 3.2).",
        merged_fixes=("tw93/Mole#2106",),
    ),
    "exponential-recursion": Rule(
        "high",
        8,
        "Function calls itself twice on slightly smaller arguments without remembering results: up to O(2^n) calls.",
        "Memoize it (functools.cache, a Map keyed by the arguments) or fill a table bottom-up.",
        bad="def fib(n):\n    return n if n < 2 else fib(n - 1) + fib(n - 2)",
        good="@functools.cache\ndef fib(n):\n    return n if n < 2 else fib(n - 1) + fib(n - 2)",
        trap="A cache keeps every result alive and needs hashable arguments; deep inputs still hit the recursion limit, a table doesn't.",
    ),
    "blocking-call-in-async": Rule(
        "high",
        6,
        "Synchronous call inside an async function: every other request waits until it returns.",
        "Use the async version (asyncio.sleep, httpx.AsyncClient, fs/promises, Task.Delay) or hand it to a thread (asyncio.to_thread).",
        bad="async def handler(url):\n    page = requests.get(url)",
        good="async def handler(url):\n    page = await asyncio.to_thread(requests.get, url)",
        trap="Harmless in a script that serves nobody else meanwhile. Other tasks can now run at the await: re-check state read before it.",
    ),
    "construct-in-loop": Rule(
        "medium",
        4,
        "Connection, client, thread pool or formatter built again for every item.",
        "Build it once before the loop and reuse it: connections and TLS sessions stay open, locale and pattern data load once.",
        bad="for url in urls:\n    session = requests.Session()\n    pages.append(session.get(url))",
        good="with requests.Session() as session:\n    pages = [session.get(url) for url in urls]",
        trap="A shared session keeps cookies and headers between items, and SimpleDateFormat or a DB connection is not safe across threads.",
    ),
    "invariant-work-in-loop": Rule(
        "medium",
        4,
        "Same result computed again on every iteration (max, sum, set, a parsed file) from data the loop doesn't change: O(n*m).",
        "Compute it once before the loop and reuse the variable.",
        bad="for value in values:\n    shares.append(value / sum(values))",
        good="total = sum(values)\nfor value in values:\n    shares.append(value / total)",
        trap="Check that no call in the loop changes the data from elsewhere (`optimizer.step()`). Before the loop it also runs when the loop is empty: max([]) raises, and a missing file now fails with no items.",
    ),
    "defer-in-loop": Rule(
        "medium",
        3,
        "defer inside a loop runs when the function returns, not at the end of each iteration: files and locks pile up.",
        "Move the body to a function so its defer runs per item, or close explicitly at the end of the iteration.",
        example_language="go",
        bad="for _, path := range paths {\n    file, err := os.Open(path)\n    defer file.Close()\n}",
        good="for _, path := range paths {\n    err := process(path) // opens the file and defers its Close\n}",
        trap="A return inside the extracted function only leaves that item: pass errors back and decide whether the loop stops.",
    ),
    "render-identity-churn": Rule(
        "medium",
        3,
        "Random key, inline context value or component defined inside another: React remounts or re-renders the subtree on every render.",
        "Use a stable id as key, memoize the context value, and define components at module level.",
        example_language="javascript",
        bad="rows.map((row) => <Row key={Math.random()} row={row} />)",
        good="rows.map((row) => <Row key={row.id} row={row} />)",
        trap="Remounting also reset the row's state and focus; with a stable key that state survives. React Compiler already memoizes context values.",
    ),
    "key-list-for-lookup": Rule(
        "medium",
        2,
        "Every key copied to a list to look one up (Object.keys(o).includes(k), k in list(d.keys()), h.keys.include?(k)).",
        "Ask the map itself: Object.hasOwn(o, k), m.has(k), k in d, h.key?(k), array_key_exists(k, a).",
        example_language="javascript",
        bad="if (Object.keys(sizes).includes(size)) use(size);",
        good="if (Object.hasOwn(sizes, size)) use(size);",
        trap="Object.keys gives texts, so includes(1) was always false and hasOwn(o, 1) can be true. "
        "`k in o` also finds inherited keys, and PHP isset() says no when the value is null.",
        merged_fixes=("element-plus/element-plus#21996",),
    ),
    "full-scan-for-first": Rule(
        "medium",
        1,
        "Every element is collected only to read the first or last one, or to know whether there is any.",
        "Stop at the first match: next(...) or any(...) over a generator, next(reversed(d)) for the last key, find / findLast / some, First / Any.",
        bad="owner = [user for user in users if user.is_owner][0]",
        good="owner = next(user for user in users if user.is_owner)",
        trap="With no match the list raised IndexError and next raises StopIteration: pass a default. Nothing is saved when the match comes last.",
        merged_fixes=("pulseq/pypulseq#443",),
    ),
    "parse-error": Rule(
        "info",
        0,
        "File could not be parsed; fell back to textual scanning.",
        "Inspect manually if this file is on a hot path.",
    ),
}


def ordered_rules() -> list[str]:
    """Rule names, most expensive pattern first."""
    return sorted(RULES, key=lambda name: (SEVERITY_ORDER[RULES[name].severity], -RULES[name].weight, name))


def render_rule_list() -> str:
    width = max(map(len, RULES))
    return "\n".join(f"{name:<{width}}  {RULES[name].severity:<7} {RULES[name].message}" for name in ordered_rules())


def render_rule(name: str) -> str:
    rule = RULES[name]
    lines = [f"{name} ({rule.severity})", "", rule.message, "", f"Fix: {rule.suggestion}"]
    for title, code in (("Before", rule.bad), ("After", rule.good)):
        if code:
            lines += ["", f"{title}:", *(f"    {line}" for line in code.splitlines())]
    if rule.trap:
        lines += ["", f"Check first: {rule.trap}"]
    if rule.merged_fixes:
        lines += ["", "Merged fixes: " + ", ".join(rule.merged_fixes)]
    return "\n".join(lines)
