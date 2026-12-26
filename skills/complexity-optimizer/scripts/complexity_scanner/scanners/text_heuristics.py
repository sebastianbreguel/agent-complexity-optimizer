"""Line-based regex heuristics for languages without an AST scanner (low confidence).

Scopes are tracked by indentation: a loop or function stays open while the following lines are
indented deeper than its header. String literals and comments are blanked out first so words
inside them ("for" in a test name, a URL) never match.
"""

import re
from collections.abc import Iterator
from dataclasses import dataclass, field
from functools import cache, partial
from typing import NamedTuple

from ..discovery import RUST_STRING_OR_COMMENT_RE
from ..findings import MODULE_SCOPE, Finding
from . import text_calls as calls
from .line_expressions import (
    ARRAY_LITERAL_RE,
    IDENT_RE,
    OPENING,
    WORD_RE,
    assigned_names,
    closing_bracket,
    counted_loop_header,
    is_small_literal,
    loop_header,
    receiver_expression,
    root_word,
    runs_few_rounds,
    split_arguments,
    walks_iteration_data,
)
from .naming import is_batch_name, is_batch_size_name, is_constant_name, is_hashed_name, is_retry_name, is_sequential_name, is_text_name
from .render_path import RENDER_SUFFIXES, RENDER_TRANSFORM_RE, render_path_lines

DOUBLE_QUOTED, SINGLE_QUOTED, BACKTICKS = (rf"{quote}(?:\\.|[^{quote}\\])*{quote}" for quote in "\"'`")
RAW_BACKTICKS = "`[^`]*`"  # Go: `\` is a whole string
# JavaScript: the quotes in `/["`]/` open nothing.
REGEX_LITERAL = r"/(?:(?<=^/)|(?<=[=(,:!&|?\[]/)|(?<=[=(,:&|?] /)|(?<==> /)|(?<=\breturn /))(?![/*])(?:\\.|\[(?:\\.|[^\]\\])*\]|[^/\\\[])+/"
# The other languages write `//` and `/* */`.
LINE_COMMENTS = {".lua": "--.*"} | dict.fromkeys((".py", ".pyx", ".pxi", ".rb", ".r", ".R", ".jl", ".ex", ".exs"), "#.*")
COMMENT_OPENERS = ("//", "/*", "#", "--")
TEMPLATE_STRING_SUFFIXES = calls.JS_SUFFIXES | {".go"}
LEFT_OPEN_RE = re.compile(r"`|/\*(?<![^\s({;,>)]/\*)")  # not the `/*` of `image/*` in a text
CLOSED_BY = {"`": "`", "/*": "*/"}
# Lines starting with these continue a multi-line signature or call instead of closing scopes.
CONTINUATION_PREFIXES = (")", "]", "})", "}]", "}:")
# What comes before a `{` on its own line when it opens the block of that header (not an array element or a bare block).
OPENS_BLOCK_BELOW_RE = re.compile(r"[\w)\]>]$")

# -- loops --------------------------------------------------------------------

KEYWORD_LOOP_RE = re.compile(r"^(?:\}\s*)?(?:[A-Za-z_$][\w$]*\s*:\s*)?(?:(for|foreach|while|until)\b(?!\s*[:=.,)])|(loop|do)\s*\{)")
CALL_LOOP_RE = re.compile(
    r"\.(forEach|map|flatMap|filter|reduce|reduceRight|some|every|find|findIndex|findLast|findLastIndex|any|for_each|position"
    r"|Select|SelectMany|Where|Any|All|ForEach|First|FirstOrDefault|Single|SingleOrDefault|Last|LastOrDefault)(?:<[^()]*>)?\s*\(|\bEnum\.(\w+)\s*\("
)
BLOCK_LOOP_RE = re.compile(
    r"\.(each\w*|map|flat_map|flatMap|collect|select|filter|reject|detect|find|forEach|times|any\??|all\??|none|count|first|firstOrNull|indexOfFirst|sum|group_by|sort_by|reduce|fold|inject)"
    r"\s*(?:\([^)]*\)\s*)?(?:\{|do\b)"
)
# `if used < items.count {`, `let first = match rows.first() {`: the brace opens the statement's block, not a callback of `count`.
# Not `val match = rows.first {`, a variable with that name.
STATEMENT_RE = re.compile(r"(?:\}\s*)?(?:else\s+)?(?:if|for|while|switch|guard)\b|(?:.*\W)?match\s(?!\s*[=:])")
# They stop at the first element that decides the answer; `kept.filter(...)` inside a `reduce` trims the result instead.
EARLY_EXIT_METHODS = {
    *("find", "findIndex", "findLast", "findLastIndex", "some", "every", "any", "any?", "all", "all?", "none"),
    *("detect", "position", "first", "firstOrNull", "indexOfFirst"),
}
ACCUMULATOR_METHODS = {"reduce", "reduceRight", "fold", "inject"}
STARTS_HASHED_RE = re.compile(r"\(\s*(?:\{\s*\}|(?:Set|Hash)\.new\b)")  # Ruby `rows.inject({}) do |acc, row|`
# Kotlin `it` and Swift `$0` name the element of a block without explicit parameters.
IMPLICIT_BLOCK_PARAMS = frozenset({"it", "$0"})
CALLBACK_PARAMS_RE = re.compile(r"\s*(?:async\s+)?(?:\(([^)]*)\)|\|([^|]*)\||([A-Za-z_$][\w$]*(?:\s*,\s*[A-Za-z_$][\w$]*)*)\s*(?:=>|->))")
# `for (let side = 0; side < 2; side++)`, Lua `for side = 1, 2 do`: a fixed number of rounds.
FIXED_ROUNDS_RE = re.compile(r"\bfor\b[^;]*;\s*\w+\s*<=?\s*(\d+)\s*;|\bfor\s+\w+\s*=\s*\d+\s*,\s*(\d+)\s+do\b")
TYPE_ANNOTATION_RE = re.compile(r"\??:[^{}]*$")  # `: Row` of `{ id }: Row`; not the `: rowId` of `{ id: rowId }`
# `rows.map(({` with the names on the next lines, up to `}) => {`.
OPEN_PARAMS_RE = re.compile(r"\s*(?:async\s*)?\(\s*[\[{]?$")
# `.find({ where })` or `.filter("x")` take options, not a callback: a query builder call, not a loop.
NON_CALLBACK_ARG_RE = re.compile(r"\s*[{\[)\"\d]")
# `return await x()` in a for body leaves the loop (inside a callback it only ends that call).
EXITS_LOOP_RE = re.compile(r"(?:^|[\s;{)])(?:return|throw)\s")
# while loops are usually pagination or queue consumers: one call per page/message is the design.
PER_ITEM_LOOP_KEYWORDS = {"for", "foreach", ""}

