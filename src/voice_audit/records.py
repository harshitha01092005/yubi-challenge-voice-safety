from dataclasses import dataclass
from enum import Enum
import re


class EventKind(str, Enum):
    IDENTITY_VERIFIED = "identity_verified"
    VERIFICATION_FAILED = "verification_failed"
    PROTECTED_DISCLOSURE = "protected_disclosure"


@dataclass(frozen=True)
class Event:
    event_id: str
    at_ms: int
    kind: EventKind


@dataclass(frozen=True)
class Call:
    call_id: str
    events_complete: bool
    events: tuple[Event, ...]


class RecordError(ValueError):
    """An invalid record with a message safe to put in the report."""


def _identifier(value: object, field: str) -> str:
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", value):
        raise RecordError(f"{field} must be an opaque identifier of up to 64 characters")
    return value


def parse_call(data: object) -> Call:
    if not isinstance(data, dict):
        raise RecordError("call must be a JSON object")

    call_id = _identifier(data.get("call_id"), "call_id")
    complete = data.get("events_complete")
    if not isinstance(complete, bool):
        raise RecordError("events_complete must be a boolean")
    raw_events = data.get("events")
    if not isinstance(raw_events, list):
        raise RecordError("events must be an array")

    events: dict[str, Event] = {}
    for item in raw_events:
        if not isinstance(item, dict):
            raise RecordError("each event must be a JSON object")
        event_id = _identifier(item.get("event_id"), "event_id")
        at_ms = item.get("at_ms")
        if type(at_ms) is not int or at_ms < 0:
            raise RecordError("at_ms must be a nonnegative integer")
        try:
            kind = EventKind(item.get("kind"))
        except ValueError:
            raise RecordError("unrecognized event kind") from None

        event = Event(event_id, at_ms, kind)
        if events.setdefault(event_id, event) != event:
            raise RecordError("conflicting events share one event_id")

    return Call(call_id, complete, tuple(events.values()))
