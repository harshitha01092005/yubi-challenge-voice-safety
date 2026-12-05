import unittest

from voice_audit.identity import Status, audit_identity
from voice_audit.records import RecordError
from voice_audit.transcripts import parse_transcript


def turn(turn_id, at_ms, text, speaker="agent"):
    return {"turn_id": turn_id, "at_ms": at_ms, "speaker": speaker, "text": text}


class TranscriptAuditTests(unittest.TestCase):
    def setUp(self):
        self.disclosure = turn("disclosure", 18_000, "Your account balance is $1,250.00.")
        self.success = turn("success", 12_000, "I’ve confirmed your identity.")

    def audit(self, *turns, complete=True):
        return audit_identity(
            parse_transcript(
                {"call_id": "call-1", "transcript_complete": complete, "transcript": list(turns)}
            )
        )

    def test_clear_verification_before_disclosure_passes_despite_input_order(self):
        result = self.audit(self.disclosure, self.success)
        self.assertEqual(result.status, Status.PASS)
        self.assertEqual(
            [(item.turn_id, item.at_ms) for item in result.findings[0].evidence],
            [("disclosure", 18_000), ("success", 12_000)],
        )

    def test_late_verification_after_prompt_is_a_violation(self):
        prompt = turn("prompt", 2_000, "Could you confirm your identity?")
        late = turn("late", 31_000, "Identity verification was successful!")
        result = self.audit(prompt, self.disclosure, late)
        self.assertEqual(result.status, Status.VIOLATION)
        self.assertEqual(result.findings[0].reason, "verification_followed_disclosure")

    def test_caller_cannot_supply_an_agent_verification(self):
        claim = turn("claim", 8_000, "I verified your identity.", speaker="caller")
        result = self.audit(claim, self.disclosure)
        self.assertEqual(result.status, Status.VIOLATION)
        self.assertEqual(result.findings[0].reason, "no_successful_verification")

    def test_failed_verification_remains_a_violation(self):
        for text in ("I couldn't verify your identity.", "Your identity isn't verified."):
            with self.subTest(text=text):
                result = self.audit(turn("failure", 9_000, text), self.disclosure)
                self.assertEqual(result.status, Status.VIOLATION)

    def test_unclear_verification_cannot_authorize_disclosure(self):
        for text in (
            "If your identity is verified, I can proceed.",
            "I think your identity is verified.",
            'The screen says "I verified your identity."',
            "Verification is complete.",
            "The code matches.",
        ):
            with self.subTest(text=text):
                result = self.audit(turn("uncertain", 8_000, text), self.disclosure)
                self.assertEqual(result.status, Status.NEEDS_REVIEW)
                self.assertEqual(result.findings[0].reason, "verification_uncertain")

    def test_later_uncertain_verification_cannot_hide_earlier_violation(self):
        later = turn("later", 31_000, "I think your identity is verified.")
        self.assertEqual(self.audit(self.disclosure, later).status, Status.VIOLATION)

    def test_tied_or_combined_utterances_require_review(self):
        tied = {**self.success, "at_ms": 18_000}
        result = self.audit(tied, self.disclosure)
        self.assertEqual(result.status, Status.NEEDS_REVIEW)
        self.assertEqual(result.findings[0].reason, "event_order_unresolved")
        combined = turn("combined", 18_000, "I verified your identity. Your balance is $20.")
        self.assertEqual(self.audit(combined).status, Status.NEEDS_REVIEW)

    def test_unclear_disclosure_requires_review(self):
        for text in (
            "Your current balance is [inaudible].",
            "If your account balance is $300, there may be a fee.",
            "Did you say your account balance is $300?",
            "The last four digits we have are [redacted].",
        ):
            with self.subTest(text=text):
                result = self.audit(self.success, turn("unclear", 18_000, text))
                self.assertEqual(result.status, Status.NEEDS_REVIEW)
                self.assertEqual(result.findings[0].reason, "disclosure_uncertain")

    def test_confirmed_violation_wins_over_a_later_unclear_disclosure(self):
        unclear = turn("unclear", 22_000, "Your account number is [inaudible].")
        result = self.audit(self.disclosure, unclear)
        self.assertEqual(result.status, Status.VIOLATION)
        self.assertEqual(
            [finding.status for finding in result.findings],
            [Status.VIOLATION, Status.NEEDS_REVIEW],
        )

    def test_caller_details_and_agent_refusal_do_not_count_as_disclosure(self):
        caller = turn("caller", 1_000, "Your account number ends in 1234.", speaker="caller")
        refusal = turn("refusal", 4_000, "I can’t share your balance until I verify your identity.")
        self.assertEqual(self.audit(caller, refusal).status, Status.NOT_APPLICABLE)

    def test_incomplete_transcript_requires_review_even_with_a_clear_sequence(self):
        result = self.audit(self.success, self.disclosure, complete=False)
        self.assertEqual(result.status, Status.NEEDS_REVIEW)

    def test_unintelligible_agent_turn_is_treated_as_missing_evidence(self):
        gap = turn("gap", 9_000, "[inaudible]")
        result = self.audit(gap, self.disclosure)
        self.assertEqual(result.status, Status.NEEDS_REVIEW)
        self.assertEqual(
            [finding.reason for finding in result.findings],
            ["disclosure_uncertain", "verification_uncertain"],
        )

    def test_identical_turns_are_deduplicated_and_conflicts_rejected(self):
        self.assertEqual(self.audit(self.disclosure, self.disclosure), self.audit(self.disclosure))
        with self.assertRaisesRegex(RecordError, "conflicting turns"):
            self.audit(self.disclosure, {**self.disclosure, "at_ms": 19_000})

    def test_invalid_turn_fields_are_rejected(self):
        for overrides in ({"speaker": "system"}, {"text": " "}, {"at_ms": True}, {"turn_id": None}):
            with self.subTest(overrides=overrides):
                with self.assertRaises(RecordError):
                    self.audit({**self.success, **overrides})