# Callback methods that answer a question about the collection: inside another loop they are a repeated search.
SEARCH_METHODS = {
    *("filter", "some", "every", "any", "all", "none", "count", "first", "firstOrNull", "indexOfFirst"),
    *("select", "reject", "any?", "all?", "Where", "Any", "All", "First", "FirstOrDefault"),
}
# `.sort(...)[0]`, `.sort(...).slice(0, k)`, `.sort_by { }.first`: everything is sorted to keep a few elements.
FULL_SORT_RE = re.compile(
    r"\.(?:sort|toSorted|sorted|sortBy|sortedBy|sort_by|sortWith|sortedWith|sortedByDescending)\b(?=\s*[({])"
    r"|\.sort(?=\.(?:first|last|reverse)\b)|\.sorted(?=\.(?:head|headOption|last|take|reverse)\b)"  # Ruby and Scala call without brackets
)
KEEPS_TOP_K_RE = re.compile(r"\s*(?:\.reverse(?:\(\))?)?(?:\[0\]|\.at\(\s*(?:0|-1)\s*\)|\.slice\(\s*0\s*,(?!\s*-)|\.(?:first|last|firstOrNull|take|head|headOption)\b)")

# -- patterns inside loops -----------------------------------------------------

# `.find(` also opens a callback loop; ranking keeps the stronger finding per line. A string or
# `{ where }` argument means substring search or an ORM query, not a linear scan of an array.
MEMBERSHIP_RE = re.compile(
    r'(?<!")\.(?:includes|indexOf|lastIndexOf|find|findIndex|findLast|contains|Contains|include\?)\s*\((?!\s*(?:""|\{))|\bin_array\s*\('
)
# C++ methods take keys, not callbacks: `index.find(key)` is a map lookup, and the linear search is a free function.
CPP_SUFFIXES = {".cpp", ".cc", ".c", ".h", ".hpp"}
CPP_MEMBERSHIP_RE = re.compile(r"\bstd::(?:find|count)\s*\(")
# Declarations that tell a name's collection type; the latest one seen wins, so `banned: Set<..>`
# in one method doesn't hide `banned: List<..>` in the next. contains/has on sets and maps is O(1).
HASHED_DECLARATION_RE = re.compile(
    r"\b([A-Za-z_]\w*)\s*:\s*&?(?:mut\s+)?(?:Readonly)?(?:Hash|BTree|Mutable|Linked|Sorted|Tree|ReadonlySet|Readonly)?(?:Set|Map)\s*<"
    r"|\b(?:Hash|Tree|Linked|Sorted|Concurrent)?(?:Set|Map|Dictionary|HashSet)\s*<[^>]*>\s+([A-Za-z_]\w*)"
    r"|\b(?:const|let|var|val)\s+([A-Za-z_]\w*)\s*(?::[^=]+)?=\s*(?:new\s+)?(?:Hash|Mutable|Linked)?(?:Set|Map)\b"
    r"|\b([A-Za-z_]\w*)\s*:?=\s*(?:make\(\s*)?map\["
    r"|\b([A-Za-z_]\w*)\s+map\["
)
DECLARATION_HINT_RE = re.compile(r"Set|Map|map\[|\[\]|List|Array|Vec|Dictionary|listOf|arrayOf|Seq|Iterable|Enumerable|=\s*\[|[Ss]tring|str\b")
# `path: string`, `String path`, `path string`: searching it looks for a substring.
TEXT_DECLARATION_RE = re.compile(
    r"\b([A-Za-z_]\w*)\s*\??:\s*&?(?:string|String|str)\b(?!\s*\[)|\b(?:string|String)\s+([A-Za-z_]\w*)\s*[=;,)]|\b([A-Za-z_]\w*)\s+string\s*[,)]"
)
# Go helpers whose Contains takes a text, and test assertions.
SUBSTRING_OR_ASSERT_PACKAGES = {"strings", "bytes", "require", "assert", "Assert"}
TEXT_CALL_RE = re.compile(r"\.(?:to(?:Lower|Upper)(?:Case)?|toString|ToString|trim\w*|Trim|(?:down|up)case|(?:lower|upper)case|to_s|to_string|to_(?:lower|upper)case|join)\([^()]*\)$|\.(?:downcase|upcase|to_s)$")
LINEAR_DECLARATION_RE = re.compile(
    r"\b([A-Za-z_]\w*)\s*:\s*&?(?:mut\s+)?(?:readonly\s+)?(?:Vec|List|Array|ReadonlyArray|MutableList|Seq|Iterable|IEnumerable|IList)\s*<"
    r"|\b([A-Za-z_]\w*)\s*:\s*(?:readonly\s+)?[\w.]+(?:<[^>]*>)?\[\]"
    r"|\b(?:List|ArrayList|LinkedList|IEnumerable|IList|ICollection|Collection|Iterable|Seq)\s*<[^>]*>\s+([A-Za-z_]\w*)"
    r"|\b(?:const|let|var|val)\s+([A-Za-z_]\w*)\s*(?::[^=]+)?=\s*(?:\[|new\s+Array\b|Array\.|listOf|mutableListOf|arrayOf)"
    r"|\b([A-Za-z_]\w*)\s*:?=\s*(?:make\(\s*)?\[\]"
    r"|\b([A-Za-z_]\w*)\s+\[\]\w"
)
SORT_RE = re.compile(
    r"\.(?:sort|toSorted|sortBy|sort_by)\s*[\({]|\bsorted\s*\(|\bsort\.(?:Slice|SliceStable|Sort|Strings|Ints)\s*\(|\bslices\.Sort(?:Func|StableFunc)?\s*\(|\bsort\s*\("
)
QUERY_IN_LOOP_RE = re.compile(
    r"\bfetch\s*\(|\baxios(?:\.\w+)?\s*\(|\.(?:query|findMany|findFirst|findOne|findOneBy|findUnique|findBy|find_by|findAll|findAndCount|getMany|getOne|getRawMany)\s*\("
    r"|\b(?:db|database|client|session|conn|connection|cursor|api|http|httpService|repo|repository|knex|prisma|supabase|requests|redis"
    r"|queryRunner|manager|em|dataSource|s3|\w*(?:Repository|Repo|Client|Dao))\.\w+\s*\(",
    re.IGNORECASE,
)
QUERY_RECEIVER_RE = re.compile(r"([A-Za-z_$][\w$]*)\.\w+\s*\($")
AWAIT_RE = re.compile(r"\bawait\b")
FOR_AWAIT_RE = re.compile(r"\bfor\s+await\b")
BATCH_AWAIT_RE = re.compile(r"\bPromise\.(?:all|allSettled|any|race)\b|\b(?:sleep|delay|setTimeout|wait|once)\s*\(|\bgather\s*\(")
# `xs = [...xs, x]`, `xs = xs.concat(x)`, `acc = Object.assign({}, acc, x)`, `$xs = array_merge($xs, $x)`, R `xs <- c(xs, x)`.
SELF_REBUILD_RE = re.compile(
    r"(?<![\w.$>])(\$?[A-Za-z_$][\w$]*)\s*=\s*(?:\[\s*\.\.\.\s*\1\b|\{\s*\.\.\.\s*\1\b|\1\.(?:concat|Concat)\s*\("
    r"|Object\.assign\(\s*\{\s*\}\s*,\s*\1\b|array_merge\(\s*\1\b)"
    r"|(?<![\w.$])([A-Za-z_][\w.]*)\s*<-\s*(?:c|append|rbind|cbind|bind_rows)\(\s*\2\b"
)
RUBY_ARRAY_GROWTH_RE = re.compile(r"\b([a-z_]\w*)\s*\+=\s*\[")  # `+=` builds a new array; `<<` and `concat` don't
LIST_SHIFT_RE = re.compile(
    r"\.(?:shift|unshift)\s*\(|\.(?:remove|RemoveAt|removeAt)\(\s*0\s*\)|\.(?:add|insert|Insert)\(\s*0\s*,|\.splice\(\s*0\s*,"
    r"|\barray_(?:shift|unshift)\s*\(|\btable\.(?:remove|insert)\([^,()]+,\s*1\s*[,)]"  # PHP, Lua
    r"|\b([A-Za-z_]\w*)\.erase\(\s*\1\.begin\(\)\s*\)|\.insert\(.+,\s*at:\s*0\s*\)"  # C++, Swift
    r"|(?<![\w.])([A-Za-z_$][\w$]*)\s*=\s*\2\.slice\(\s*1\s*\)|\bappend\(\s*\[\][\w.*]+\{[^{}]*\}\s*,\s*[\w.]+\.\.\."  # JS, Go
)
SWIFT_REMOVE_FIRST_RE = re.compile(r"\.removeFirst\(\s*\)")  # O(1) on a Java or Kotlin deque
DEEP_COPY_RE = re.compile(r"\bJSON\.parse\(\s*JSON\.stringify\(|\bstructuredClone\s*\(|\bcloneDeep\s*\(|\bdeepcopy\s*\(")
REGEX_COMPILE_RE = re.compile(
    r"\bnew\s+RegExp\s*\(|\bPattern\.compile\s*\(|\bregexp\.(?:Must)?Compile(?:POSIX)?\s*\(|\bRegex::new\s*\(|\bnew\s+Regex\s*\(|\bRegexp\.new\s*\("
    r"|(?<![\w.])regexp\.Match(?:String|Reader)?\([^,()]+,"  # Go; not a field that holds a compiled pattern: `route.regexp.MatchString(path)`
)
# String methods that compile their pattern on every call. Kotlin's take plain text or a `Regex`.
JAVA_STRING_REGEX_RE = re.compile(r"\.(?:matches|replaceAll|replaceFirst)\(\s*\"\"")
KOTLIN_REGEX_RE = re.compile(r"\bRegex\(\s*\"\"|\"\"\.toRegex\(")
PER_ITERATION_PATTERNS = [  # (rule, pattern, suffixes it applies to; None for all)
    ("list-shift-in-loop", LIST_SHIFT_RE, None),
    ("list-shift-in-loop", SWIFT_REMOVE_FIRST_RE, {".swift"}),
    ("deep-copy-in-loop", DEEP_COPY_RE, None),
    ("regex-compile-in-loop", REGEX_COMPILE_RE, None),
    ("regex-compile-in-loop", JAVA_STRING_REGEX_RE, {".java", ".scala"}),
    ("regex-compile-in-loop", KOTLIN_REGEX_RE, calls.KOTLIN_SUFFIXES),
]
ROW_WRITE_RE = re.compile(r"(?<![\w.@:])([a-z_]\w*)\.(?:save|update|destroy|touch|update_columns?|increment)!?(?![\w?:=])")  # ActiveRecord

