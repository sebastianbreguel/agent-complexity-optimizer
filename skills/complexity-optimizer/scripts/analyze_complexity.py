#!/usr/bin/env python3
"""Entrypoint for the complexity hotspot scanner (implementation in ./complexity_scanner).

Kept at this path so documented commands and already-installed agents keep working.
Python puts this file's directory on sys.path, which makes the package importable.
"""

import sys

if sys.version_info < (3, 10):
    sys.stderr.write("The linter needs Python 3.10 or newer; this is {}.{}.\n".format(*sys.version_info[:2]))
    sys.exit(2)

from complexity_scanner.cli import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())
