"""Read-only checks for the local V2 runtime."""
import sqlite3
import sys
from pathlib import Path

def check_environment(v2_dir):
    v2_dir = Path(v2_dir)
    return {
        "python_version": "OK" if sys.version_info >= (3, 9) else "NEEDS_PYTHON_3.9+",
        "sqlite3": "OK" if sqlite3.sqlite_version else "UNAVAILABLE",
        "v2_directory": "OK" if v2_dir.is_dir() else "MISSING",
        "data_directory": "OK" if (v2_dir / "data").is_dir() else "MISSING",
    }
