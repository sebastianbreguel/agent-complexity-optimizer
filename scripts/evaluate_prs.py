#!/usr/bin/env python3
"""Measure whether the linter flags the code that real, merged performance PRs changed.

For each PR in a list, scan the changed source files at its merge base and at its head:

  flagged    a finding sits on a line the PR changed, or next to one
  explained  such a finding is also gone after the PR, from that function and from the file's total:
             the stronger signal, and still an upper bound

Neither proves the finding names the PR's exact cause. `findings/KLOC` is the noise a reader pays for it.

The first run downloads the files with `gh` into the cache; later runs are offline.

Usage:
  python3 scripts/evaluate_prs.py                          # every list in benchmarks/
  python3 scripts/evaluate_prs.py --list benchmarks/prs-dev.json --details
  python3 scripts/evaluate_prs.py --scanner OTHER/analyze_complexity.py   # compare another version
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath

ROOT = Path(__file__).resolve().parent.parent
SCANNER = ROOT / "skills" / "complexity-optimizer" / "scripts" / "analyze_complexity.py"
LISTS = [ROOT / "benchmarks" / f"prs-{name}.json" for name in ("own", "dev", "heldout")]
CACHE = Path.home() / ".cache" / "agent-complexity-optimizer" / "prs"
# Fixed here instead of read from the scanner, so two scanner versions are judged on the same PRs.
SOURCE_SUFFIXES = {
    ".py", ".pyx", ".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs", ".java", ".go", ".rb", ".cs", ".rs", ".kt",
    ".scala", ".c", ".cc", ".cpp", ".h", ".hpp", ".sh",
}  # fmt: skip
NON_PRODUCT_RE = re.compile(r"(^|/)(tests?|__tests__|specs?|asv_bench|bench\w*|docs?|examples?|testing)/|(^|/)(test_|conftest)|[._-](test|spec)\.")
HUNK_RE = re.compile(r"@@ -(\d+)")
DOWNLOADS_AT_ONCE = 8
SCANS_AT_ONCE = 4


@dataclass
class Outcome:
    pr: str
    title: str
    lines: int = 0
    findings: int = 0
    flagged: Counter = field(default_factory=Counter)
    explained: Counter = field(default_factory=Counter)
    skipped: str = ""


def github(path: str, *headers: str) -> bytes:
    flags = [part for header in headers for part in ("-H", header)]
    result = subprocess.run(["gh", "api", path, *flags], capture_output=True, timeout=60)
    if result.returncode:
        raise RuntimeError(result.stderr.decode(errors="replace").strip()[:200])
    return result.stdout


def lines_near_change(patch: str) -> set[int]:
    """Old-file lines the patch removes, plus the lines right before and after each edit."""
    lines, old = set(), 0
    for line in patch.splitlines():
        hunk = HUNK_RE.match(line)
        if hunk:
            old = int(hunk.group(1))
        elif line.startswith("+"):
            lines |= {old - 1, old}
        elif line.startswith("-"):
            lines |= {old - 1, old, old + 1}
            old += 1
        elif not line.startswith("\\"):
            old += 1
    return lines


def is_product_source(path: str) -> bool:
    parts = PurePosixPath(path)
    safe = not parts.is_absolute() and ".." not in parts.parts
    return safe and parts.suffix in SOURCE_SUFFIXES and not NON_PRODUCT_RE.search(path)


def case_id(case: dict) -> str:
    return f"{case['repo']}#{case['number']}"


def case_folder(case: dict) -> Path:
    return CACHE / f"{case['repo'].replace('/', '__')}__{case['number']}"


def fetch_pull(repo: str, number: int) -> dict:
    pull = json.loads(github(f"repos/{repo}/pulls/{number}"))
    head = pull["head"]["sha"]
    base = json.loads(github(f"repos/{repo}/compare/{pull['base']['sha']}...{head}"))["merge_base_commit"]["sha"]
    files = json.loads(github(f"repos/{repo}/pulls/{number}/files?per_page=100"))
    patches = {f["filename"]: f["patch"] for f in files if f["status"] == "modified" and f.get("patch")}
    return {"before": base, "after": head, "patches": patches}


def download(case: dict) -> dict[str, str]:
    """Cache both versions of every changed source file; return each file's patch.

    Counting and line matching run again each time. Delete the cache after changing which files are kept:
    `fetch_pull` stores only modified ones, and `scan` reads every file saved in the folder."""
    folder = case_folder(case)
    saved = folder / "pull.json"
    if not saved.exists():
        folder.mkdir(parents=True, exist_ok=True)
        saved.write_text(json.dumps(fetch_pull(case["repo"], case["number"])))
    pull = json.loads(saved.read_text())
    patches = {name: patch for name, patch in pull["patches"].items() if is_product_source(name)}
    for name in patches:
        for side in ("before", "after"):
            target = folder / side / name
            if not target.exists():
                content = github(f"repos/{case['repo']}/contents/{name}?ref={pull[side]}", "Accept: application/vnd.github.raw")
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(content)
    return patches


def scan(scanner: Path, folder: Path) -> dict:
    command = [sys.executable, str(scanner), str(folder), "--format", "json", "--max-findings", "1000000"]
    result = subprocess.run(command, capture_output=True, text=True, timeout=120)
    if result.returncode:
        raise RuntimeError(result.stderr.strip()[-200:])
    return json.loads(result.stdout)


def judge(case: dict, scanner: Path) -> Outcome:
    outcome = Outcome(case_id(case), case["title"])
    patches = download(case)
    if not patches:
        outcome.skipped = "no source file modified"
        return outcome
    before, after = (scan(scanner, case_folder(case) / side) for side in ("before", "after"))
    outcome.lines, outcome.findings = before["scanned_lines"], len(before["findings"])
    near_change = {name: lines_near_change(patch) for name, patch in patches.items()}

    def dropped(*fields: str) -> set[tuple]:
        count_before, count_after = (Counter(tuple(f[name] for name in fields) for f in report["findings"]) for report in (before, after))
        return {key for key, count in count_before.items() if count_after[key] < count}

    # A renamed function loses its findings too; the file's total only drops when one is really gone.
    gone_from_function, gone_from_file = dropped("path", "function", "kind"), dropped("path", "kind")
    for f in before["findings"]:
        if f["line"] in near_change.get(f["path"], ()):
            outcome.flagged[f["kind"]] += 1
            if (f["path"], f["function"], f["kind"]) in gone_from_function and (f["path"], f["kind"]) in gone_from_file:
                outcome.explained[f["kind"]] += 1
    return outcome


def verdict(outcome: Outcome) -> str:
    if outcome.skipped:
        return "skip"
    if outcome.explained:
        return "EXPLAINED"
    return "flagged" if outcome.flagged else "miss"


def share(part: int, whole: int) -> str:
    return f"{part}/{whole} ({part / whole:.0%})" if whole else "—"


def summarize(name: str, outcomes: list[Outcome], details: bool) -> str:
    judged = [o for o in outcomes if not o.skipped]
    lines, findings = sum(o.lines for o in judged), sum(o.findings for o in judged)
    kinds = Counter(kind for o in judged for kind in o.flagged)
    explained = Counter(kind for o in judged for kind in o.explained)
    out = [
        f"## {name}",
        f"PRs judged {len(judged)} (skipped {len(outcomes) - len(judged)})",
        f"flagged    {share(sum(bool(o.flagged) for o in judged), len(judged))}",
        f"explained  {share(sum(bool(o.explained) for o in judged), len(judged))}",
        f"findings/KLOC {1000 * findings / max(lines, 1):.1f}  ({findings} in {lines:,} lines)",
        "",
        f"{'rule':<28}{'PRs flagged':>12}{'explained':>11}",
        *(f"{kind:<28}{count:>12}{explained[kind]:>11}" for kind, count in kinds.most_common()),
    ]
    if details:
        out.append("")
        for o in outcomes:
            out.append(f"{verdict(o):<10}{o.pr:<44}{o.title[:70]}  {','.join(o.explained or o.flagged)}")
    return "\n".join(out)


def download_error(case: dict) -> str:
    try:
        download(case)
    except (RuntimeError, subprocess.TimeoutExpired) as exc:
        return str(exc) or type(exc).__name__
    return ""


def main() -> int:
    parser = argparse.ArgumentParser(description="Does the linter flag the code that merged performance PRs changed?")
    parser.add_argument("--list", type=Path, action="append", help="JSON list of {repo, number, title}.")
    parser.add_argument("--scanner", type=Path, default=SCANNER)
    parser.add_argument("--details", action="store_true", help="Also print one line per PR.")
    args = parser.parse_args()
    incomplete = False
    for path in args.list or LISTS:
        cases = json.loads(path.read_text())
        with ThreadPoolExecutor(DOWNLOADS_AT_ONCE) as pool:
            errors = list(pool.map(download_error, cases))
        ready = [case for case, error in zip(cases, errors) if not error]
        with ThreadPoolExecutor(SCANS_AT_ONCE) as pool:
            outcomes = list(pool.map(lambda case: judge(case, args.scanner.resolve()), ready))
        print(summarize(path.stem, outcomes, args.details))
        if len(ready) < len(cases):
            incomplete = True
            print(f"INCOMPLETE: {len(cases) - len(ready)} PRs not downloaded, see stderr")
        for case, error in zip(cases, errors):
            if error:
                print(f"not downloaded: {case_id(case)}: {error}", file=sys.stderr)
        print()
    return 1 if incomplete else 0


if __name__ == "__main__":
    raise SystemExit(main())
