"""Line patterns for calls that block, repeat or overbuild. text_heuristics decides when each one applies."""

import re

from .line_expressions import IDENT_RE, closing_bracket, split_arguments
from .naming import is_memory_name

JS_SUFFIXES = {".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs"}
JSX_SUFFIXES = {".jsx", ".tsx"}
KOTLIN_SUFFIXES = {".kt", ".kts"}


def pattern_for(suffix: str, patterns: list[tuple[set[str], str]]) -> re.Pattern | None:
    return next((re.compile(pattern) for suffixes, pattern in patterns if suffix in suffixes), None)


# Each one holds the thread that runs the async function.
BLOCKING_CALLS = [
    (JS_SUFFIXES, r"\b(?:readFile|writeFile|appendFile|readdir|copyFile|exec|execFile|spawn|gzip|gunzip|pbkdf2|scrypt)Sync\s*\("),
    ({".cs"}, r"\bThread\.Sleep\s*\(|\.GetAwaiter\(\)\s*\.GetResult\("),
    ({".rs"}, r"\b(?:std::)?thread::sleep\s*\(|\breqwest::blocking::|\bstd::fs::(?:read|write|read_to_string|copy)\s*\("),
    (KOTLIN_SUFFIXES, r"\bThread\.sleep\s*\(|\brunBlocking\b"),
]
ASYNC_RE = re.compile(r"\basync\b|\bsuspend\s+fun\b")
# A function without a name of its own: `(req, res) => {`, `go func() {`, `function () {`, Rust `move || {` and `(|x| -> T {`.
ANONYMOUS_FUNCTION_RE = re.compile(
    r"(?:=>|\bfunc\s*\([^{]*|\bfunction\s*\*?\s*\([^{]*|(?:\bmove\s*|[(,=]\s*)\|[^|]*\|(?:\s*->[^{]*)?)\s*\{$"
)
# `.map(|path| {`: Rust runs it in place. Any other closure may be handed to a thread: `spawn_blocking(move || {`.
ITERATOR_CLOSURE_RE = re.compile(r"\.(?:map|filter|filter_map|find_map|flat_map|for_each)\(\s*(?:move\s*)?\|[^|]*\|(?:\s*->[^{]*)?\s*\{?$")
SPAWNED_CLOSURE_RE = re.compile(r"\bspawn\w*\(\s*(?:move\s*)?\|")

# Built to be shared: they own a connection pool or load locale and pattern data.
SHARED_OBJECTS = [
    (
        JS_SUFFIXES,
        r"\bnew\s+(?:Intl\.\w+|PrismaClient|MongoClient|S3Client|DynamoDBClient)\s*\(|\.toLocale(?:Date|Time)?String\(\s*(?=[^\s)])",
    ),
    ({".java"}, r"\bnew\s+(?:ObjectMapper|SimpleDateFormat|DecimalFormat|OkHttpClient|RestTemplate)\s*\(|\bHttpClient\.newHttpClient\("),
    (KOTLIN_SUFFIXES, r"(?<![\w.])(?:ObjectMapper|jacksonObjectMapper|SimpleDateFormat|DecimalFormat|OkHttpClient)\("),
    ({".cs"}, r"\bnew\s+(?:HttpClient|JsonSerializerOptions)\b\s*\(?"),
    ({".rs"}, r"\breqwest::(?:blocking::)?Client::(?:new|builder)\("),
    ({".go"}, r"&?\bhttp\.Transport\{|\bsql\.Open\("),
]
# A comparator runs n log n times, and a locale argument loads the collation rules on each call.
LOCALE_COMPARATOR_RE = re.compile(r"\.(?:sort|toSorted)\(.*\.localeCompare\((?=[^()]*,)")

