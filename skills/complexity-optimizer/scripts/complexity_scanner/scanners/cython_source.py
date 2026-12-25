"""Rewrite Cython as Python with the same line numbers, so the AST scanner can read .pyx files.

Only the shape matters: types, casts and C declarations are dropped. A line that still doesn't
parse is replaced by `pass`, so one unknown construct doesn't hide the rest of the file.
"""

import ast
import re

MAX_UNPARSED_LINES = 80
MAX_STATEMENT_LINES = 20
CIMPORT_RE = re.compile(r"^([ \t]*)(?:from[ \t]+[\w.]+[ \t]+)?cimport\b(?:[^\n(]*\([^)]*\)|[^\n]*)", re.MULTILINE)
CAST_RE = re.compile(r"(?<=[=(,+\-*/\[ ])<(?![^<>\n]*\b(?:and|or|not|in|is|if|else)\b)[ ]*[A-Za-z_][\w.]*(?:[ ]+[\w.]+)*[ ]*(?:\[(?:[^\[\]=]|\[[^\]\n]*\])*\])?[ ]*\**\??[ ]*>[ ]*(?=[\w(&\"'\[\n-])")
ADDRESS_OF_RE = re.compile(r"(^[ \t]*|[(,=][ ]*)&(?=[A-Za-z_])", re.MULTILINE)
FOR_FROM_RE = re.compile(r"\bfor[ ]+(\w+)[ ]+from[ ]+(.+?)[ ]*<=?[ ]*\1[ ]*<=?[ ]*([^:\n]+?)(?:[ ]+by[ ]+[^:\n]+)?:")
FUNCTION_START_RE = re.compile(r"^([ \t]*)(?:(?:cdef|cpdef)\b(?:[ ]+\([^()\n]*\))?(?:\[[^\]\n]*\]|[^\n=(\[])*?|(?:async[ ]+)?def[ ]+)(\w+)[ ]*\(", re.MULTILINE)
# What may stand between `)` and the end of a function header.
FUNCTION_END_RE = re.compile(r"[ \t]*(?:->[^\n]+?)?(?:noexcept|except\b(?:[ ]*[?*+]{1,2})?(?:[ ]*-?(?!(?:noexcept|except|with|nogil)\b)\w[\w.]*(?![\w.]))?|with[ ]+gil|nogil|[ ])*:(?=[ \t]*(?:#[^\n]*)?$|[ ]+\S)", re.MULTILINE)
BLOCK_RE = re.compile(r"^([ \t]*)(?:ctypedef[ ]+(?:fused|(?:packed[ ]+)?struct|union|enum)\b.*|(?:cdef|cpdef)(?:[ ]+(?:nogil|public|readonly|extern\b.*|(?:packed[ ]+)?struct\b.*|enum\b.*|union\b.*|public[ ]+enum\b.*))?)[ ]*:[ \t]*$")
CLASS_RE = re.compile(r"^([ \t]*)cdef[ ]+(?:public[ ]+|api[ ]+)*class\b")
DECLARATION_RE = re.compile(r"^([ \t]*)(?:cdef|cpdef|ctypedef)[ ]+(.*)$")
OPENING, CLOSING = "([{", ")]}"


def split_top_level(text: str, separator: str) -> list[str]:
    """Split outside brackets: `np.ndarray[a, ndim=1] x, y` on "," -> two parts."""
    parts, depth, start = [], 0, 0
    for i, char in enumerate(text):
        if char in OPENING:
            depth += 1
        elif char in CLOSING:
            depth -= 1
        elif char == separator and depth == 0:
            parts.append(text[start:i])
            start = i + 1
    return [*parts, text[start:]]


def closing_paren(text: str, opening: int) -> int:
    depth = 0
    for i in range(opening, len(text)):
        depth += (text[i] in OPENING) - (text[i] in CLOSING)
        if depth == 0:
            return i
    return -1


def last_word(text: str) -> str:
    words = re.findall(r"[A-Za-z_]\w*", text)
    return words[-1] if words else ""


def untyped_parameter(parameter: str) -> str:
    """`np.ndarray[double] xs not None = None` -> `xs = None`; `xs: set = None` stays as it is."""
    text = parameter.strip()
    if text.startswith("*") or re.match(r"\w+[ ]*:", text):
        return text
    declared, *default = split_top_level(text, "=")
    declared = split_top_level(declared, ":")[0]
    name = last_word(re.sub(r"\b(?:not|or)[ ]+None\b", "", declared))
    return f"{name}={default[0].strip()}" if default else name


