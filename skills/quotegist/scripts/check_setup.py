"""Setup check for quotegist. Standard library only, GET requests only."""

import http.client
import json
import os
import shutil
import subprocess
import sys
import urllib.error
import urllib.request

ZOTERO_URL = (
    "http://127.0.0.1:23119/api/users/0/items"
    "?limit=1&format=json&include=bib&style=chicago-author-date"
)
TIMEOUT = 15


def venv_python(zotero_cli_path: str) -> str:
    """Python interpreter next to the real (symlink-resolved) zotero-cli."""
    return os.path.join(os.path.dirname(os.path.realpath(zotero_cli_path)), "python")


def run(*cmd):
    return subprocess.run(cmd, check=False, capture_output=True, text=True, timeout=TIMEOUT)


def check_config(cli):
    if not cli:
        return False, "zotero-cli missing"
    try:
        data = json.loads(run(cli, "--json", "config").stdout)
        good = data["ok"] is True
    except (OSError, subprocess.SubprocessError, ValueError, KeyError, TypeError):
        good = False
    return good, "config readable" if good else "'zotero-cli --json config' fails"


def check_venv(cli):
    if not cli:
        return False, "zotero-cli missing"
    python = venv_python(cli)
    try:
        good = run(python, "-I", "-c", "import pymupdf, markdown_it").returncode == 0
    except (OSError, subprocess.SubprocessError):
        good = False
    if good:
        return True, python
    return False, "cannot import pymupdf/markdown_it: uv tool install 'zotero-mcp-server[pdf]'"


def check_get(url):
    # No proxy: Zotero is local.
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    hints = {
        400: "install the style chicago-author-date in Zotero",
        403: "enable the local API in the Zotero settings",
    }
    try:
        with opener.open(url, timeout=TIMEOUT) as r:
            status = r.status
    except urllib.error.HTTPError as e:
        status = e.code
    except (OSError, ValueError, http.client.HTTPException) as e:
        return False, f"request failed ({type(e).__name__}): start Zotero, enable the local API"
    if status == 200:
        return True, "HTTP 200"
    return False, f"HTTP {status}: {hints.get(status, 'unexpected response')}"


def check_trilium(cli):
    """trilium_note.py owns the token and ETAPI handling; it needs the venv Python."""
    if not cli:
        return False, "cannot check without zotero-cli"
    script = os.path.join(os.path.dirname(os.path.abspath(__file__)), "trilium_note.py")
    try:
        done = run(venv_python(cli), "-I", script, "check")
    except (OSError, subprocess.SubprocessError) as e:
        return False, f"check failed ({type(e).__name__})"
    if done.returncode == 0:
        return True, "reachable, token valid"
    lines = done.stderr.strip().splitlines()
    return False, lines[-1] if lines else "check failed"


def checks():
    cli = shutil.which("zotero-cli")
    yield "zotero-cli", bool(cli), cli or "not in PATH"
    yield "zotero-config", *check_config(cli)
    yield "venv-python", *check_venv(cli)
    yield "zotero-api", *check_get(ZOTERO_URL)
    yield "trilium-etapi", *check_trilium(cli)


def main():
    failed = False
    for name, good, hint in checks():
        print(f"{'ok' if good else 'MISSING'} {name}: {hint}")
        failed |= not good
    return int(failed)


if __name__ == "__main__":
    sys.exit(main())