VARIABLE = r"((?:this\.)?[A-Za-z_$][\w$]*)"
INVARIANT_AGGREGATES = [
    (JS_SUFFIXES, rf"\bMath\.(?:max|min)\(\s*\.\.\.{VARIABLE}\s*\)|\bnew\s+Set\(\s*{VARIABLE}\s*\)\.has\("),
    ({".rb"}, rf"(?<![\w.@]){VARIABLE}\.(?:max|min|sum)\b(?!\s*[({{\w?]|\s*=[^=])"),
    (
        {*KOTLIN_SUFFIXES, ".scala", ".swift", ".cs"},
        rf"(?<![\w.]){VARIABLE}\.(?:max|min|sum|average|maxOrNull|minOrNull|Max|Min|Sum|Average)\(\s*\)",
    ),
]

# `users.filter(isOwner)[0]`: the call that keeps every match up to its bracket, then what reads one or asks whether there is any.
# `path.split("/").filter(Boolean)[0]` walks the few parts of one text.
IS_ANY = r"(?:>\s*0|===?\s*0|!==?\s*0|>=\s*1)\b"
FULL_FILTERS = [
    (JS_SUFFIXES, r"\.filter\((?!Boolean\))", rf"\[0\]|\.at\((?:0|-1)\)|\.pop\(\)|\.length\s*{IS_ANY}"),
    ({".rb"}, r"\.(?:select|filter)\s*\{", r"\.(?:first|last|any\?|empty\?)(?![\w(]|\s\w)"),
    (
        {*KOTLIN_SUFFIXES, ".scala", ".swift"},
        r"\.filter\s*[({]",
        r"\.(?:first|firstOrNull|last|lastOrNull|lastOption|head|headOption|isEmpty|isNotEmpty|nonEmpty|any)\b(?!\s*\{)",
    ),
    ({".cs"}, r"\.(?:Where\(|Count\((?=\s*\w+\s*=>))", rf"(?:\.Count\(\))?\s*{IS_ANY}"),
]

# `n - 1`, `row + 1`: a subproblem one step away from this one.
STEP_ARGUMENT_RE = re.compile(r"\w+\s*[-+]\s*\d+")
LITERAL_RE = re.compile(r"\d[\w.]*|true|false|null|nil|None|undefined")
SHIFTED_VARIABLE_RE = re.compile(r"(\w+)\s*(?:[-+].*)?")  # `n`, `n - 1`, `room - sizes[i]`
TEXT_OR_LIST_RE = re.compile(r'""|\+\s*\[')
BRANCH_RE = re.compile(r"\?|;|(?<!:):(?!:)|\belse\b")
# The lookaheads leave the next comma or bracket in place, so `f(xs, ys)` yields both names.
CHANGED_NAME_RE = re.compile(
    r"(?<![\w$.])([\w$.]+)(?=\s*(?:[-+*/|&]?=(?![=>~])|<<|\[[^\]]*\]\s*[-+]?=(?!=)"
    r"|\.(?:push|pop|shift|unshift|splice|sort|reverse|fill|add|delete|clear|set|append|remove\w*|insert|Add\w*|Remove\w*|Clear|concat)\b))"
    r"|(?:(?<!Set)\(|,)\s*([\w$.]+)(?=\s*[,)])"
)
STORES_RESULT_RE = re.compile(r"\]\s*=[^=]|\.(?:set|put|add|insert)\(", re.IGNORECASE)

RANDOM_KEY_RE = re.compile(r"\bkey=\{\s*(?:Math\.random|uuid(?:v4)?|nanoid|crypto\.randomUUID|Date\.now)\(\)")
INLINE_CONTEXT_RE = re.compile(r"<[\w.]+\.Provider\s+value=\{\s*[{\[]")
OPEN_PROVIDER_RE = re.compile(r"<[\w.]+\.Provider$")
INLINE_VALUE_RE = re.compile(r"value=\{\s*[{\[]")
COMPONENT_NAME_RE = re.compile(r"[A-Z]\w*[a-z]\w*$")

CPP_COPIED_ELEMENT_RE = re.compile(
    r"\bfor\s*\(\s*(?:const\s+)?std::(?:string|vector|map|set|unordered_\w+|function)\b[^&*;:]*(?:::[^&*;:]*)*\s:\s"
)


