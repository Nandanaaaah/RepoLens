"""Conservative limits for local, untrusted repository analysis."""
import os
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

HOSTED = os.getenv("REPOLENS_HOSTED") == "1"
LOCAL_LIMITS = Limits()
HOSTED_LIMITS = Limits(archive_bytes=50 * 1024**2, expanded_bytes=8 * 1024**2,
                       entries=15_000, python_files=300, file_bytes=1024**2,
                       source_bytes=8 * 1024**2, timeout=40)
LIMITS = HOSTED_LIMITS if HOSTED else LOCAL_LIMITS
