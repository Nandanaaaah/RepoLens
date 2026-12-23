"""Conservative limits for local, untrusted repository analysis."""
from dataclasses import dataclass

@dataclass(frozen=True)
class Limits:
    archive_bytes: int = 250 * 1024 * 1024
    expanded_bytes: int = 32 * 1024 * 1024
    entries: int = 50_000
    python_files: int = 1_000
    file_bytes: int = 2 * 1024 * 1024
    source_bytes: int = 32 * 1024 * 1024
    timeout: int = 60

LIMITS = Limits()
