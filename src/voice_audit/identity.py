from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

from .records import Call, Evidence, EventKind, TranscriptCue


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
    evidence: tuple[Evidence, ...] = ()


@dataclass(frozen=True)
class AuditResult:
    call_id: str
    status: Status
    findings: tuple[Finding, ...]
    policy_id: str = POLICY_ID


def highest_status(statuses) -> Status:
    observed = set(statuses)
    for status in (Status.VIOLATION, Status.NEEDS_REVIEW, Status.PASS):
        if status in observed:
            return status
    return Status.NOT_APPLICABLE


def _assess(
    disclosure: Evidence,
    verification: Evidence | None,
    possible_verification: Evidence | None,
) -> Finding:
    if disclosure.kind is TranscriptCue.POSSIBLE_DISCLOSURE:
        return Finding(Status.NEEDS_REVIEW, "disclosure_uncertain", (disclosure,))
    if verification is not None and verification.at_ms < disclosure.at_ms:
        return Finding(Status.PASS, "verification_preceded_disclosure", (disclosure, verification))
    if possible_verification is not None and possible_verification.at_ms <= disclosure.at_ms:
        return Finding(Status.NEEDS_REVIEW, "verification_uncertain", (disclosure, possible_verification))
    if verification is None:
        return Finding(Status.VIOLATION, "no_successful_verification", (disclosure,))
    evidence = (disclosure, verification)
    if verification.at_ms == disclosure.at_ms:
        return Finding(Status.NEEDS_REVIEW, "event_order_unresolved", evidence)
    return Finding(Status.VIOLATION, "verification_followed_disclosure", evidence)


def _event_order(event: Evidence) -> tuple[int, str]:
    return event.at_ms, event.reference_id


def _earliest(call: Call, kind: EventKind | TranscriptCue) -> Evidence | None:
    return min(
        (event for event in call.events if event.kind is kind),
        key=_event_order,
        default=None,
    )


def audit_identity(call: Call) -> AuditResult:
    disclosures = sorted(
        (
            event for event in call.events
            if event.kind in (EventKind.PROTECTED_DISCLOSURE, TranscriptCue.POSSIBLE_DISCLOSURE)
        ),
        key=_event_order,
    )
    if not call.events_complete:
        finding = Finding(Status.NEEDS_REVIEW, "incomplete_event_record", tuple(disclosures))
        return AuditResult(call.call_id, finding.status, (finding,))
    if not disclosures:
        finding = Finding(Status.NOT_APPLICABLE, "no_protected_disclosure")
        return AuditResult(call.call_id, finding.status, (finding,))

    first_verification = _earliest(call, EventKind.IDENTITY_VERIFIED)
    possible_verification = _earliest(call, TranscriptCue.POSSIBLE_VERIFICATION)
    findings = tuple(
        _assess(disclosure, first_verification, possible_verification) for disclosure in disclosures
    )
    return AuditResult(call.call_id, highest_status(finding.status for finding in findings), findings)
