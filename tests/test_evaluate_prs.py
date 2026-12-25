"""Pure helpers of scripts/evaluate_prs.py: which lines a patch touches and which files are safe to download."""

from evaluate_prs import changed_lines, is_product_source


def test_changed_lines_are_old_file_positions() -> None:
    patch = "@@ -10,4 +10,5 @@ def f():\n keep\n-removed\n+added\n keep\n+inserted\n keep\n@@ -40 +41 @@\n-last\n\\ No newline at end of file"
    assert changed_lines(patch) == [11, 12, 13, 40]


def test_only_product_source_inside_the_folder_is_downloaded() -> None:
    assert is_product_source("umap/umap_.py")
    assert is_product_source("hdbscan/_hdbscan_tree.pyx")
    for path in ("../outside.py", "/etc/hosts.py", "tests/test_umap.py", "docs/conf.py", "README.md"):
        assert not is_product_source(path), path
