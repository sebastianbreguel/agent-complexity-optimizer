"""scripts/evaluate_prs.py: which lines count as changed, which files are safe to download, and what counts as explained."""

import json
import sys
from pathlib import Path

import evaluate_prs
import pytest
from evaluate_prs import SCANNER, is_product_source, judge, lines_near_change

CASE = {"repo": "owner/name", "number": 1, "title": "Faster"}
QUERY_LOOP = "def {name}(ids, db):\n    for i in ids:\n        db.query(i)\n"


def test_near_change_is_the_edit_and_one_line_around_it() -> None:
    assert lines_near_change("@@ -10,3 +10,3 @@ def f():\n keep\n-removed\n+added\n keep") == {10, 11, 12}
    assert lines_near_change("@@ -10,2 +10,3 @@\n keep\n+inserted\n keep") == {10, 11}
    assert lines_near_change("@@ -40 +40 @@\n-last\n\\ No newline at end of file") == {39, 40, 41}


def test_only_product_source_inside_the_folder_is_downloaded() -> None:
    assert is_product_source("umap/umap_.py")
    assert is_product_source("hdbscan/_hdbscan_tree.pyx")
    for path in ("../outside.py", "/etc/hosts.py", "tests/test_umap.py", "docs/conf.py", "README.md"):
        assert not is_product_source(path), path


@pytest.fixture
def cached_pull(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(evaluate_prs, "CACHE", tmp_path)

    def save(before: str, after: str, patch: str) -> None:
        folder = evaluate_prs.case_folder(CASE)
        for side, text in (("before", before), ("after", after)):
            (folder / side).mkdir(parents=True)
            (folder / side / "app.py").write_text(text)
        (folder / "pull.json").write_text(json.dumps({"before": "a", "after": "b", "patches": {"app.py": patch}}))

    return save


def test_explained_needs_the_finding_to_leave_the_file(cached_pull) -> None:
    cached_pull(QUERY_LOOP.format(name="load"), QUERY_LOOP.format(name="load_all"), "@@ -1,3 +1,3 @@\n-old\n+new\n     for i in ids:\n-q\n+q")
    outcome = judge(CASE, SCANNER)
    assert outcome.flagged and not outcome.explained


def test_a_removed_loop_is_explained(cached_pull) -> None:
    cached_pull(QUERY_LOOP.format(name="load"), "def load(ids, db):\n    db.query(ids)\n", "@@ -2,2 +2 @@\n-loop\n-query\n+query")
    assert judge(CASE, SCANNER).explained == {"io-or-query-in-loop": 1}


def test_a_partial_download_fails_the_run(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    def refuse(path: str, *headers: str) -> bytes:
        raise RuntimeError("rate limited")

    listed = tmp_path / "prs.json"
    listed.write_text(json.dumps([CASE]))
    monkeypatch.setattr(evaluate_prs, "CACHE", tmp_path / "cache")
    monkeypatch.setattr(evaluate_prs, "github", refuse)
    monkeypatch.setattr(sys, "argv", ["evaluate_prs.py", "--list", str(listed)])
    assert evaluate_prs.main() == 1
    captured = capsys.readouterr()
    assert "INCOMPLETE: 1 PRs" in captured.out and "owner/name#1: rate limited" in captured.err
