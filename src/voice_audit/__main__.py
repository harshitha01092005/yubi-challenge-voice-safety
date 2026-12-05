import argparse
from contextlib import nullcontext
import json
from pathlib import Path
import sys

from .batch import audit_records, status_counts


def main() -> int:
    parser = argparse.ArgumentParser(description="Audit voice-agent safety policies.")
    parser.add_argument("--policy", choices=("all", "identity"), default="identity")
    parser.add_argument("input", type=Path, help="UTF-8 JSON Lines file, or - to stream from stdin")
    args = parser.parse_args()

    counts = status_counts()
    streaming = args.input == Path("-")
    try:
        with (nullcontext(sys.stdin.buffer) if streaming else args.input.open("rb")) as source:
            for result in audit_records(source, all_policies=args.policy == "all"):
                counts[result["status"]] += 1
                print(json.dumps(result), flush=streaming)
    except OSError:
        print("Could not read the input file or write the report.", file=sys.stderr)
        return 2

    print(json.dumps({"total_records": sum(counts.values()), "counts": counts}), file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