# Languages where `s += x` on an immutable string copies the whole string (JS engines and
# CPython optimize this case, Swift/Rust/C++ strings are mutable buffers).
IMMUTABLE_STRING_SUFFIXES = {".java", ".kt", ".kts", ".scala", ".cs", ".go"}
STRING_DECLARATION_RE = re.compile(
    r"\b(?:String|string)\s+([A-Za-z_]\w*)\s*[=;]"
    r"|\b(?:var|val)\s+([A-Za-z_]\w*)\s*(?::\s*String\s*)?=\s*(?:\"\"|String\.Empty|string\.Empty)"
    r"|\bvar\s+([A-Za-z_]\w*)\s+string\b"
    r"|\b([A-Za-z_]\w*)\s*:=\s*\"\""
)

# -- enclosing function names --------------------------------------------------

FUNCTION_MODIFIERS = r"(?:(?:public|private|protected|internal|static|async|override|final|abstract|virtual|readonly|export|default)\s+)"
RETURN_TYPE = r"(?:(?!(?:class|record)\s)[\w<>\[\],.?]+\s+)?"  # `class Linter(rules: List<Rule>) {` declares no function
FUNCTION_RE = re.compile(
    r"\bfunction\s*\*?\s*([A-Za-z_$][\w$]*)\s*[<(]"
    r"|\b(?:const|let|var)\s+([A-Za-z_$][\w$]*)\s*(?::[^=]+)?=\s*(?:async\s+)?(?:function\b|\([^)]*\)[^=]*=>|[A-Za-z_$][\w$]*\s*=>)"
    r"|\b(?:def|fn|func|fun)\s+(?:\([^)]*\)\s*)?([A-Za-z_][\w!?]*)"
    rf"|^{FUNCTION_MODIFIERS}*{RETURN_TYPE}([A-Za-z_$][\w$]*)\s*\([^;]*\)\s*(?::\s*[^{{;=]+)?(?:throws\s+[\w.,\s]+)?\{{\s*$"
    # `private async load(` / `async run(input?: {`: a modifier before `name(` means a declaration, never a call.
    rf"|^{FUNCTION_MODIFIERS}+{RETURN_TYPE}([A-Za-z_$][\w$]*)\s*(?:<[^>]*>)?\s*\("
    r"|^(constructor)\s*\("
)
CONTROL_WORDS = {
    "if",
    "for",
    "foreach",
    "while",
    "switch",
    "catch",
    "with",
    "return",
    "function",
    "else",
    "do",
    "try",
    "until",
    "unless",
    "using",
    "lock",
    "new",
}