def untype_functions(text: str) -> str:
    pieces, position = [], 0
    for match in FUNCTION_START_RE.finditer(text):
        end = closing_paren(text, match.end() - 1)
        tail = FUNCTION_END_RE.match(text, end + 1) if end != -1 else None
        if match.start() < position or not tail:
            continue
        signature = re.sub(r"#[^\n]*", "", text[match.end() : end])
        parameters = ", ".join(filter(None, map(untyped_parameter, split_top_level(signature, ","))))
        lines_kept = "\n" * text.count("\n", match.start(), tail.end())
        pieces += [text[position : match.start()], f"{match.group(1)}def {match.group(2)}({parameters}{lines_kept}):"]
        position = tail.end()
    return "".join([*pieces, text[position:]])


def untype_line(line: str) -> str:
    if CLASS_RE.match(line):
        return CLASS_RE.sub(r"\1class", line)
    if BLOCK_RE.match(line):
        return BLOCK_RE.sub(r"\1if True:", line)
    declaration = DECLARATION_RE.match(line)
    if not declaration:
        return line
    indent, body = declaration.groups()
    body = body.split(" #")[0]
    typed, *value = split_top_level(body, "=")
    if not value:
        return f"{indent}pass"
    if sum(body.count(c) for c in OPENING) != sum(body.count(c) for c in CLOSING) or body.endswith("\\"):
        return f"{indent}{last_word(typed)} = {'='.join(value).strip()}"  # the value goes on in the next lines
    assignments = []
    for declared in split_top_level(body, ","):
        name, *value = split_top_level(declared, "=")
        if value:
            assignments.append(f"{last_word(name)} = {'='.join(value).strip()}")
    return indent + "; ".join(assignments)


def untype_lines(lines: list[str]) -> list[str]:
    """Each line as Python. Inside `cdef:` or `cdef extern:`, a line is a declaration without its `cdef`."""
    untyped = []
    block_indent: int | None = None
    open_brackets, dropped = 0, False  # of a declaration that goes on in the next lines
    for line in lines:
        text = line.strip()
        indent = line[: len(line) - len(line.lstrip())]
        if open_brackets > 0:
            open_brackets += bracket_balance(text)
            untyped.append("" if dropped else line)
            continue
        if text and block_indent is not None and len(indent) <= block_indent:
            block_indent = None
        if block_indent is None or not text or text.startswith("#"):
            if BLOCK_RE.match(line):
                block_indent = len(indent)
            untyped.append(untype_line(line))
            continue
        declaration = f"{indent}if True:" if text.endswith(":") else untype_line(f"{indent}cdef {text}")
        open_brackets, dropped = bracket_balance(text), declaration.strip() == "pass"
        untyped.append(declaration)
    return untyped


def cython_to_python(text: str) -> str:
    text = CIMPORT_RE.sub(lambda m: m.group(1) + "pass" + "\n" * m.group().count("\n"), text)
    text = CAST_RE.sub(lambda m: "\n" * m.group().count("\n"), text)
    text = FOR_FROM_RE.sub(r"for \1 in range(\2, \3):", text)
    text = untype_functions(ADDRESS_OF_RE.sub(r"\1", text))
    return "\n".join(untype_lines(text.split("\n")))


def bracket_balance(line: str) -> int:
    return sum((char in OPENING) - (char in CLOSING) for char in line)


def statement_bounds(lines: list[str], index: int) -> tuple[int, int]:
    """First and last line of the bracketed statement around `index` (a C prototype may span several lines)."""
    first, last, open_brackets = index, index, 0
    for candidate in range(index - 1, max(-1, index - MAX_STATEMENT_LINES), -1):
        open_brackets += bracket_balance(lines[candidate])
        if open_brackets > 0:
            first = candidate
            break
    balance = sum(map(bracket_balance, lines[first : last + 1]))
    while balance > 0 and last + 1 < min(len(lines), first + MAX_STATEMENT_LINES):
        last += 1
        balance += bracket_balance(lines[last])
    return first, last


def parse_cython(text: str) -> ast.Module:
    lines = cython_to_python(text).split("\n")
    replaced: set[int] = set()
    while len(replaced) < MAX_UNPARSED_LINES:
        try:
            return ast.parse("\n".join(lines))
        except SyntaxError as exc:
            index = (exc.lineno or 1) - 1
            if index in replaced or index >= len(lines):
                raise
            first, last = statement_bounds(lines, index)
            replaced.update(range(first, last + 1))
            line = lines[first]
            indent = line[: len(line) - len(line.lstrip())]
            opens_block = lines[last].rstrip().endswith(":")
            lines[first : last + 1] = [indent + ("if True:" if opens_block else "pass"), *[""] * (last - first)]
    return ast.parse("\n".join(lines))
