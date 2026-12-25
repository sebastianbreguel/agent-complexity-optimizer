"""Docs stay true to the repo: relative links resolve and the script paths shown in code blocks exist."""

from __future__ import annotations

import re
from pathlib import Path

import pytest
from benchmark_rules import NOT_MEASURED
from complexity_scanner.rules import RULES
from render_rules import LANGUAGES

ROOT = Path(__file__).resolve().parent.parent
PERF_SCOUT_REFERENCES = ROOT / "skills" / "complexity-optimizer" / "references" / "perf-scout"
DOCS = [
    ROOT / "README.md",
    ROOT / "CONTRIBUTING.md",
    *sorted((ROOT / "docs").glob("*.md")),
    *sorted(PERF_SCOUT_REFERENCES.glob("*.md")),
]

MARKDOWN_LINK = re.compile(r"\[[^\]]*\]\(([^)\s]+)\)")
HTML_IMAGE = re.compile(r'(?:src|srcset)="([^"]+)"')
CODE_BLOCK = re.compile(r"```[^\n]*\n(.*?)```", re.DOTALL)
REPO_SCRIPT = re.compile(r"(?<![\w/.])((?:skills|scripts|tests|agents)/[\w./-]+\.(?:py|js|md|yaml))")
HEADING = re.compile(r"^#+\s+(.*)$", re.MULTILINE)


def github_anchor(heading: str) -> str:
    """GitHub's anchor for a heading: lowercase, punctuation dropped, spaces to hyphens."""
    return re.sub(r"[^\w\- ]", "", heading.strip().lower()).replace(" ", "-")


def anchors_in(path: Path) -> set[str]:
    text = CODE_BLOCK.sub("", path.read_text())
    return {github_anchor(h) for h in HEADING.findall(text)}


def relative_links(doc: Path) -> list[str]:
    text = CODE_BLOCK.sub("", doc.read_text())
    links = MARKDOWN_LINK.findall(text) + HTML_IMAGE.findall(text)
    return [link for link in links if not re.match(r"[a-z]+:", link)]


@pytest.mark.parametrize("doc", DOCS, ids=lambda p: str(p.relative_to(ROOT)))
def test_relative_links_resolve(doc: Path) -> None:
    for link in relative_links(doc):
        target_text, _, anchor = link.partition("#")
        target = (doc.parent / target_text).resolve() if target_text else doc
        assert target.exists(), f"{doc.name}: broken link {link}"
        if anchor and target.suffix == ".md":
            assert anchor in anchors_in(target), f"{doc.name}: missing anchor {link}"


@pytest.mark.parametrize("doc", DOCS, ids=lambda p: str(p.relative_to(ROOT)))
def test_script_paths_in_code_blocks_exist(doc: Path) -> None:
    for block in CODE_BLOCK.findall(doc.read_text()):
        for script in REPO_SCRIPT.findall(block):
            assert (ROOT / script).exists(), f"{doc.name}: code block names missing file {script}"


def test_docs_are_checked() -> None:
    assert len(DOCS) >= 9, "docs/ and perf-scout reference pages should be part of the link check"


def test_readme_counts_are_current() -> None:
    readme = (ROOT / "README.md").read_text()
    rules = len(RULES) - 1  # parse-error reports a file, not a pattern
    assert set(re.findall(r"(\d+) rules\b", readme)) == {str(rules)}
    assert f"{rules - len(NOT_MEASURED)} of the {rules}" in readme
    assert f"{len(LANGUAGES)} languages" in readme
