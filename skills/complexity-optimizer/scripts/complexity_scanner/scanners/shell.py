"""Shell scanner: processes started once per loop iteration (low confidence, line based)."""

import re

from ..findings import MODULE_SCOPE, Finding

COMMAND_START = r"(?:^|[;&|({]|\bdo\b|\bthen\b|\belse\b)\s*"
LOOP_RE = re.compile(COMMAND_START + r"(for|while|until)\b(?!\s*\((?!\())([^;]*)")  # `for (i = 1; ...)` is awk
DONE_RE = re.compile(r"^\s*done\b(?!=)|(?:[;&)}]|\b(?:fi|esac)\s)\s*done\b(?=\s*(?:$|[;|&<>)}\\#]|\d))")  # not `echo "$(date) done"`
# `slug() {`, `function slug() {` or `function slug {`
FUNCTION_RE = re.compile(r"^\s*(?:function\s+(?=[\w:-]+\s*(?:\(\)\s*)?(?:\{|$))|(?=[\w:-]+\s*\(\)))([A-Za-z_][\w:-]*)")
COMMENT_RE = re.compile(r"(?:^\s*#|\s#\s).*$")
HEREDOC_RE = re.compile(r"(?<!<)<<-?\s*(?:([\"'])([\w.-]+)\1|\\?([A-Za-z_]\w*))")
FOR_HEADER_RE = re.compile(r"\bfor\b[^;]*")
# `for side in left "$(default_side)"`: a fixed list written in the script, not data. `"${items[@]}"` is data.
FIXED_WORD = r"(?:[^\s\"$*?`]+|\"(?:[^\"@*`$]|\$(?!\()|\$\([^)]*\))*\")"
FIXED_LIST_RE = re.compile(rf"^\s+\w+\s+in(?:\s+{FIXED_WORD})+\s*$")
# `while [ $# -gt 0 ]` walks the script's own arguments.
ARGUMENT_LOOP_RE = re.compile(r"\$#")
TEXT_TOOLS = r"(?:basename|dirname|sed|awk|cut|tr|grep|head|tail|wc|expr)\b"
PROCESS_RE = re.compile(rf"(?:\$\(|`)\s*{TEXT_TOOLS}|\b(?:echo|printf)\b[^|]*\|\s*{TEXT_TOOLS}")

# `$(format_size "$n")`: a function of this script, run in a forked subshell to capture its output.
SUBSHELL_RE = re.compile(r"\$\(\s*([A-Za-z_][\w:-]*)")


def without_heredocs(lines: list[str]) -> list[str]:
    """Blank the text between `<<EOF` and `EOF`: help pages and inline Python are not shell."""
    kept, terminator = [], ""
    possible_terminators = {line.strip() for line in lines}
    for line in lines:
        kept.append("" if terminator else line)
        if terminator:
            terminator = "" if line.strip() == terminator else terminator
            continue
        opened = HEREDOC_RE.search(COMMENT_RE.sub("", line))
        word = opened.group(2) or opened.group(3) if opened else ""
        if word in possible_terminators:  # `1 << BITS` never finds one
            terminator = word
    return kept


def scan_shell(path: str, lines: list[str]) -> list[Finding]:
    findings: list[Finding] = []
    lines = without_heredocs(lines)
    loops: list[bool] = []  # one entry per open loop: does it walk data?
    function = MODULE_SCOPE
    own_functions = {match.group(1) for match in map(FUNCTION_RE.match, lines) if match}
    for number, raw in enumerate(lines, start=1):
        code = COMMENT_RE.sub("", raw)
        declared = FUNCTION_RE.match(code)
        if declared:
            function = declared.group(1)
        elif code.startswith("}"):
            function = MODULE_SCOPE
            loops.clear()  # no loop outlives its function: recover from a `for` inside a quoted text
        # What runs once per item: a `for` header is expanded once, and so is `done < <(...)`.
        repeated = code if any(loops) else FOR_HEADER_RE.sub("", code)
        loops += [not (FIXED_LIST_RE.match(header) or ARGUMENT_LOOP_RE.search(header)) for _, header in LOOP_RE.findall(code)]
        repeated = DONE_RE.split(repeated, maxsplit=1)[0]
        starts_process = PROCESS_RE.search(repeated) or any(name in own_functions for name in SUBSHELL_RE.findall(repeated))
        if any(loops) and starts_process:
            findings.append(Finding(path, number, function, "process-per-item", sum(loops), "low"))
        if declared and code.rstrip().endswith("}"):  # `log() { echo "$1"; }`
            function = MODULE_SCOPE
        for _ in DONE_RE.findall(code):
            if loops:
                loops.pop()
    return findings