class CodeLine(NamedTuple):
    number: int
    indent: int
    code: str  # without string contents or comments


@dataclass
class TextLoop:
    first_line: int
    indent: int
    keyword: str  # "for", "while", ... for keyword loops; "" for callback loops
    targets: set[str]  # names bound to the current element
    counts: bool  # False when it walks an outer loop's element (`for (const item of order.items)`)
    per_item: bool  # runs once per data element: not a while/pagination, batch, retry or constant loop
    outer: list["TextLoop"]  # the loops it runs inside, outermost first
    body: tuple[int, int]  # columns of the part of the opening line that runs once per element
    method: str = ""  # of a callback loop: "map", "filter", ...
    accumulator: str = ""
    starts_hashed: bool = False  # the accumulator is a hash or a set: finding a key in it takes the same at any size, walking it does not
    repeats_pass: bool = False  # `.map(...)` after `.filter(...)`: one more pass over a collection already reported
    fresh: set[str] = field(default_factory=set)  # names the body gives a new value: this iteration's data; not `data = {...data, x}`
    callback_below: bool = False  # `rows.reduce(`: the callback starts on the next line
    param_lines: list[str] = field(default_factory=list)  # its parameters so far, while they go on in the next lines
    changed: set[str] | None = None  # read once: a loop of n lines may ask n times
    unclosed: int = 0  # brackets of a callback still open at the end of the line

    def consume_closers(self, code: str) -> bool:
        """Count the brackets of a line that starts with closing ones, `}) => {` or `}).filter(`; False when they end this callback."""
        closers = len(code) - len(code.lstrip(")]}"))
        if closers >= self.unclosed:
            return False
        self.unclosed += open_brackets(code)
        return True

    def covers(self, column: int) -> bool:
        return self.body[0] <= column < self.body[1]

    def read_params(self, code: str) -> None:
        """Bind the names that a callback written over several lines gives its parameters."""
        if self.callback_below:
            self.callback_below = False
            match = CALLBACK_PARAMS_RE.match(code)
            self.param_lines = [code] if not match and OPEN_PARAMS_RE.match(code) else []
            self.bind(callback_names(match, self.method))
        elif self.param_lines:
            self.param_lines.append(code)
            if "=>" in code:
                self.bind(callback_names(CALLBACK_PARAMS_RE.match(" ".join(self.param_lines)), self.method))
                self.param_lines = []

    def bind(self, names: list[str]) -> None:
        self.targets |= set(names)
        self.per_item = self.per_item and not any(map(is_batch_name, names))
        if names and self.method in ACCUMULATOR_METHODS:
            self.accumulator = self.accumulator or names[0]

    def changed_names(self, lines: list[str]) -> set[str]:
        if self.changed is None:
            self.changed = calls.changed_names(calls.block_text(lines, self.first_line, self.indent))
        return self.changed


@dataclass
class FunctionFrame:
    indent: int
    name: str  # "" for an anonymous one
    is_async: bool
    first_line: int
    remembers: bool | None = None  # keeps results of earlier calls; read once, like `TextLoop.changed`


@cache
def strings_and_comments(suffix: str) -> re.Pattern:
    """Whatever starts first wins: a quote inside a comment opens no string, and a `//` inside a string no comment."""
    strings = [DOUBLE_QUOTED, SINGLE_QUOTED, RAW_BACKTICKS if suffix == ".go" else BACKTICKS]
    if suffix == ".rs":
        return RUST_STRING_OR_COMMENT_RE
    if suffix in calls.JS_SUFFIXES:
        strings.append(REGEX_LITERAL)
    comment = LINE_COMMENTS.get(suffix, r"//(?<!://).*|/\*.*?\*/")  # `https://` opens none
    if suffix == ".php":
        comment += r"|#(?!\[).*"  # `#[Route("/")]` is an attribute
    return re.compile("|".join([*strings, comment]))


def code_only(line: str, closing: str, suffix: str) -> tuple[str, str]:
    """Blank out string literals and drop comments.

    `closing`: what ends the template string or block comment that began on an earlier line, "" outside of one."""
    if closing:
        end = line.find(closing)
        if end == -1:
            return "", closing
        line = line[end + len(closing) :]
    line = strings_and_comments(suffix).sub(lambda found: "" if found[0].startswith(COMMENT_OPENERS) else '""', line)
    opening = LEFT_OPEN_RE.search(line)
    if opening and suffix not in LINE_COMMENTS and (opening[0] == "/*" or suffix in TEMPLATE_STRING_SUFFIXES):
        return line[: opening.start()], CLOSED_BY[opening[0]]
    return line, ""


def keyword_body(code: str) -> tuple[int, int]:
    """Columns of a loop body written on the header's line: `for (const id of ids) { await load(id); }`."""
    header = re.match(r"(?:\}\s*)?\w+\s*(?:await\s*)?\(", code)
    start = closing_bracket(code, header.end() - 1) + 1 if header else code.find("{")
    if start <= 0 or start >= len(code):
        return len(code), len(code)
    brace = re.compile(r"\s*\{").match(code, start)
    return start, closing_bracket(code, brace.end() - 1) if brace else len(code)


def sort_for_top_k_column(code: str) -> int | None:
    for sort in FULL_SORT_RE.finditer(code):
        opening = re.compile(r"\s*[({]").match(code, sort.end())
        if KEEPS_TOP_K_RE.match(code, closing_bracket(code, opening.end() - 1) + 1 if opening else sort.end()):
            return sort.start()
    return None


def function_name(code: str) -> str:
    match = FUNCTION_RE.search(code)
    if not match:
        return ""
    name = next(group for group in match.groups() if group)
    return "" if name in CONTROL_WORDS else name


