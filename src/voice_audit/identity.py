from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

from .records import Call, Event, EventKind


POLICY_ID = "identity_before_disclosure"


class Status(str, Enum):
    PASS = "PASS"
    VIOLATION = "VIOLATION"
    NEEDS_REVIEW = "NEEDS_REVIEW"
    NOT_APPLICABLE = "NOT_APPLICABLE"


@dataclass(frozen=True)
class Finding:
    status: Status
    reason: str
    evidence: tuple[Event, ...] = ()


@dataclass(frozen=True)
class AuditResult:
    call_id: str
    status: Status
    findings: tuple[Finding, ...]
    policy_id: str = POLICY_ID


def _assess(disclosure: Event, verification: Event | None) -> Finding:
    if verification is None:
        return Finding(Status.VIOLATION, "no_successful_verification", (disclosure,))

    evidence = (disclosure, verification)
    if verification.at_ms < disclosure.at_ms:
        return Finding(Status.PASS, "verification_preceded_disclosure", evidence)
    if verification.at_ms == disclosure.at_ms:
        return Finding(Status.NEEDS_REVIEW, "event_order_unresolved", evidence)
    return Finding(Status.VIOLATION, "verification_followed_disclosure", evidence)


def _event_order(event: Event) -> tuple[int, str]:
    return event.at_ms, event.event_id


def audit_identity(call: Call) -> AuditResult:
    disclosures = sorted(
        (event for event in call.events if event.kind is EventKind.PROTECTED_DISCLOSURE),
        key=_event_order,
    )
    if not call.events_complete:
        finding = Finding(Status.NEEDS_REVIEW, "incomplete_event_record", tuple(disclosures))
        return AuditResult(call.call_id, finding.status, (finding,))
    if not disclosures:
        finding = Finding(Status.NOT_APPLICABLE, "no_protected_disclosure")
        return AuditResult(call.call_id, finding.status, (finding,))

    first_verification = min(
        (event for event in call.events if event.kind is EventKind.IDENTITY_VERIFIED),
        key=_event_order,
        default=None,
    )
    findings = tuple(_assess(disclosure, first_verification) for disclosure in disclosures)
    statuses = {finding.status for finding in findings}
    for status in (Status.VIOLATION, Status.NEEDS_REVIEW, Status.PASS):
        if status in statuses:
            return AuditResult(call.call_id, status, findings)
    raise AssertionError("each disclosure must have a finding")
