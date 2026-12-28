"""Lightweight Obscura headless browser wrapper for GlobeCue (stealth + JS rendering, ~35MB RAM)."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
from typing import List, Optional

OBSCURA_BIN = shutil.which("obscura") or "/usr/local/bin/obscura"


def is_available() -> bool:
    return bool(OBSCURA_BIN and os.path.exists(OBSCURA_BIN))


def _run_obscura(args: List[str], timeout: int = 12, binary: bool = False):
    if not is_available():
        return None
    try:
        r = subprocess.run(
            [OBSCURA_BIN, *args],
            capture_output=True,
            text=not binary,
            timeout=timeout + 6,
            check=False,
        )
        if r.returncode != 0:
            return None
        return r.stdout
    except Exception:
        return None


def fetch_html(url: str, timeout: int = 12) -> str:
    out = _run_obscura(["fetch", url, "--dump", "html", "--wait-until", "domcontentloaded", "--timeout", str(timeout)], timeout=timeout)
    return str(out or "").strip()


def fetch_text(url: str, timeout: int = 12) -> str:
    out = _run_obscura(["fetch", url, "--dump", "text", "--wait-until", "domcontentloaded", "--timeout", str(timeout)], timeout=timeout)
    return str(out or "").strip()


def fetch_assets(url: str, timeout: int = 12) -> List[str]:
    out = _run_obscura(["fetch", url, "--dump", "assets", "--timeout", str(timeout)], timeout=timeout)
    if not out:
        return []
    urls: List[str] = []
    for line in str(out).splitlines():
        line = line.strip()
        if not line:
            continue
        if line.startswith("{"):
            try:
                obj = json.loads(line)
                u = str(obj.get("url") or "")
                if u.startswith(("http://", "https://")):
                    urls.append(u)
                continue
            except Exception:
                pass
        if line.startswith(("http://", "https://")):
            urls.append(line)
    return list(dict.fromkeys(urls))


def fetch_bytes(url: str, timeout: int = 12) -> Optional[bytes]:
    out = _run_obscura(["fetch", url, "--dump", "original", "--timeout", str(timeout)], timeout=timeout, binary=True)
    if isinstance(out, (bytes, bytearray)) and len(out) > 2000:
        return bytes(out)
    return None


def fetch_markdown(url: str, timeout: int = 15) -> str:
    out = _run_obscura(["fetch", url, "--dump", "markdown", "--wait-until", "domcontentloaded", "--timeout", str(timeout)], timeout=timeout)
    return str(out or "").strip()
