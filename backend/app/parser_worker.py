"""Parse untrusted documents in a short-lived, resource-limited child process."""

import json
import resource
import sys


def main():
    resource.setrlimit(resource.RLIMIT_CPU, (12, 13))
    if sys.platform.startswith("linux"):
        resource.setrlimit(resource.RLIMIT_AS, (768 * 1024**2, 768 * 1024**2))
    from .knowledge import MAX_FILE, extract

    try:
        data = sys.stdin.buffer.read(MAX_FILE + 1)
        if len(data) > MAX_FILE:
            raise ValueError("File exceeds 5 MiB.")
        pages, stats = extract(sys.argv[1], data)
        print(json.dumps(dict(pages=pages, stats=stats), allow_nan=False))
    except ImportError:
        print(
            json.dumps(
                {"error": "Install the document parser dependency for this format."}
            )
        )
    except ValueError as e:
        print(json.dumps({"error": str(e)[:180]}))
    except Exception:
        print(json.dumps({"error": "Malformed or unsupported document content."}))


if __name__ == "__main__":
    main()
