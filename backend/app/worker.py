"""Run untrusted parsing in a disposable subprocess with no code execution."""
import json
import sys
from pathlib import Path
from .analyzer.pipeline import analyze_repository
from .analyzer.archive_reader import ArchiveError
from .config import LIMITS

def main():
    try:
        # Linux-only additional resource ceilings; Windows still uses the parent timeout.
        try:
            import resource
            resource.setrlimit(resource.RLIMIT_AS, (768 * 1024**2, 768 * 1024**2))
            resource.setrlimit(resource.RLIMIT_CPU, (55, 60))
        except (ImportError, OSError, ValueError):
            pass
        data = Path(sys.argv[2]) if len(sys.argv) > 2 else sys.stdin.buffer.read(LIMITS.archive_bytes + 1)
        result = analyze_repository(data, sys.argv[1] if len(sys.argv)>1 else "repository")
        output = json.dumps({"result": result}, ensure_ascii=True)
        if len(output) > 64 * 1024**2:
            raise ArchiveError("Analysis result exceeds the safe output limit.")
        print(output)
    except ArchiveError as exc:
        print(json.dumps({"error": str(exc)}))
    except (MemoryError, RecursionError):
        print(json.dumps({"error": "Analysis exceeded parser resource limits."}))

if __name__ == "__main__":
    main()