def blocking_call_column(code: str, suffix: str, blocking: re.Pattern) -> int | None:
    match = blocking.search(code)
    if match is None:
        return None
    before = code[: match.start()].rstrip()
    in_closure = before.endswith("|") and not ITERATOR_CLOSURE_RE.search(before)
    handed_to_thread = suffix == ".rs" and (in_closure or SPAWNED_CLOSURE_RE.search(before))
    return None if handed_to_thread else match.start()


def opens_anonymous_function(code: str) -> bool:
    """A function that may run elsewhere, so what is around it says nothing about its body."""
    if not code.endswith("{") or not ANONYMOUS_FUNCTION_RE.search(code):
        return False
    return not ITERATOR_CLOSURE_RE.search(code) or SPAWNED_CLOSURE_RE.search(code) is not None


def block_text(lines: list[str], start: int, indent: int) -> str:
    """The header at line number `start` and the deeper-indented lines below it."""
    end = start
    while end < len(lines) and (not lines[end].strip() or len(lines[end]) - len(lines[end].lstrip(" \t")) > indent):
        end += 1
    return "\n".join(lines[start - 1 : end])


def repeats_subproblems(code: str, function: str) -> bool:
    """`fib(n - 1) + fib(n - 2)`: one evaluation calls the function it is in twice on slightly smaller arguments."""
    if code.count(function + "(") < 2:  # asked for every line: skip building the pattern
        return False
    call = re.compile(rf"(?<![\w.])(?:this\.|self\.|Self::)?{re.escape(function)}\(")
    for branch in BRANCH_RE.split(code):
        arguments = [split_arguments(branch, match.end() - 1) for match in call.finditer(branch)]
        # Text is blanked, so `text + "a"` and `text + "b"` look the same, as `path + [0]` and `path + [1]` do: they prove nothing.
        comparable = [given for given in arguments if any(map(STEP_ARGUMENT_RE.fullmatch, given)) and not TEXT_OR_LIST_RE.search("".join(given))]
        subproblems = [tuple(map(without_step, given)) for given in comparable]
        if len(set(subproblems)) < len(subproblems):
            return True
    return False


def remembers_results(function_text: str) -> bool:
    """It fills in a table, or a name says that it keeps earlier results."""
    return bool(STORES_RESULT_RE.search(function_text)) or any(map(is_memory_name, IDENT_RE.findall(function_text)))


def without_step(argument: str) -> str:
    """`n - 1` -> "n": `f(n - 1)` and `f(n - 2)` meet again, `f(node.left, depth + 1)` and `f(node.right, depth + 1)` never do.

    `f(n - 1, true)` and `f(n - 1, false)` do too: a literal takes few values."""
    if LITERAL_RE.fullmatch(argument):
        return "literal"
    shifted = SHIFTED_VARIABLE_RE.fullmatch(argument)
    return shifted.group(1) if shifted else argument


def changed_names(text: str) -> set[str]:
    """The variables `text` assigns, calls a method that changes them on, or hands to a function that could change them."""
    return {written or argument for written, argument in CHANGED_NAME_RE.findall(text)}


def filter_for_first_column(code: str, previous: str, filtering: re.Pattern, reads_first: re.Pattern) -> int | None:
    """Where `users.filter(...)[0]` starts filtering; 0 when it filters on the line above, `previous`, and `code` goes on with `.at(-1)`."""
    above = previous if code.startswith(".") else ""
    text = above + code
    for match in filtering.finditer(text):
        end = closing_bracket(text, match.end() - 1) + 1
        if end >= len(above) and reads_first.match(text, end):
            return max(0, match.start() - len(above))
    return None


def full_filter(suffix: str) -> tuple[re.Pattern, re.Pattern] | None:
    return next(
        ((re.compile(filtering), re.compile(rf"\s*(?:{first})")) for suffixes, filtering, first in FULL_FILTERS if suffix in suffixes), None
    )


def churns_identity(code: str, previous: str) -> bool:
    """A random `key` or a context value built inline: new on every render."""
    opens_value = OPEN_PROVIDER_RE.search(previous) and INLINE_VALUE_RE.match(code)
    return bool(RANDOM_KEY_RE.search(code) or INLINE_CONTEXT_RE.search(code) or opens_value)
