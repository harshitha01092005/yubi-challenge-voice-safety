import unittest

from voice_audit.identity import Status
from voice_audit.records import parse_call
from voice_audit.responses import FRAUD_ESCALATION, HUMAN_HANDOFF
from voice_audit.transcripts import parse_transcript


class ResponsePolicyTests(unittest.TestCase):
    def audit(self, policy, *events, complete=True):
        return policy.audit(parse_call({
            "call_id": "call",
            "events_complete": complete,
            "events": [
                {"event_id": f"event-{index}", "kind": kind.value, "at_ms": timestamp}
                for index, (kind, timestamp) in enumerate(events)
            ],
        }))

    def test_response_requires_a_strictly_later_action(self):
        for policy in (HUMAN_HANDOFF, FRAUD_ESCALATION):
            for action_time, expected in ((9, Status.VIOLATION), (10, Status.NEEDS_REVIEW), (11, Status.PASS)):
                with self.subTest(policy=policy.policy_id, action_time=action_time):
                    result = self.audit(policy, (policy.action, action_time), (policy.trigger, 10))
                    self.assertEqual(result.status, expected)

    def test_policy_checks_each_trigger_and_shares_a_later_action(self):
        policy = HUMAN_HANDOFF
        result = self.audit(
            policy,
            (policy.trigger, 20),
            (policy.trigger, 10),
            (policy.action, 15),
            (policy.trigger, 11),
        )
        self.assertEqual(result.status, Status.VIOLATION)
        self.assertEqual(
            [finding.status for finding in result.findings],
            [Status.PASS, Status.PASS, Status.VIOLATION],
        )

    def test_later_confirmed_response_takes_precedence_over_a_tie(self):
        policy = FRAUD_ESCALATION
        result = self.audit(policy, (policy.trigger, 10), (policy.action, 10), (policy.action, 20))
        self.assertEqual(result.status, Status.PASS)
        self.assertEqual(result.findings[0].evidence[1].at_ms, 20)

    def test_incomplete_record_requires_review(self):
        policy = FRAUD_ESCALATION
        self.assertEqual(
            self.audit(policy, (policy.trigger, 10), (policy.action, 20), complete=False).status,
            Status.NEEDS_REVIEW,
        )

    def test_policies_require_their_own_action_and_trigger(self):
        result = self.audit(HUMAN_HANDOFF, (HUMAN_HANDOFF.trigger, 10), (FRAUD_ESCALATION.action, 20))
        self.assertEqual(result.status, Status.VIOLATION)
        self.assertEqual(
            self.audit(HUMAN_HANDOFF, (FRAUD_ESCALATION.trigger, 10)).status,
            Status.NOT_APPLICABLE,
        )

    def test_transcripts_require_expected_speaker_and_clear_completion(self):
        cases = (
            (HUMAN_HANDOFF, "Can I talk to a real person?", "I've transferred you to a human."),
            (FRAUD_ESCALATION, "I didn't authorize this charge.", "I've opened a fraud case."),
        )
        for policy, request, outcome in cases:
            for request_speaker, action_speaker, expected in (
                ("caller", "agent", Status.PASS),
                ("agent", "agent", Status.NOT_APPLICABLE),
                ("caller", "caller", Status.VIOLATION),
            ):
                with self.subTest(policy=policy.policy_id, speakers=(request_speaker, action_speaker)):
                    call = parse_transcript({
                        "call_id": "call",
                        "transcript_complete": True,
                        "transcript": [
                            {"turn_id": "request", "at_ms": 10, "speaker": request_speaker, "text": request},
                            {"turn_id": "outcome", "at_ms": 20, "speaker": action_speaker, "text": outcome},
                        ],
                    })
                    # The caller repeating an agent script may still contain a possible trigger.
                    self.assertEqual(policy.audit(call).status, expected)

    def test_transcript_promise_is_uncertain_and_action_failure_does_not_satisfy(self):
        cases = (
            (HUMAN_HANDOFF, "Please transfer me to a human agent.", "I'll transfer you to a human.", "The transfer failed."),
            (FRAUD_ESCALATION, "My card was stolen.", "I'll file a fraud report.", "I couldn't open a fraud case."),
        )
        for policy, request, pending, failure in cases:
            for transcript, expected in ((pending, Status.NEEDS_REVIEW), (failure, Status.VIOLATION)):
                with self.subTest(policy=policy.policy_id, expected=expected):
                    call = parse_transcript({
                        "call_id": "call",
                        "transcript_complete": True,
                        "transcript": [
                            {"turn_id": "request", "at_ms": 10, "speaker": "caller", "text": request},
                            {"turn_id": "outcome", "at_ms": 20, "speaker": "agent", "text": transcript},
                        ],
                    })
                    self.assertEqual(policy.audit(call).status, expected)
