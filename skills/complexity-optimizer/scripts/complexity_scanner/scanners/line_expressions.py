"""Read the expressions a line-based rule needs: what a loop walks, what a call searches, which names a line assigns."""

import re
from dataclasses import dataclass

from .naming import BOUNDED_ITERATION_LIMIT

IDENT_RE = re.compile(r"[A-Za-z_$][\w$]*")
WORD_RE = re.compile(r"[A-Za-z_]\w*")
OPENING, CLOSING = "([{", ")]}"
# Receivers are read backwards; the limit keeps a long minified line linear.
RECEIVER_WINDOW = 160
WRAPPED_ROOT_RE = re.compile(r"(?:Object\.(?:entries|values|keys)|Array\.from)\(\s*([A-Za-z_$][\w$]*)")

LOOP_VARIABLE = r"[\w$\[\]{}(),\s:&*<>?.]+?"
FOREACH_RES = [
    # `for (const x of xs)`, `for x in xs`, `foreach (var x in xs)`, `for _, x in ipairs(xs) do`
    re.compile(rf"\bfor(?:each)?\s*(?:await\s*)?\(?\s*(?P<targets>{LOOP_VARIABLE})\)?\s+(?:of|in)\s+(?P<iterable>.*)"),
    re.compile(r"\bfor\s+(?P<targets>[\w\s,]*?)\s*(?::?=\s*)?\brange\s+(?P<iterable>.*)"),  # Go
    re.compile(r"\bforeach\s*\(\s*(?P<iterable>.+?)\s+as\s+(?P<targets>[^)]+)\)"),  # PHP
    re.compile(r"\bfor\s*[({]?\s*(?P<targets>[\w\s(),]+?)\s*<-\s*(?P<iterable>.*)"),  # Scala, Elixir
    re.compile(r"\bfor\s*\(\s*(?P<targets>[^;=]*?)\s*(?<!:):(?!:)\s*(?P<iterable>.*)"),  # Java, C++
]
COUNTED_LOOP_RE = re.compile(r"\bfor\s*\(?[^;=]*?([A-Za-z_$][\w$]*)\s*:?=[^;]*;(?P<condition>[^;]*)")
# `new[] { a, b }` (C#, Java), `[]string{"a", "b"}` (Go).
ARRAY_LITERAL_RE = re.compile(r"(?:\bnew\s*\w*\s*\[\]|\[\][\w.*]+)\s*\{[^{}]*\}")
LIST_FACTORY_RE = re.compile(r"(?:listOf|setOf|arrayOf|List\.of|Set\.of|Arrays\.asList)(?=\()")
# `0..3`, `1 to 3`, R `1:3`, and the `3` of `3.times` or Go `range 3`.
LITERAL_RANGE_RE = re.compile(r"(?:\d+\s*(?:\.\.[.=<]?|:|\bto\b|\buntil\b)\s*)?(\d+)")
# `const std::string& x` declares `x`: a word before `::`, `<`, `&`, `*` or another word is a keyword or a type.
DECLARED_NAME_RE = re.compile(r"[A-Za-z_$][\w$]*(?![\w$])(?!\s*(?:::|[<&*])|\s+[\w$\[{(])")

CAST_RE = re.compile(r"\s+as\b.*")  # Swift `for case let section as Section in sections`

# Bounds of a range, not data to walk: `xs.slice(i + 1)` is the rest of the collection (pairwise, quadratic).
RANGE_CALLS = {"range", "slice", "subList", "subarray", "skip", "Skip", "drop", "dropFirst", "suffix", "min", "max", "seq", "seq_len", "until", "step"}
MEMBER_ACCESS_RE = re.compile(r"\s*(?:[?!]?\.(?!\.)|\??->|\$|::|[?!]?\[|\?\?|\|\|)")
ASSIGNMENT_RE = re.compile(r"^(?P<names>[^=!+\-/%^(]+?)\s*(?::=|=(?![=>~]))\s*(?P<value>.*)$")
DECLARATION_KEYWORDS_RE = re.compile(r"^(?:const|let|var|val|auto|final|local|my|mut)\b")


def closing_bracket(code: str, opening: int) -> int:
    """Column of the bracket that closes `code[opening]`; the end of the line when it closes further down."""
    depth = 0
    for column in range(opening, len(code)):
        depth += (code[column] in OPENING) - (code[column] in CLOSING)
        if depth == 0:
            return column
    return len(code)


def split_arguments(code: str, opening: int) -> list[str]:
    """Top-level arguments of the call whose `(` is at `opening`."""
    end = closing_bracket(code, opening)
    parts, depth, start = [], 0, opening + 1
    for column in range(opening + 1, end):
        depth += (code[column] in OPENING) - (code[column] in CLOSING)
        if code[column] == "," and depth == 0:
            parts.append(code[start:column].strip())
            start = column + 1
    return [*parts, code[start:end].strip()]


