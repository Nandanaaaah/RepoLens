"""Inspect ZIP members in memory; never extract, execute, or import source."""
import io
import re
import stat
import tokenize
import zipfile
from pathlib import PurePosixPath
from ..config import LIMITS, Limits
from .languages import language_for

class ArchiveError(ValueError):
    pass

IGNORED = {".git", ".hg", ".svn", ".venv", "venv", "env", "node_modules",
           "__pycache__", ".mypy_cache", ".pytest_cache", "site-packages", "dist",
           "build", ".tox", ".nox", ".idea", ".aws", ".ssh"}
PRIVATE_STEMS = {"credentials", "credential", "secrets", "secret", "passwords",
                 "private_keys", "api_keys", "local_settings", "settings_local"}
WINDOWS_RESERVED = re.compile(r"^(con|prn|aux|nul|com[1-9]|lpt[1-9])(?:\.|$)", re.I)

def safe_path(name: str) -> str:
    # Reject ambiguous Windows spellings as well as POSIX traversal.
    if not name or "\\" in name or name.startswith("/") or "\x00" in name:
        raise ArchiveError("Archive contains an unsafe member path.")
    parts = name.rstrip("/").split("/")
    if len(name) > 512 or len(parts) > 40:
        raise ArchiveError("Archive contains an excessively long path.")
    if any(p in {"", ".", ".."} or ":" in p or p.endswith((" ", "."))
           or any(ord(c) < 32 for c in p) or WINDOWS_RESERVED.match(p) for p in parts):
        raise ArchiveError("Archive contains an unsafe member path.")
    return "/".join(parts)

def ignored(path: str) -> bool:
    parts = PurePosixPath(path).parts
    lowered = [p.casefold() for p in parts]
    return (any(p in IGNORED or p.startswith(".env") for p in lowered)
            or PurePosixPath(lowered[-1]).stem in PRIVATE_STEMS)

def read_repository(data: bytes, limits: Limits = LIMITS) -> dict:
    if len(data) > limits.archive_bytes:
        raise ArchiveError("ZIP exceeds the 20 MiB upload limit.")
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            members = archive.infolist()
            if len(members) > limits.entries:
                raise ArchiveError("Archive contains too many entries.")
            if sum(i.file_size for i in members) > limits.expanded_bytes:
                raise ArchiveError("Archive declares too much expanded data.")
            names, candidates, warnings = set(), [], []
            skipped = 0
            for info in members:
                path = safe_path(info.orig_filename)
                key = path.casefold()
                if key in names:
                    raise ArchiveError("Archive contains duplicate or case-conflicting paths.")
                names.add(key)
                mode = (info.external_attr >> 16) & 0xFFFF
                kind = stat.S_IFMT(mode)
                if kind not in (0, stat.S_IFREG, stat.S_IFDIR):
                    raise ArchiveError("Archive contains a symlink or special file.")
                if info.flag_bits & 1:
                    raise ArchiveError("Encrypted ZIP members are not supported.")
                if info.is_dir():
                    continue
                if ignored(path) or not language_for(path):
                    skipped += 1
                    continue
                if info.file_size > limits.file_bytes:
                    warnings.append(f"Skipped oversized source file: {path}")
                    skipped += 1
                    continue
                candidates.append((path, info))
            if len(candidates) > limits.python_files:
                raise ArchiveError("Archive contains too many supported source files.")
            if not candidates:
                raise ArchiveError("No eligible source files found. Supported: Python, JavaScript, TypeScript, HTML, CSS, manifest.json and package.json.")
            # GitHub archives usually contain a single wrapper folder.
            paths = [p for p, _ in candidates]
            root = paths[0].split("/")[0]
            wrapper = (all(p.startswith(root + "/") for p in paths)
                       and root + "/__init__.py" not in paths)
            files, total = {}, 0
            for path, info in sorted(candidates, key=lambda item: item[0]):
                if total + info.file_size > limits.source_bytes:
                    raise ArchiveError("Repository exceeds the 16 MiB source limit.")
                with archive.open(info) as member:
                    raw = member.read(min(limits.file_bytes, limits.source_bytes - total) + 1)
                    if len(raw) != info.file_size or len(raw) > limits.file_bytes:
                        raise ArchiveError("Archive member size does not match its declared size.")
                total += len(raw)
                relative = path[len(root)+1:] if wrapper else path
                try:
                    if language_for(path) == "Python":
                        enc, _ = tokenize.detect_encoding(io.BytesIO(raw).readline)
                        files[relative] = raw.decode(enc)
                    else:
                        files[relative] = raw.decode("utf-8-sig")
                except (UnicodeError, SyntaxError, LookupError):
                    warnings.append(f"Could not decode source file: {relative}")
                    skipped += 1
            if not files:
                raise ArchiveError("No readable supported source files found.")
            return {"files": files, "skipped": skipped, "warnings": warnings,
                    "source_bytes": total}
    except (zipfile.BadZipFile, NotImplementedError, RuntimeError, OSError, EOFError) as exc:
        raise ArchiveError("Invalid, damaged, or unsupported ZIP archive.") from exc
