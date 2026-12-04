"""Runs every test_* function. Needs the Python next to zotero-cli (see README)."""

import importlib
import inspect
import sys
import tempfile
from pathlib import Path

TESTS = Path(__file__).resolve().parent
# -I keeps the script folder off sys.path.
sys.path[:0] = [str(TESTS), str(TESTS.parent / "skills/quotegist/scripts")]

count = 0
for path in sorted(TESTS.glob("test_*.py")):
    module = importlib.import_module(path.stem)
    for name, test in inspect.getmembers(module, inspect.isfunction):
        if name.startswith("test_") and test.__module__ == module.__name__:
            with tempfile.TemporaryDirectory() as tmp:
                test(tmp) if inspect.signature(test).parameters else test()
            count += 1
print(f"ok: {count} tests")
