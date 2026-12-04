"""Tests for check_setup.py. Run all with tests/run.py."""

import os
import tempfile

from check_setup import venv_python


def test_venv_python():
    with tempfile.TemporaryDirectory() as tmp:
        real_bin = os.path.join(tmp, "x", "tools", "z", "bin")
        os.makedirs(real_bin)
        target = os.path.join(real_bin, "zotero-cli")
        open(target, "w").close()
        link = os.path.join(tmp, "zotero-cli")
        os.symlink(target, link)
        assert venv_python(link) == os.path.join(os.path.realpath(real_bin), "python")
