"""Unit tests for the regex scanner's scope tracking: enclosing function names and blanked strings."""

import pytest

from complexity_scanner.scanners import scan_source
from complexity_scanner.scanners.text_heuristics import code_only, scan_text

NESTED_BODY = ["    for (const a of listA) {", "      for (const b of listB) {", "        use(a, b);", "      }", "    }"]


@pytest.mark.parametrize(
    ("header", "suffix", "expected"),
    [
        (["  async syncAll(orders: Order[]): Promise<void> {"], ".ts", "syncAll"),
        (["  async runDailyMaintenance(input?: {", "    days?: number;", "  }): Promise<void> {"], ".ts", "runDailyMaintenance"),
        (["  private async load(", "    id: string,", "  ): Promise<void> {"], ".ts", "load"),
        (["export function Table({", "  rows,", "}: TableProps) {"], ".tsx", "Table"),
        (["const handler = async (req, res) => {"], ".js", "handler"),
        (["func (s *Server) Handle(w http.ResponseWriter) {"], ".go", "Handle"),
        (["  public List<String> names(int id) throws IOException {"], ".java", "names"),
        (["  public List<String> names(", "      int id) {"], ".java", "names"),
        (["fun build(parts: List<String>): String {"], ".kt", "build"),
    ],
)
def test_enclosing_function_name(header, suffix, expected):
    findings = scan_text("file" + suffix, suffix, header + NESTED_BODY + ["}"])
    assert [f.function for f in findings if f.kind == "nested-loop"] == [expected]


def test_strings_and_comments_are_blanked():
    code, _ = code_only('const label = "for each item"; // for later', "", ".ts")
    assert "for" not in code


def test_multiline_template_is_skipped():
    lines = ["const text = `", "  for every item while we wait", "`;", "for (const x of xs) {", "  for (const y of ys) {}", "}"]
    assert [f.line for f in scan_text("t.ts", ".ts", lines)] == [5]


def test_a_file_does_not_change_what_the_next_one_reports():
    def nested_loops() -> list[int]:
        return [f.line for f in scan_text("b.kt", ".kt", ["users.forEach {", "    team.members.forEach { print(it) }", "}"])]

    assert nested_loops() == [2]
    scan_text("a.kt", ".kt", ["orders.map {", "    team -> team.name", "}"])  # binds `team` in its own callback
    assert nested_loops() == [2]


@pytest.mark.parametrize(
    ("rule", "depth", "python", "typescript"),
    [
        (
            "blocking-call-in-async",
            1,
            "import time\nasync def f(rows):\n    for row in rows:\n        time.sleep(1)\n",
            "async function f(rows) {\n  for (const row of rows) {\n    readFileSync(path);\n  }\n}\n",
        ),
        (
            "full-scan-for-first",
            1,
            "for row in rows:\n    print([x for x in xs if x.ok][0])\n",
            "for (const row of rows) {\n  print(xs.filter((x) => x.ok)[0]);\n}\n",
        ),
        (
            "full-scan-for-first",
            2,
            "for row in rows:\n    first = [[x for x in xs if x.key == key][0] for key in keys]\n",
            "for (const row of rows) {\n  const first = keys.map((key) => xs.filter((x) => x.key === key)[0]);\n}\n",
        ),
        (
            "blocking-call-in-async",
            2,
            "import time\nasync def f(rows):\n    for row in rows:\n        for x in xs: time.sleep(1)\n",
            "async function f(rows) {\n  for (const row of rows) {\n    for (const x of xs) { readFileSync(x); }\n  }\n}\n",
        ),
        (
            "full-sort-for-top-k",
            1,
            "for row in rows:\n    print(sorted(row.xs)[:3])\n",
            "for (const row of rows) {\n  print(row.xs.sort().slice(0, 3));\n}\n",
        ),
    ],
    ids=lambda value: "" if "\n" in str(value) else str(value),
)
def test_loop_depth_is_the_same_in_every_language(rule: str, depth: int, python: str, typescript: str) -> None:
    depths = [
        finding.depth
        for suffix, text in ((".py", python), (".ts", typescript))
        for finding in scan_source("sample" + suffix, suffix, text, text.splitlines())
        if finding.kind == rule
    ]
    assert depths == [depth, depth]


@pytest.mark.parametrize(
    ("suffix", "statement"),
    [
        (".go", 'return regexp.MustCompile("a+").MatchString(text)'),
        (".go", 'return regexp.MatchString("a+", text)'),
        (".java", 'return Pattern.compile("a+").matcher(text).matches();'),
        (".java", 'return text.matches("a+");'),
        (".scala", 'return Pattern.compile("a+").matcher(text).matches()'),
        (".scala", 'return text.replaceAll("a+", "b")'),
        (".kt", 'return Pattern.compile("a+").matcher(text).matches()'),
        (".kt", 'return Regex("a+").matches(text)'),
        (".kt", 'return "a+".toRegex().matches(text)'),
        (".cs", 'return new Regex("a+").IsMatch(text);'),
        (".rs", 'return Regex::new("a+").unwrap().is_match(text);'),
    ],
)
def test_a_call_that_compiles_a_pattern_is_known_in_and_out_of_a_loop(suffix: str, statement: str) -> None:
    """The two rules keep a list of these calls each."""
    alone = ["func check(text) {", "    " + statement, "}"]
    in_a_loop = ["func check(text) {", "    while (next()) {", "        " + statement, "    }", "}"]
    assert [finding.kind for finding in scan_text("check" + suffix, suffix, alone)] == ["regex-compile-per-call"]
    assert [finding.kind for finding in scan_text("check" + suffix, suffix, in_a_loop)] == ["regex-compile-in-loop"]
