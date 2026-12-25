"""The rule catalog is complete, every rule is proven by a labeled case, and docs/rules.md matches it."""

import pytest
from complexity_scanner.rules import RULES
from render_rules import TARGET, render, languages_per_rule

DOCUMENTED = sorted(name for name in RULES if name != "parse-error")


@pytest.mark.parametrize("name", DOCUMENTED)
def test_rule_is_documented_and_has_a_case(name: str) -> None:
    rule = RULES[name]
    assert all([rule.message, rule.suggestion, rule.bad, rule.good, rule.trap]), f"{name}: incomplete entry in rules.py"
    assert languages_per_rule().get(name), f"{name}: no `expect: {name}` line in tests/cases/"


def test_rules_page_is_current() -> None:
    assert TARGET.read_text(encoding="utf-8") == render(), "Run: python3 scripts/render_rules.py"
