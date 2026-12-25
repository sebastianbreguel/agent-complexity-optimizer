"""What a finding is."""

from dataclasses import dataclass

MODULE_SCOPE = "<module>"


@dataclass
class Finding:
    path: str
    line: int
    function: str
    kind: str
    depth: int  # loops (that grow with input) enclosing the pattern
    confidence: str  # "high" for AST findings, "low" for regex heuristics
    severity: str = ""
    score: float = 0.0
    context: str = "app"  # "one-off" for migrations, seeds, scripts
    status: str = ""  # "new" or "known" when compared with a baseline
    code: str = ""
    message: str = ""
    suggestion: str = ""