def keyword_loop(line: CodeLine, enclosing: list[TextLoop]) -> TextLoop | None:
    """The `for`/`while` this line starts with."""
    code = line.code
    keyword = KEYWORD_LOOP_RE.match(code)
    if not keyword:
        return None
    header = loop_header(code) or counted_loop_header(code)
    if header:
        targets, root = header.targets, root_word(header.iterable)
        # `for (const ids of chunk(all, 100))`: the iterable is a batching call, not a variable named batch.
        described_by = targets | ({root} if re.match(r"\w+\(", header.iterable) else set())
    else:
        targets, root = set(), ""
        described_by = set(IDENT_RE.findall(code))  # `while (tries < 3)`
    retry = any(map(is_retry_name, described_by))
    batched = any(is_batch_name(name) or is_batch_size_name(name) for name in described_by | set(IDENT_RE.findall(code) if ";" in code else ()))
    # Neither retries nor a fixed collection multiply the cost, and walking the iteration's own data adds up to one pass.
    fixed = (
        is_constant_name(root)
        or runs_few_rounds(FIXED_ROUNDS_RE.search(code))
        or ARRAY_LITERAL_RE.search(code) is not None
        or (header is not None and is_small_literal(header.iterable))
    )
    follows_outer_loop = header is not None and follows_loops(header.iterable, enclosing)
    loop_keyword = keyword.group(1) or keyword.group(2)
    return TextLoop(
        line.number,
        line.indent,
        loop_keyword,
        targets,
        counts=not (retry or fixed or follows_outer_loop),
        per_item=loop_keyword in PER_ITEM_LOOP_KEYWORDS and not (retry or fixed or batched),
        outer=enclosing,
        body=keyword_body(code),
    )


def callback_names(match: re.Match | None, method: str) -> list[str]:
    """Names a callback binds to its element. The last one is the whole collection: `(x, i, all) => all.indexOf(x) === i`."""
    params = next(filter(None, match.groups()), "") if match else ""
    before_collection = 3 if method in ACCUMULATOR_METHODS else 2  # `(acc, x, i, all)`, `(x, i, all)`
    element_params = split_arguments(f"({params})", 0)[:before_collection]
    return [name for param in element_params for name in IDENT_RE.findall(TYPE_ANNOTATION_RE.sub("", param))]


def callback_loops(line: CodeLine, enclosing: list[TextLoop], opened: list[TextLoop], chain: "Chain") -> list[TextLoop]:
    """Every callback on the line, left to right: `users.filter(isActive).map(u => orders.some(...))` has three.

    `opened`: the `for`/`while` the line starts with, if any."""
    code = line.code
    opens_statement = STATEMENT_RE.match(code) and code.count("(") == code.count(")")
    call_by_column = {call.start(): call for call in BLOCK_LOOP_RE.finditer(code) if not (opens_statement and call.end() == len(code))}
    call_by_column |= {call.start(): call for call in CALL_LOOP_RE.finditer(code) if not NON_CALLBACK_ARG_RE.match(code, call.end())}
    loops: list[TextLoop] = []
    still_open = opened
    for start, call in sorted(call_by_column.items()):
        method = next(filter(None, call.groups()), "")
        names = callback_names(CALLBACK_PARAMS_RE.match(code, call.end()), method)
        receiver = receiver_expression(chain.head + code[:start] if code.startswith(".") else code[:start])
        still_open = [loop for loop in still_open if start < loop.body[1]]  # a minified line has thousands that already closed
        outer = loops_covering(enclosing, still_open, start)
        fixed = is_constant_name(collection_name(receiver)) or is_small_literal(receiver)
        body = callback_body(code, call)
        own_data = follows_loops(receiver, outer) and not (method in EARLY_EXIT_METHODS and is_growing_result(receiver, outer))
        loop = TextLoop(
            line.number,
            line.indent,
            "",
            set(IMPLICIT_BLOCK_PARAMS) if call.re is BLOCK_LOOP_RE and not names else set(),
            counts=not (fixed or own_data),
            per_item=not fixed,
            outer=outer,
            body=body,
            method=method,
            starts_hashed=STARTS_HASHED_RE.search(call.group()) is not None,
            repeats_pass=chain.looped and code.startswith("."),
            unclosed=open_brackets(code[call.end() - 1 :]) if body[1] == len(code) else 0,
            callback_below=call.end() == len(code),
            param_lines=[code[call.end() :]] if OPEN_PARAMS_RE.match(code, call.end()) else [],
        )
        loop.bind(names)
        loops.append(loop)
        still_open = [*still_open, loop]
    return loops


def loops_covering(enclosing: list[TextLoop], line_loops: list[TextLoop], column: int) -> list[TextLoop]:
    """The loops that repeat what is at `column` of a line.

    Only what is inside a callback repeats: `.sort()` in `rows.filter(isActive).sort()` runs once.
    A keyword loop's header (its iterable) is evaluated once, outside the loop."""
    return enclosing + [loop for loop in line_loops if loop.covers(column)]


def open_brackets(code: str) -> int:
    return sum(map(code.count, "([{")) - sum(map(code.count, ")]}"))


def callback_body(code: str, call: re.Match) -> tuple[int, int]:
    """Columns inside one callback. The match ends on its `(` or `{`; a `do` block runs to the end of the line."""
    opening = call.end() - 1
    return call.end(), closing_bracket(code, opening) if code[opening] in "({" else len(code)


def collection_name(expression: str) -> str:
    """The name that says what a collection is: `this.known` -> "known", `Object.keys(byId)` -> "byId"."""
    last_name = re.search(r"([A-Za-z_]\w*)[?!]?$", expression)
    return last_name.group(1) if last_name else root_word(expression)


def searched_collection(code: str, call: re.Match) -> str:
    """What a membership call scans, or "" when it looks for a substring or asserts something in a test."""
    receiver = receiver_expression(code[: call.start()])
    if "in_array" in call.group() or "std::" in call.group() or receiver == "slices":  # PHP, C++, Go
        arguments = split_arguments(code, call.end() - 1)
        collection_position = 1 if "in_array" in call.group() else 0
        return arguments[collection_position] if len(arguments) > 1 else ""
    return "" if receiver in SUBSTRING_OR_ASSERT_PACKAGES or TEXT_CALL_RE.search(receiver) else receiver


