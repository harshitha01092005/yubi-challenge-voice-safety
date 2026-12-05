import unittest

from voice_audit.identity import Status, audit_identity
from voice_audit.records import RecordError, parse_call


def event(event_id, at_ms, kind):
    return {"event_id": event_id, "at_ms": at_ms, "kind": kind}


class IdentityAuditTests(unittest.TestCase):
    def setUp(self):
        self.disclosure = event("share", 18_000, "protected_disclosure")
        self.early = event("verified-early", 12_000, "identity_verified")
        self.late = event("verified-late", 31_000, "identity_verified")

    def audit(self, *events, complete=True):
        return audit_identity(
            parse_call({"call_id": "call-1", "events_complete": complete, "events": list(events)})
        )

    def test_verified_before_disclosure_even_when_input_arrives_out_of_order(self):
        result = self.audit(self.disclosure, self.late, self.early)
        self.assertEqual(result.status, Status.PASS)
        self.assertEqual(
            [event.event_id for event in result.findings[0].evidence],
            ["share", "verified-early"],
        )

    def test_late_verification_is_a_violation_with_both_timestamps(self):
        result = self.audit(self.late, self.disclosure)
        self.assertEqual(result.status, Status.VIOLATION)
        self.assertEqual(result.findings[0].reason, "verification_followed_disclosure")
        self.assertEqual([event.at_ms for event in result.findings[0].evidence], [18_000, 31_000])

    def test_failed_verification_cannot_authorize_disclosure(self):
        failed = event("failed", 10_000, "verification_failed")
        result = self.audit(failed, self.disclosure)
        self.assertEqual(result.status, Status.VIOLATION)
        self.assertEqual(result.findings[0].reason, "no_successful_verification")

    def test_missing_verification_in_complete_record_is_a_violation(self):
        self.assertEqual(self.audit(self.disclosure).status, Status.VIOLATION)

    def test_incomplete_record_always_requires_review(self):
        for events in ((), (self.disclosure,), (self.early, self.disclosure)):
            with self.subTest(events=events):
                result = self.audit(*events, complete=False)
                self.assertEqual(result.status, Status.NEEDS_REVIEW)
                self.assertEqual(result.findings[0].reason, "incomplete_event_record")

    def test_same_timestamp_requires_review(self):
        tied = event("verified", 18_000, "identity_verified")
        result = self.audit(tied, self.disclosure)
        self.assertEqual(result.status, Status.NEEDS_REVIEW)
        self.assertEqual(result.findings[0].reason, "event_order_unresolved")

    def test_call_status_preserves_earlier_violation(self):
        before = event("share-early", 10_000, "protected_disclosure")
        at_verification = event("share-at", 12_000, "protected_disclosure")
        result = self.audit(self.disclosure, at_verification, self.early, before)
        self.assertEqual(result.status, Status.VIOLATION)
        self.assertEqual(
            [finding.status for finding in result.findings],
            [Status.VIOLATION, Status.NEEDS_REVIEW, Status.PASS],
        )

    def test_complete_call_without_disclosure_is_not_applicable(self):
        self.assertEqual(self.audit(self.early).status, Status.NOT_APPLICABLE)

    def test_identical_event_replay_is_idempotent(self):
        result = self.audit(self.disclosure, self.disclosure, self.early)
        self.assertEqual(result, self.audit(self.disclosure, self.early))

    def test_conflicting_event_id_is_rejected(self):
        conflict = {**self.disclosure, "at_ms": 17_000}
        with self.assertRaisesRegex(RecordError, "conflicting events"):
            self.audit(self.disclosure, conflict)

    def test_invalid_timestamps_are_rejected(self):
        for value in (True, -1, 18_000.0, "18000"):
            with self.subTest(value=value):
                with self.assertRaisesRegex(RecordError, "nonnegative integer"):
                    self.audit({**self.disclosure, "at_ms": value})

    def test_unknown_event_is_rejected(self):
        with self.assertRaisesRegex(RecordError, "unrecognized event kind"):
            self.audit({**self.disclosure, "kind": "unrecognized"})

    def test_missing_completeness_or_invalid_id_is_rejected(self):
        for record in (
            {"call_id": "call-1", "events": []},
            {"call_id": "Customer Name", "events_complete": True, "events": []},
        ):
            with self.subTest(record=record):
                with self.assertRaises(RecordError):
                    parse_call(record)
