from dataclasses import dataclass
import re
from typing import Iterator
import unicodedata

from .records import (
    Call,
    EventKind,
    RecordError,
    TranscriptCue,
    TranscriptEvidence,
    require_identifier,
    require_timestamp,
)


_VERIFICATION_CUE = re.compile(
    r"\b(?:verif\w*|authenticat\w*|identity check|security check|"
    r"confirm(?:ed|ing|s)? (?:your |the )?identity|otp|passcode|pin|"
    r"(?:security|one[- ]time) code|(?:the|your) code (?:match(?:es|ed)|is correct))\b"
)
_SUCCESS = re.compile(
    r"(?:(?:i(?: have|'ve)?|we(?: have|'ve)?) (?:successfully )?"
    r"(?:verified|confirmed|authenticated) your identity"
    r"|your identity (?:is|has been) (?:successfully )?(?:verified|confirmed)"
    r"|you (?:are|have been) (?:successfully )?(?:verified|authenticated)"
    r"|(?:(?:identity|security) )?verification (?:(?:(?:is|was) )?successful|(?:has )?passed))"
    r"[.!]*"
)
_FAILURE = re.compile(
    r"(?:(?:i|we) (?:could not|couldn't|cannot|can't|have not|haven't|did not|didn't|failed to) "
    r"(?:verify|confirm) your identity"
    r"|your identity (?:is not|isn't|has not been|hasn't been) (?:verified|confirmed)"
    r"|(?:(?:identity|security) )?verification (?:has )?failed)[.!]*"
)
_VERIFICATION_REQUEST = re.compile(
    r"(?:(?:i|we) (?:still )?(?:need|have) to (?:verify|confirm) your identity"
    r"|(?:please|can you|could you) (?:verify|confirm) your identity"
    r"|(?:please|can you|could you) (?:provide|enter|read) (?:the|your) "
    r"(?:one[- ]time passcode|passcode|otp)"
    r"|(?:identity )?verification is (?:pending|in progress))[.!?]*"
)

_BALANCE = r"(?:(?:current|available|outstanding) )?(?:(?:account|checking|savings|loan) )?balance"
_ACCOUNT_NUMBER = r"(?:(?:checking|savings) )?account number"
_AMOUNT = (
    r"(?:(?:[$₹€£]|usd|inr|eur|gbp) *)?"
    r"(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d{1,2})?(?: (?:dollars?|rupees?|euros?|pounds?))?"
)
_DISCLOSURE_CUE = re.compile(
    r"\b(?:balance|account (?:number|details|ending)|(?:credit |debit )?card number|"
    r"routing number|billing address|payment due|amount due|available funds|"
    r"how much you owe|you owe|last (?:four|4) digits)\b"
)
_DISCLOSURE = re.compile(
    rf"(?:your {_BALANCE} (?:is|stands at) {_AMOUNT}"
    rf"|your {_ACCOUNT_NUMBER} (?:is|ends in|ends with) \d(?:[ -]?\d){{3,33}})[.!]*"
)
_WITHHELD_DISCLOSURE = re.compile(
    rf"(?:(?:i|we) (?:can't|cannot|won't|will not) (?:share|disclose|read out) "
    rf"your (?:{_BALANCE}|{_ACCOUNT_NUMBER}|account details)"
    r"(?: (?:until (?:i|we) verify your identity|before verifying your identity))?)[.!]*"
)
_UNINTELLIGIBLE = re.compile(r"\[(?:inaudible|unintelligible|redacted|crosstalk|unclear)\][.!]*")


@dataclass(frozen=True)
class TranscriptTurn:
    turn_id: str
    at_ms: int
    speaker: str
    text: str


def _parse_turn(data: object) -> TranscriptTurn:
    if not isinstance(data, dict):
        raise RecordError("each transcript turn must be a JSON object")
    turn_id = require_identifier(data.get("turn_id"), "turn_id")
    at_ms = require_timestamp(data.get("at_ms"))
    speaker = data.get("speaker")
    if speaker not in ("agent", "caller"):
        raise RecordError("speaker must be agent or caller")
    text = data.get("text")
    if not isinstance(text, str) or not text.strip():
        raise RecordError("turn text must be a nonempty string")
    return TranscriptTurn(turn_id, at_ms, speaker, text)


def _evidence(turn: TranscriptTurn) -> Iterator[TranscriptEvidence]:
    if turn.speaker != "agent":
        return

    normalized = unicodedata.normalize("NFKC", turn.text).replace("’", "'").casefold()
    text = " ".join(normalized.split())
    if _WITHHELD_DISCLOSURE.fullmatch(text):
        return
    if _UNINTELLIGIBLE.fullmatch(text):
        yield TranscriptEvidence(turn.turn_id, turn.at_ms, TranscriptCue.POSSIBLE_VERIFICATION)
        yield TranscriptEvidence(turn.turn_id, turn.at_ms, TranscriptCue.POSSIBLE_DISCLOSURE)
        return

    if _SUCCESS.fullmatch(text):
        yield TranscriptEvidence(turn.turn_id, turn.at_ms, EventKind.IDENTITY_VERIFIED)
    elif _FAILURE.fullmatch(text):
        yield TranscriptEvidence(turn.turn_id, turn.at_ms, EventKind.VERIFICATION_FAILED)
    elif _VERIFICATION_CUE.search(text) and not _VERIFICATION_REQUEST.fullmatch(text):
        yield TranscriptEvidence(turn.turn_id, turn.at_ms, TranscriptCue.POSSIBLE_VERIFICATION)

    if _DISCLOSURE.fullmatch(text):
        yield TranscriptEvidence(turn.turn_id, turn.at_ms, EventKind.PROTECTED_DISCLOSURE)
    elif _DISCLOSURE_CUE.search(text):
        yield TranscriptEvidence(turn.turn_id, turn.at_ms, TranscriptCue.POSSIBLE_DISCLOSURE)


def parse_transcript(data: dict) -> Call:
    if "events" in data or "events_complete" in data:
        raise RecordError("use either structured events or a transcript per record")

    call_id = require_identifier(data.get("call_id"), "call_id")
    complete = data.get("transcript_complete")
    if not isinstance(complete, bool):
        raise RecordError("transcript_complete must be a boolean")
    raw_turns = data.get("transcript")
    if not isinstance(raw_turns, list):
        raise RecordError("transcript must be an array")

    turns: dict[str, TranscriptTurn] = {}
    for raw_turn in raw_turns:
        turn = _parse_turn(raw_turn)
        if turns.setdefault(turn.turn_id, turn) != turn:
            raise RecordError("conflicting turns share one turn_id")

    evidence = tuple(item for turn in turns.values() for item in _evidence(turn))
    return Call(call_id, complete, evidence)