def loop_depth(loops: list[TextLoop]) -> int:
    return sum(loop.counts for loop in loops)


def loop_targets(loops: list[TextLoop]) -> set[str]:
    return {target for loop in loops for target in loop.targets}


def is_iteration_data(name: str, loops: list[TextLoop]) -> bool:
    """`name` is an element of one of the loops, or something their bodies assigned."""
    return any(name in loop.targets or name in loop.fresh for loop in loops)


def starts_over(name: str, column: int, enclosing: list[TextLoop], line_loops: list[TextLoop]) -> bool:
    """The innermost loop around `column` gives `name` a new value each time, so what it adds up stays small."""
    return is_iteration_data(name, loops_covering(enclosing, line_loops, column)[-1:])


def follows_loops(collection: str, loops: list[TextLoop]) -> bool:
    """`collection` comes from the current iteration of `loops`, so walking it is not a cross product."""
    words = {*IDENT_RE.findall(collection), *WORD_RE.findall(collection)}  # `$row` in PHP, `order` of `order$items` in R
    return walks_iteration_data(collection, {word for word in words if is_iteration_data(word, loops)})


def is_growing_result(collection: str, loops: list[TextLoop]) -> bool:
    """`collection` is what a `reduce` adds to with every row, so a search in it takes longer each time: `acc.includes(row.id)`."""
    return collection in {loop.accumulator for loop in loops if loop.counts and loop.accumulator}


def is_per_item(loops: list[TextLoop]) -> bool:
    """Inside any loop that repeats once per data element (a retry `while` inside a `for` still counts)."""
    return any(loop.per_item for loop in loops)


def is_single_shot(code: str, enclosing: list[TextLoop]) -> bool:
    """The call on this line leaves the loop, or handles a whole page/chunk (`const page = await ...`,
    `save(chunk)`), so it isn't repeated per element."""
    leaves_loop = bool(enclosing) and bool(enclosing[-1].keyword) and EXITS_LOOP_RE.search(code) is not None
    return leaves_loop or any(is_batch_name(name) for name in IDENT_RE.findall(code))


def is_io_call(code: str, match: re.Match) -> bool:
    """A query match whose receiver isn't a map named after its key (`phaseByClient.get(id)`)."""
    receiver = QUERY_RECEIVER_RE.search(match.group())
    return not (receiver and is_hashed_name(receiver.group(1)))


def is_sequential_await(code: str, enclosing: list[TextLoop], function: str) -> bool:
    """`await` directly in a for-loop body: not inside a callback, a batch, a sleep, or a function meant to be sequential."""
    return (
        bool(enclosing[-1].keyword)
        and AWAIT_RE.search(FOR_AWAIT_RE.sub("", code)) is not None
        and not BATCH_AWAIT_RE.search(code)
        and not is_sequential_name(function)
    )


def collection_rebuild(line: CodeLine, context: "FileContext") -> re.Match | None:
    """`data = { ...data, x }`, reported where it starts when `...data` is on the next line."""
    code = line.code
    line_below = "".join(context.lines[line.number : line.number + 1]) if code.endswith(("[", "{")) else ""
    match = SELF_REBUILD_RE.search(code + line_below)
    if match is None and context.suffix == ".rb":
        match = RUBY_ARRAY_GROWTH_RE.search(code)
    return match if match and match.start() < len(code) else None


def quadratic_accumulation_column(
    line: CodeLine, enclosing: list[TextLoop], line_loops: list[TextLoop], context: "FileContext"
) -> int | None:
    """Column of the expression that copies a whole collection to add to it."""
    rebuild = collection_rebuild(line, context)
    if rebuild:
        name = next(filter(None, rebuild.groups()))
        if not starts_over(name, rebuild.start(), enclosing, line_loops):
            return rebuild.start()
    for loop in enclosing + line_loops:
        if loop.accumulator:
            acc = re.escape(loop.accumulator)
            # `...acc` and `Object.assign({}, acc` (JS), `acc.concat(` / Ruby `acc.merge(` (new copies), `acc + [x]`.
            copy = re.search(rf"\.\.\.\s*{acc}\b|\{{\s*\}}\s*,\s*{acc}\b|\b{acc}\.(?:concat|merge)\s*\(|\b{acc}\s*\+\s*\[", line.code)
            if copy:
                return copy.start()
    return None


def string_concat_column(code: str, enclosing: list[TextLoop], line_loops: list[TextLoop], string_names: set[str]) -> int | None:
    match = re.search(r"\b([A-Za-z_]\w*)\s*(?:\+=|=\s*\1\s*\+)", code)
    if not match or match.group(1) not in string_names or starts_over(match.group(1), match.start(), enclosing, line_loops):
        return None
    return match.start()


@dataclass
class FileContext:
    """Facts collected from the whole file before the line-by-line pass."""

    lines: list[str]  # `without_comments`: strings are `""` here too
    raw_lines: list[str]
    suffix: str
    string_names: set[str]  # variables declared as immutable strings
    render_lines: set[int]
    per_iteration: list[tuple[str, re.Pattern]]
    membership: re.Pattern
    blocking: re.Pattern | None
    shared_object: re.Pattern | None
    invariant_aggregate: re.Pattern | None
    full_filter: tuple[re.Pattern, re.Pattern] | None
    key_list: re.Pattern | None
    fixed_regex: re.Pattern | None


def is_linear(collection: str, declared: dict[str, bool]) -> bool:
    """False when the searched collection is known or named to be a set, map or text, or has a fixed size."""
    name = collection_name(collection)
    if not collection or is_constant_name(name) or is_small_literal(collection):
        return False
    return declared.get(name, not is_hashed_name(name) and not is_text_name(name))