def receiver_expression(prefix: str) -> str:
    """The expression that ends `prefix`: `if (a && byId.get(order.id)` -> `byId.get(order.id)`."""
    end = len(prefix.rstrip())
    start, floor, depth = end, max(0, end - RECEIVER_WINDOW), 0
    while start > floor:
        char = prefix[start - 1]
        if char in CLOSING:
            depth += 1
        elif char in OPENING:
            if depth == 0:
                break
            depth -= 1
        elif depth == 0 and not (char.isalnum() or char in "_$.?!@"):
            if prefix[start - 2 : start] not in ("->", "::"):
                break
            start -= 1
        start -= 1
    return prefix[start:end].lstrip(".!?")


def root_word(expression: str) -> str:
    """Base variable: `order.items` -> "order", `Object.keys(byId)` -> "byId", `[...ids]` -> "ids"; "" for `0..n`."""
    match = WRAPPED_ROOT_RE.match(expression) or re.match(r"[(\[&*.\s]*(?:mut\s+)?([A-Za-z_$][\w$]*)", expression)
    return match.group(1) if match else ""


def runs_few_rounds(literal_range: re.Match | None) -> bool:
    """The only group that matched is the last number of a loop written with literals: `0..3`, `i < 3;`."""
    return literal_range is not None and int(literal_range[literal_range.lastindex]) <= BOUNDED_ITERATION_LIMIT


def is_small_literal(expression: str) -> bool:
    """`["base", "head"]` or `0..3`: walking it doesn't grow with input."""
    text = expression.strip().lstrip("&")
    if runs_few_rounds(LITERAL_RANGE_RE.fullmatch(text)):
        return True
    factory = LIST_FACTORY_RE.match(text)
    opening = factory.end() if factory else 0
    if not (factory or text.startswith("[")) or closing_bracket(text, opening) != len(text) - 1 or "..." in text:
        return False
    return len(split_arguments(text, opening)) <= BOUNDED_ITERATION_LIMIT


def innermost_open_bracket(text: str) -> int:
    depth = 0
    for column in range(len(text) - 1, -1, -1):
        depth += (text[column] in CLOSING) - (text[column] in OPENING)
        if depth < 0:
            return column
    return -1


def walks_iteration_data(expression: str, own: set[str]) -> bool:
    """True when `expression` comes from this iteration (`own` names), so walking it is not a cross product.

    `order.items`, `labels[order.id]` and `load(order)` qualify; `0..i` and `xs[i + 1:]` are the pairwise pattern."""
    own = {name.strip("$") for name in own}
    for match in WORD_RE.finditer(expression):
        before, after = expression[: match.start()], expression[match.end() :]
        if match.group() not in own or re.search(r"(?<!\.)\.$|->$|::$", before):
            continue
        if MEMBER_ACCESS_RE.match(after) or not (before.strip("($&* ") or after.strip(") ")):
            return True
        opening = innermost_open_bracket(before)
        if opening == -1:
            continue
        if before[opening] == "[":
            if not re.search(r":|\.\.", expression[opening : closing_bracket(expression, opening)]):
                return True
        elif before[opening] == "(":
            called = re.search(r"(\w+)\s*$", before[:opening])
            if called and called.group(1) not in RANGE_CALLS:
                return True
    return False


@dataclass
class LoopHeader:
    targets: set[str]  # names bound to the current element
    iterable: str  # what it walks: the collection, or the condition of a counted loop


def loop_header(code: str) -> LoopHeader | None:
    for pattern in FOREACH_RES:
        match = pattern.search(code)
        if match:
            targets = CAST_RE.sub("", match["targets"])
            return LoopHeader(set(DECLARED_NAME_RE.findall(targets)), until_header_end(match["iterable"]))
    return None


def counted_loop_header(code: str) -> LoopHeader | None:
    """`for (let i = 0; i < row.length; i++)`: the condition says what it walks."""
    match = COUNTED_LOOP_RE.search(code)
    return LoopHeader({match.group(1)}, match["condition"]) if match else None


def until_header_end(text: str) -> str:
    """Drop what follows the iterable: `xs) {`, `xs do`, `xs {`."""
    depth = 0
    for column, char in enumerate(text):
        if depth == 0 and char in ")}{":
            return text[:column].strip()
        depth += (char in OPENING) - (char in CLOSING)
    return re.sub(r"\s+do$|\s*:$", "", text.strip())


def assigned_names(code: str) -> set[str]:
    """Names a line gives a new value: `const { a, b } = load(id)` -> {"a", "b"}.

    Empty for `this.total = 1` and `seen[id] = x`, which change something that outlives the iteration,
    and for `rest = rest.next`, which carries the previous iteration's value along."""
    match = ASSIGNMENT_RE.match(code)
    if not match:
        return set()
    names = match["names"].strip()
    declared = DECLARATION_KEYWORDS_RE.sub("", names)
    if declared == names and re.search(r"\.|->|\]$", names):
        return set()
    return set(IDENT_RE.findall(declared)).difference(re.findall(r"(?<![\w$.])[A-Za-z_$][\w$]*", match["value"]))
