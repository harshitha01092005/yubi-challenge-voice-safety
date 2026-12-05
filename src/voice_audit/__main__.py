import argparse
from dataclasses import asdict
import json
from pathlib import Path
import sys

from .identity import Status, audit_identity
from .records import RecordError, parse_call
from .transcripts import parse_transcript


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate JSON field")
        result[key] = value
    return result


def _reject_constant(_value):
    raise ValueError("invalid JSON constant")


def _read_record(line):
    try:
        data = json.loads(
            line.decode("utf-8"),
            object_pairs_hook=_unique_object,
            parse_constant=_reject_constant,
        )
    except (ValueError, RecursionError):
        raise RecordError("invalid_json_record") from None
    if isinstance(data, dict) and ("transcript" in data or "transcript_complete" in data):
        return parse_transcript(data)
    return parse_call(data)


def main() -> int:
    parser = argparse.ArgumentParser(description="Audit identity verification before disclosure.")
    parser.add_argument("input", type=Path, help="UTF-8 JSON Lines file with call events or transcripts")
    args = parser.parse_args()

    counts = {status.value: 0 for status in Status}
    counts["INVALID_INPUT"] = 0
    try:
        with args.input.open("rb") as source:
            for line_number, line in enumerate(source, start=1):
                try:
                    call = _read_record(line)
                    result = asdict(audit_identity(call))
                except RecordError as error:
                    result = {"status": "INVALID_INPUT", "reason": str(error)}

                counts[result["status"]] += 1
                print(json.dumps({"line": line_number, **result}))
    except OSError:
        print("Could not read the input file or write the report.", file=sys.stderr)
        return 2

    print(json.dumps({"total_records": sum(counts.values()), "counts": counts}), file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