def line_findings(
    line: CodeLine, enclosing: list[TextLoop], line_loops: list[TextLoop], context: FileContext, declared: dict[str, bool], function: str
) -> list[tuple[str, int]]:
    """(kind, loop depth) pairs for one line of code that runs inside at least one loop."""
    code = line.code
    loops_at = partial(loops_covering, enclosing, line_loops)
    found = []
    for loop in line_loops:
        if loop.counts and loop_depth(loop.outer) and not loop.repeats_pass:
            searches = loop.method in SEARCH_METHODS and len(loop.outer) > len(enclosing)
            found.append(("repeated-scan" if searches else "nested-loop", loop_depth(loop.outer) + 1))
    membership = context.membership.search(code)
    if membership:
        loops = loops_at(membership.start())
        collection = searched_collection(code, membership)
        own_data = follows_loops(collection, loops) and not is_growing_result(collection, [loop for loop in loops if not loop.starts_hashed])
        if loop_depth(loops) and is_linear(collection, declared) and not own_data:
            found.append(("membership-in-loop", loop_depth(loops)))
    sort = SORT_RE.search(code)
    if sort:
        loops = loops_at(sort.start())
        if loop_depth(loops) and root_word(receiver_expression(code[: sort.start()])) not in loop_targets(loops):
            found.append(("sort-in-loop", loop_depth(loops)))
    query = QUERY_IN_LOOP_RE.search(code)
    single_shot = is_single_shot(code, enclosing)
    if query and is_io_call(code, query) and is_per_item(loops_at(query.start())) and not single_shot:
        found.append(("io-or-query-in-loop", loop_depth(loops_at(query.start()))))
    row_write = ROW_WRITE_RE.search(code) if context.suffix == ".rb" else None
    if row_write and not single_shot:
        loops = loops_at(row_write.start())
        if is_per_item(loops) and row_write.group(1) in loop_targets(loops):
            found.append(("io-or-query-in-loop", loop_depth(loops)))
    awaited = AWAIT_RE.search(FOR_AWAIT_RE.sub(lambda m: " " * len(m.group()), code))
    if awaited and not single_shot:
        waiting = loops_at(awaited.start())
        if is_per_item(waiting) and is_sequential_await(code, waiting, function):
            found.append(("await-in-loop", loop_depth(waiting)))
    for kind, pattern in context.per_iteration:
        match = pattern.search(code)
        if not match:
            continue
        loops = loops_at(match.start())
        shifted = next(filter(None, match.groups()), "")  # `line = line.slice(1)` trims what this iteration loaded
        if loop_depth(loops) and not is_iteration_data(shifted, loops):
            found.append((kind, loop_depth(loops)))
    for kind, column in (
        ("string-concat-in-loop", string_concat_column(code, enclosing, line_loops, context.string_names)),
        ("quadratic-accumulation", quadratic_accumulation_column(line, enclosing, line_loops, context)),
    ):
        if column is not None and loop_depth(loops_at(column)):
            found.append((kind, loop_depth(loops_at(column))))
    return found


def repeated_work(line: CodeLine, enclosing: list[TextLoop], line_loops: list[TextLoop], context: FileContext) -> list[tuple[str, int]]:
    """(kind, loop depth) of calls whose result doesn't depend on the iteration."""
    code = line.code
    if enclosing and enclosing[-1].keyword and EXITS_LOOP_RE.search(code):
        return []  # evaluated once
    found = []
    shared = context.shared_object.search(code) if context.shared_object else None
    if shared:
        loops = loops_covering(enclosing, line_loops, shared.start())
        used = IDENT_RE.findall(constructor_arguments(line, shared, context.lines))
        if is_per_item(loops) and not any(is_iteration_data(name, loops) for name in used):
            found.append(("construct-in-loop", loop_depth(loops)))
    aggregate = context.invariant_aggregate.search(code) if context.invariant_aggregate else None
    if aggregate:
        loops = loops_covering(enclosing, line_loops, aggregate.start())
        name = next(filter(None, aggregate.groups()))
        if loop_depth(loops) and not is_iteration_data(root_word(name), loops) and not is_constant_name(name):
            if name not in loops[0].changed_names(context.lines):
                found.append(("invariant-work-in-loop", loop_depth(loops) + 1))
    return found


def constructor_arguments(line: CodeLine, constructor: re.Match, lines: list[str]) -> str:
    """What is between the brackets the match opens, also when they close further down."""
    opening = len(constructor.group().rstrip()) + constructor.start() - 1
    if line.code[opening] not in OPENING:
        return ""
    end = closing_bracket(line.code, opening)
    following = calls.block_text(lines, line.number + 1, line.indent) if end == len(line.code) else ""
    return line.code[opening:end] + following


def function_findings(
    line: CodeLine, loops: list[TextLoop], line_loops: list[TextLoop], frames: list[FunctionFrame], context: FileContext, function: str
) -> list[tuple[str, int]]:
    """(kind, loop depth) of patterns that depend on the function around the line; `function` is the closest one with a name."""
    if not frames:
        return []
    found = []
    code = line.code
    innermost = frames[-1]
    column = calls.blocking_call_column(code, context.suffix, context.blocking) if innermost.is_async and context.blocking else None
    if column is not None:
        found.append(("blocking-call-in-async", loop_depth(loops_covering(loops, line_loops, column))))
    if context.suffix == ".go" and code.startswith("defer ") and loops and loops[-1].indent > innermost.indent:
        found.append(("defer-in-loop", 1))
    if innermost.name and calls.repeats_subproblems(code, innermost.name):
        if innermost.remembers is None:
            innermost.remembers = calls.remembers_results(calls.block_text(context.lines, innermost.first_line, innermost.indent))
        if not innermost.remembers:
            found.append(("exponential-recursion", 1))
    if context.fixed_regex is None or function == MODULE_SCOPE:
        return found
    regex_column = calls.fixed_regex_column(code, context.fixed_regex, raw_line=context.raw_lines[line.number - 1], suffix=context.suffix)
    if regex_column is not None and not loop_depth(loops_covering(loops, line_loops, regex_column)):
        anonymous_headers = [context.lines[frame.first_line - 1] for frame in frames if not frame.name]
        if not calls.runs_once(function, [code, *anonymous_headers]):
            found.append(("regex-compile-per-call", 1))
    return found


def declared_names(lines: list[str], pattern: re.Pattern) -> set[str]:
    names = set()
    for line in lines:
        for match in pattern.finditer(line):
            names.add(next(group for group in match.groups() if group))
    return names


def collection_declarations(code: str) -> list[tuple[int, str, bool]]:
    """(column, name, is_linear) for every collection or text declared on the line; only lists and arrays are linear."""
    if not DECLARATION_HINT_RE.search(code):
        return []
    found = []
    for pattern, linear in ((HASHED_DECLARATION_RE, False), (TEXT_DECLARATION_RE, False), (LINEAR_DECLARATION_RE, True)):
        for match in pattern.finditer(code):
            found.append((match.start(), next(group for group in match.groups() if group), linear))
    return sorted(found)


