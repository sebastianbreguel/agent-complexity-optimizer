"""Heuristic complexity hotspot scanner. Run it through `analyze_complexity.py` (next to this package).

Original: https://github.com/Kappaemme-git/codex-complexity-optimizer
"""

import sys

# Checked here because analyze_complexity.py and verdicts.py import this package before anything that needs 3.10.
if sys.version_info < (3, 10):
    sys.stderr.write("The linter needs Python 3.10 or newer; this is {}.{}.\n".format(*sys.version_info[:2]))
    sys.exit(2)
