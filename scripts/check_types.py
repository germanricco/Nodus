"""The type check of the app and of its tests, in one command.

    python scripts/check_types.py

The app is checked strictly (``strict`` in ``pyproject.toml``) from the project's root.
The tests are checked from their own folder: they import their helpers (``factories``,
``menus``) as top-level modules, which mypy can only name that way from there. Their
bodies are checked, but test functions and fixtures go without annotations.
"""

from __future__ import annotations

import subprocess
import sys

from _common import ROOT

APP = [sys.executable, "-m", "mypy"]
TESTS = [
    *APP,
    "--config-file",
    str(ROOT / "pyproject.toml"),
    "--cache-dir",
    str(ROOT / ".mypy_cache"),
    "--explicit-package-bases",
    # The bodies are checked, but none of what ``strict`` adds for the app: annotations,
    # whole generics, explicit re-exports. Checking a page after a key press also reads
    # to mypy as comparing two different constants.
    "--check-untyped-defs",
    "--allow-untyped-defs",
    "--allow-incomplete-defs",
    "--allow-untyped-calls",
    "--allow-any-generics",
    "--no-warn-return-any",
    "--implicit-reexport",
    "--no-strict-equality",
    ".",
]


def main() -> int:
    app = subprocess.run(APP, cwd=ROOT)
    tests = subprocess.run(TESTS, cwd=ROOT / "tests")
    return 1 if app.returncode or tests.returncode else 0


if __name__ == "__main__":
    sys.exit(main())
