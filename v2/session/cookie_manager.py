"""Inspect a manually supplied cookie file; never print or persist cookie values."""
import json
import os
import stat
from pathlib import Path

def inspect_cookie_file(file_path=None):
    configured = file_path or os.environ.get("TOKOPEDIA_COOKIE_FILE")
    if not configured:
        return {"status": "MISSING", "format": "UNKNOWN", "entries": "UNKNOWN",
                "permissions": "UNKNOWN", "note": "Set TOKOPEDIA_COOKIE_FILE or pass --file."}
    path = Path(configured).expanduser()
    if not path.is_file():
        return {"status": "MISSING", "format": "UNKNOWN", "entries": "UNKNOWN",
                "permissions": "UNKNOWN", "note": "Cookie file not found."}
    try:
        raw = path.read_text(encoding="utf-8").strip()
    except (OSError, UnicodeError):
        return {"status": "UNREADABLE", "format": "UNKNOWN", "entries": "UNKNOWN",
                "permissions": "UNKNOWN", "note": "File cannot be read as UTF-8."}
    if not raw:
        return {"status": "EMPTY", "format": "UNKNOWN", "entries": 0,
                "permissions": "UNKNOWN", "note": "File is empty."}
    fmt, count = "UNKNOWN", "UNKNOWN"
    try:
        parsed = json.loads(raw)
        if isinstance(parsed, list):
            fmt, count = "JSON", len(parsed)
        elif isinstance(parsed, dict):
            fmt = "JSON"
            count = len(parsed.get("cookies", [])) if isinstance(parsed.get("cookies"), list) else len(parsed)
    except (ValueError, TypeError):
        lines = [line for line in raw.splitlines() if line.strip() and not line.lstrip().startswith("#")]
        if raw.startswith("# Netscape HTTP Cookie File") or any("\t" in line for line in lines):
            fmt, count = "NETSCAPE", len(lines)
        elif "=" in raw and (";" in raw or "\n" not in raw):
            fmt = "COOKIE_HEADER"
            count = sum(1 for item in raw.replace("\n", ";").split(";") if "=" in item)
    permissions = "UNKNOWN"
    if os.name == "posix":
        mode = stat.S_IMODE(path.stat().st_mode)
        permissions = "RESTRICTED" if not (mode & 0o077) else "TOO_OPEN"
    status = "READY" if count not in ("UNKNOWN", 0) else "FORMAT_UNKNOWN"
    return {"status": status, "format": fmt, "entries": count,
            "permissions": permissions,
            "note": "Cookie names and values are intentionally never displayed."}
