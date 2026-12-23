"""Conservative limits for local, untrusted repository analysis."""
from dataclasses import dataclass

@dataclass(frozen=True)
class Limits:
    archive_bytes: int = 20 * 1024 * 1024
    expanded_bytes: int = 100 * 1024 * 1024
    entries: int = 2_000
    python_files: int = 500
    file_bytes: int = 1024 * 1024
    source_bytes: int = 16 * 1024 * 1024
    timeout: int = 60

LIMITS = Limits()
