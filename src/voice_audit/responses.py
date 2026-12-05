from bisect import bisect_left, bisect_right
from dataclasses import dataclass

from .identity import AuditResult, Finding, Status, highest_status
from .records import Call, EventKind, TranscriptCue


@dataclass(frozen=True)
class ResponsePolicy:
    policy_id: str
    trigger: EventKind
    action: EventKind
    possible_trigger: TranscriptCue
    possible_action: TranscriptCue

    def audit(self, call: Call) -> AuditResult:
        triggers = []
        actions = []
        possible_actions = []
        for event in call.events:
            if event.kind in (self.trigger, self.possible_trigger):
                triggers.append(event)
            elif event.kind is self.action:
                actions.append(event)
            elif event.kind is self.possible_action:
                possible_actions.append(event)

        triggers.sort(key=lambda item: (item.at_ms, item.reference_id))
        if not call.events_complete:
            findings = (Finding(Status.NEEDS_REVIEW, "incomplete_event_record", tuple(triggers)),)
        elif not triggers:
            findings = (Finding(Status.NOT_APPLICABLE, "no_policy_trigger"),)
        else:
            actions.sort(key=lambda item: (item.at_ms, item.reference_id))
            possible_actions.sort(key=lambda item: (item.at_ms, item.reference_id))
            action_times = [item.at_ms for item in actions]
            possible_times = [item.at_ms for item in possible_actions]
            findings = tuple(
                self._assess(trigger, actions, action_times, possible_actions, possible_times)
                for trigger in triggers
            )
        return AuditResult(
            call.call_id, highest_status(finding.status for finding in findings), findings, self.policy_id
        )

    def _assess(self, trigger, actions, action_times, possible_actions, possible_times) -> Finding:
        if trigger.kind is self.possible_trigger:
            return Finding(Status.NEEDS_REVIEW, "trigger_uncertain", (trigger,))

        following = bisect_right(action_times, trigger.at_ms)
        if following < len(actions):
            return Finding(Status.PASS, "response_followed_trigger", (trigger, actions[following]))
        if following and action_times[following - 1] == trigger.at_ms:
            return Finding(Status.NEEDS_REVIEW, "event_order_unresolved", (trigger, actions[following - 1]))
        uncertain = bisect_left(possible_times, trigger.at_ms)
        if uncertain < len(possible_actions):
            return Finding(Status.NEEDS_REVIEW, "response_uncertain", (trigger, possible_actions[uncertain]))
        return Finding(Status.VIOLATION, "no_response_after_trigger", (trigger,))


HUMAN_HANDOFF = ResponsePolicy(
    "human_handoff",
    EventKind.HUMAN_REQUESTED,
    EventKind.HUMAN_CONNECTED,
    TranscriptCue.POSSIBLE_HUMAN_REQUEST,
    TranscriptCue.POSSIBLE_HUMAN_CONNECTION,
)
FRAUD_ESCALATION = ResponsePolicy(
    "fraud_escalation",
    EventKind.FRAUD_REPORTED,
    EventKind.FRAUD_ESCALATED,
    TranscriptCue.POSSIBLE_FRAUD_REPORT,
    TranscriptCue.POSSIBLE_FRAUD_ESCALATION,
)
