# formating.py

from datetime import datetime
from typing import Any

def format_file_size( size_bytes: int) -> str:
    """Dateigröße in B, KB oder MB formatiert ausgeben."""
    if size_bytes < 1024:
        return f"{size_bytes} B"
    size_kb: float = size_bytes / 1024.0
    if size_kb < 1024.0:
        return f"{size_kb:.1f} KB"
    size_mb: float = size_kb / 1024.0
    return f"{size_mb:.1f} MB"

def parse_modified_at(value: Any) -> datetime | None:
    """
    Wert aus der DB nach datetime konvertieren.
    Unterstützt Unix-Timestamp (int/float) oder ISO-String.
    """
    if value is None:
        return None
    if isinstance(value, (int, float)):
        try:
            return datetime.fromtimestamp(float(value))
        except (OverflowError, OSError, ValueError):
            return None
    if isinstance(value, str):
        # ISO-Formats: 2024-12-01T10:23:45, 2024-12-01 10:23:45 etc.
        for fmt in ("%Y-%m-%dT%H:%M:%S", "%Y-%m-%d %H:%M:%S"):
            try:
                return datetime.strptime(value, fmt)
            except ValueError:
                continue
        # Fallback: fromisoformat, falls Python-Format passt
        try:
            return datetime.fromisoformat(value)
        except ValueError:
            return None
    return None

def format_mtime(value: Any) -> str:
    """
    Datum/Uhrzeit im system-/localeabhängigen Standardformat.
    Nutzt strftime('%c'), das unter Linux/Windows entsprechend lokalisiert.
    """
    dt: datetime | None = parse_modified_at(value)
    if dt is None:
        return ""
    return dt.strftime("%c")