def file_context(lines: list[str], suffix: str) -> FileContext:
    code = without_comments(lines, suffix)
    return FileContext(
        lines=code,
        raw_lines=lines,
        suffix=suffix,
        membership=CPP_MEMBERSHIP_RE if suffix in CPP_SUFFIXES else MEMBERSHIP_RE,
        string_names=declared_names(code, STRING_DECLARATION_RE) if suffix in IMMUTABLE_STRING_SUFFIXES else set(),
        render_lines=render_path_lines(lines) if suffix in RENDER_SUFFIXES else set(),
        blocking=calls.pattern_for(suffix, calls.BLOCKING_CALLS),
        shared_object=calls.pattern_for(suffix, calls.SHARED_OBJECTS),
        invariant_aggregate=calls.pattern_for(suffix, calls.INVARIANT_AGGREGATES),
        full_filter=calls.full_filter(suffix),
        key_list=calls.pattern_for(suffix, calls.KEY_LISTS),
        fixed_regex=calls.pattern_for(suffix, calls.FIXED_REGEXES),
        per_iteration=[(kind, pattern) for kind, pattern, suffixes in PER_ITERATION_PATTERNS if suffixes is None or suffix in suffixes],
    )


def without_comments(lines: list[str], suffix: str) -> list[str]:
    """Every line with its indentation and `code_only` text (strings are `""`); a comment or a directive (`#define`, `#[Route]`) is empty."""
    cleaned = []
    closing = ""
    for raw in lines:
        code, closing = code_only(raw.strip(), closing, suffix)
        code = code.strip()
        indentation = raw[: len(raw) - len(raw.lstrip(" \t"))]
        is_directive = code.startswith("#")
        cleaned.append("" if is_directive or not code else indentation + code)
    return cleaned


def code_lines(lines: list[str]) -> Iterator[CodeLine]:
    """Every line with code, from `without_comments`. A `{` alone on its line joins the header above it."""
    held: CodeLine | None = None
    for number, line in enumerate(lines, start=1):
        code = line.lstrip(" \t")
        if not code:
            continue
        if code == "{" and held:
            if OPENS_BLOCK_BELOW_RE.search(held.code):
                held = held._replace(code=held.code + " {")
            continue
        if held:
            yield held
        held = CodeLine(number, len(line) - len(code), code)
    if held:
        yield held


@dataclass
class Chain:
    """Where a `.method(` continuation line belongs: `rows` in `rows\\n  .filter(...)\\n  .map(...)`."""

    indent: int
    head: str
    looped: bool = False  # an earlier link already walks the collection


def scan_text(path: str, suffix: str, lines: list[str]) -> list[Finding]:
    findings: list[Finding] = []
    loops: list[TextLoop] = []
    functions: list[FunctionFrame] = []
    chains = [Chain(-1, "")]
    context = file_context(lines, suffix)
    declared: dict[str, bool] = {}
    previous = ""

    for line in code_lines(context.lines):
        number, indent, code = line
        continues_chain = code.startswith(".")
        if code.startswith(CONTINUATION_PREFIXES):
            loops = [loop for loop in loops if loop.indent < indent or (loop.indent == indent and (loop.keyword or loop.consume_closers(code)))]
        else:
            loops = [loop for loop in loops if loop.indent < indent]  # complexity: ignore (bounded by nesting depth)
            functions = [frame for frame in functions if frame.indent < indent]  # complexity: ignore (bounded by nesting depth)
            chain_limit = indent + 1 if continues_chain else indent
            chains = [chain for chain in chains if chain.indent < chain_limit]  # complexity: ignore (bounded by nesting depth)
            if not continues_chain:
                chains.append(Chain(indent, code))
        name = function_name(code)
        nested_component = calls.COMPONENT_NAME_RE.match(name) and any(calls.COMPONENT_NAME_RE.match(frame.name) for frame in functions)
        if name or calls.opens_anonymous_function(code):
            functions.append(FunctionFrame(indent, name, bool(calls.ASYNC_RE.search(code)), number))
        function = next((frame.name for frame in reversed(functions) if frame.name), MODULE_SCOPE)
        for _, collection, linear in collection_declarations(code):  # complexity: ignore (matches on one line)
            declared[collection] = linear

        if loops:
            loops[-1].read_params(code)
        chain = chains[-1]
        opened = keyword_loop(line, loops)
        line_loops = [opened] if opened else []
        if "." in code and suffix not in CPP_SUFFIXES:
            line_loops += callback_loops(line, loops, line_loops, chain)
        found = []
        if loops or line_loops:
            found += line_findings(line, loops, line_loops, context, declared, function)
            found += repeated_work(line, loops, line_loops, context)
        found += function_findings(line, loops, line_loops, functions, context, function)
        key_lookup = context.key_list.search(code) if context.key_list else None
        full_scan = calls.filter_to_read_one_column(code, previous, *context.full_filter) if context.full_filter else None
        if full_scan is not None and suffix in calls.KOTLIN_SUFFIXES and code.startswith(".") and open_brackets(code[:full_scan]) <= 0:
            full_scan = None  # over a `Flow` or a sequence it stops at the first match, and only the lines above say which one it is
        whole_passes = [
            ("full-scan-for-first", full_scan),
            ("full-sort-for-top-k", sort_for_top_k_column(code)),
            ("key-list-for-lookup", key_lookup.start() if key_lookup else None),
        ]
        if key_lookup:
            found = [(kind, depth) for kind, depth in found if kind != "membership-in-loop"]  # the same search, and a set isn't needed
        found += [(rule, loop_depth(loops_covering(loops, line_loops, column))) for rule, column in whole_passes if column is not None]
        if calls.LOCALE_COMPARATOR_RE.search(code):
            found.append(("construct-in-loop", loop_depth(loops) + 1))
        if suffix in calls.JSX_SUFFIXES and (nested_component or calls.churns_identity(code, previous)):
            found.append(("render-identity-churn", 1))
        if calls.CPP_COPIED_ELEMENT_RE.search(code):
            found.append(("deep-copy-in-loop", loop_depth(loops) + 1))
        if number in context.render_lines and RENDER_TRANSFORM_RE.search(code):
            found.append(("render-derived-work", 1))
        findings += [Finding(path, number, function, kind, max(1, depth), "low") for kind, depth in found]  # complexity: ignore (per line)

        assigned = assigned_names(code) if loops else set()
        if assigned and not collection_rebuild(line, context):
            loops[-1].fresh |= assigned
        if line_loops:
            chain.looped = True
        loops += [loop for loop in line_loops if loop.body[1] == len(code)]
        previous = code

    return findings
