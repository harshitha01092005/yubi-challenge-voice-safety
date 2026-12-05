import json

from .identity import AuditResult, Status, audit_identity, highest_status
from .records import Call, RecordError, TranscriptEvidence, parse_call
from .responses import FRAUD_ESCALATION, HUMAN_HANDOFF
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


def read_record(line: bytes) -> Call:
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


def audit_policies(call: Call) -> tuple[AuditResult, ...]:
    return audit_identity(call), HUMAN_HANDOFF.audit(call), FRAUD_ESCALATION.audit(call)


def _policy_report(result: AuditResult) -> dict:
    return {
        "status": result.status,
        "policy_id": result.policy_id,
        "findings": [
            {
                "status": finding.status,
                "reason": finding.reason,
                "evidence": [
                    {
                        ("turn_id" if isinstance(item, TranscriptEvidence) else "event_id"):
                            item.reference_id,
                        "at_ms": item.at_ms,
                        "kind": item.kind,
                    }
                    for item in finding.evidence
                ],
            }
            for finding in result.findings
        ],
    }


def report_call(call: Call, *, all_policies: bool) -> dict:
    if not all_policies:
        return {"call_id": call.call_id, **_policy_report(audit_identity(call))}
    results = audit_policies(call)
    return {
        "call_id": call.call_id,
        "status": highest_status(result.status for result in results),
        "policies": [_policy_report(result) for result in results],
    }


def audit_records(lines, *, all_policies: bool):
    for line_number, line in enumerate(lines, start=1):
        try:
            call = read_record(line)
        except RecordError as error:
            yield {"line": line_number, "status": "INVALID_INPUT", "reason": str(error)}
            continue

        yield {"line": line_number, **report_call(call, all_policies=all_policies)}


def status_counts() -> dict:
    return {**{status.value: 0 for status in Status}, "INVALID_INPUT": 0}
