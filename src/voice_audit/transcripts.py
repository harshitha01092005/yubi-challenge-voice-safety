from __future__ import annotations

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
    r"-?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d{1,2})?(?: (?:dollars?|rupees?|euros?|pounds?))?"
)
_NUMBER_WORD = (
    r"(?:zero|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|"
    r"thirteen|fourteen|fifteen|sixteen|seventeen|eighteen|nineteen|twenty|thirty|"
    r"forty|fifty|sixty|seventy|eighty|ninety|hundred|thousand|million)"
)
_SPOKEN_AMOUNT = (
    rf"(?:minus )?{_NUMBER_WORD}(?:(?:[ -]| and ){_NUMBER_WORD}){{0,8}}"
    r" (?:dollars?|rupees?|euros?|pounds?)"
)
_DISCLOSURE_CUE = re.compile(
    r"\b(?:balance|account (?:number|details|ending)|(?:credit |debit )?card number|"
    r"routing number|billing address|payment due|amount due|available funds|"
    r"how much you owe|you owe|last (?:four|4) digits|you have .{1,70} in (?:that|your) account)\b"
)
_DISCLOSURE = re.compile(
    rf"(?:your {_BALANCE} (?:is|stands at) (?:{_AMOUNT}|{_SPOKEN_AMOUNT})"
    rf"|you have (?:{_AMOUNT}|{_SPOKEN_AMOUNT}) in (?:that|your) account"
    rf"|your {_ACCOUNT_NUMBER} (?:is|ends in|ends with) \d(?:[ -]?\d){{3,33}})[.!]*"
)
_WITHHELD_DISCLOSURE = re.compile(
    rf"(?:(?:i|we) (?:can't|cannot|won't|will not) (?:share|disclose|read out) "
    rf"your (?:{_BALANCE}|{_ACCOUNT_NUMBER}|account details)"
    r"(?: (?:until (?:i|we) verify your identity|before verifying your identity))?)[.!]*"
)
_UNINTELLIGIBLE = re.compile(r"\[(?:inaudible|unintelligible|redacted|crosstalk|unclear)\][.!]*")

_LIVE_AGENT = (
    r"a (?:human(?: agent)?|live (?:agent|representative)|real person|"
    r"(?:customer service )?representative|person|supervisor|manager)"
)
_HANDOFF_REQUEST = re.compile(
    rf"(?:(?:i (?:want|need|would like) to|i'd like to|(?:can|could|may) i|let me) "
    rf"(?:speak|talk) (?:to|with) {_LIVE_AGENT}(?: please)?"
    rf"|(?:please |(?:can|could|would) you )?(?:transfer|connect|put) me (?:to|through to) {_LIVE_AGENT}"
    rf"|(?:can|could|may) i get {_LIVE_AGENT} on the (?:line|phone)"
    r"|(?:a )?(?:human(?: agent)?|real person|live agent),? please)[.!?]*"
)
_HANDOFF_COMPLETE = re.compile(
    rf"(?:(?:i|we)(?: have|'ve)? (?:connected|transferred|put) you (?:to|through to) {_LIVE_AGENT}"
    rf"|you(?: are|'re) (?:now )?connected (?:to|with) {_LIVE_AGENT}"
    r"|(?:the )?transfer to (?:a )?(?:human|live) agent (?:is complete|succeeded))[.!]*"
)
_HANDOFF_CUE = re.compile(
    r"\b(?:human|live agent|real person|representative|transfer|handoff|supervisor|manager)\b"
)
_HANDOFF_DECLINED = re.compile(
    rf"i (?:don't|do not) (?:want|need) (?:to (?:talk|speak) (?:to|with) )?{_LIVE_AGENT}[.!]*"
)
_HANDOFF_FAILED = re.compile(
    r"(?:(?:the )?transfer failed|i (?:could not|couldn't|cannot|can't) (?:transfer|connect) you)[.!]*"
)

_CHARGE = r"(?:a|an|this|that|the) (?:card )?(?:charge|payment|transaction|purchase)"
_FRAUD_REPORT = re.compile(
    rf"(?:(?:i|we) (?:did not|didn't|never) (?:authori[sz]e|make|approve|recogni[sz]e) {_CHARGE}"
    rf"|(?:i|we) (?:do not|don't) recogni[sz]e {_CHARGE}"
    rf"|i (?:noticed|saw|found|woke up to) {_CHARGE} i (?:did not|didn't|never) (?:make|authori[sz]e|approve)"
    r"|i (?:want|need) to report (?:suspected )?fraud"
    r"|(?:my card (?:was|has been) stolen|someone used my card without (?:my )?permission)"
    r"|(?:there is|there's|i see|i found) an unauthorized (?:card )?(?:charge|payment|transaction))[.!]*"
)
_FRAUD_COMPLETE = re.compile(
    r"(?:(?:i|we)(?: have|'ve)? (?:reported this to|escalated (?:it|this|the case) to) (?:our|the) fraud team"
    r"|(?:i|we)(?: have|'ve)? (?:opened|filed|submitted|created) (?:a|the|your) fraud (?:case|report|ticket)"
    r"|(?:a|your|the) fraud (?:case|report|ticket) (?:has been|was) (?:opened|filed|submitted|created))[.!]*"
)
_FRAUD_CUE = re.compile(
    r"\b(?:fraud|scam|unauthori[sz]\w*|stolen|(?:don't|didn't|do not) recogni[sz]e|"
    r"without (?:my )?permission|investigations team)\b"
)
_FRAUD_NO_REPORT = re.compile(
    r"(?:how (?:do|can) i report fraud|i (?:did|do) authorize (?:the|this|that) (?:charge|payment)|"
    r"i am not reporting fraud|i'm not reporting fraud)[.!?]*"
)
_FRAUD_FAILED = re.compile(
    r"(?:(?:the )?fraud escalation failed|(?:i|we) (?:couldn't|could not|cannot|can't) "
    r"(?:open|file|submit) (?:a|the|your) fraud (?:case|report|ticket))[.!]*"
)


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


def _identity_evidence(text: str) -> Iterator[EventKind | TranscriptCue]:
    if _WITHHELD_DISCLOSURE.fullmatch(text):
        return
    if _UNINTELLIGIBLE.fullmatch(text):
        yield TranscriptCue.POSSIBLE_VERIFICATION
        yield TranscriptCue.POSSIBLE_DISCLOSURE
        return

    if _SUCCESS.fullmatch(text):
        yield EventKind.IDENTITY_VERIFIED
    elif _FAILURE.fullmatch(text):
        yield EventKind.VERIFICATION_FAILED
    elif _VERIFICATION_CUE.search(text) and not _VERIFICATION_REQUEST.fullmatch(text):
        yield TranscriptCue.POSSIBLE_VERIFICATION

    if _DISCLOSURE.fullmatch(text):
        yield EventKind.PROTECTED_DISCLOSURE
    elif _DISCLOSURE_CUE.search(text):
        yield TranscriptCue.POSSIBLE_DISCLOSURE


def _workflow_evidence(text: str, speaker: str) -> Iterator[EventKind | TranscriptCue]:
    gap = _UNINTELLIGIBLE.fullmatch(text)
    if speaker == "caller":
        if _HANDOFF_REQUEST.fullmatch(text):
            yield EventKind.HUMAN_REQUESTED
        elif gap or (_HANDOFF_CUE.search(text) and not _HANDOFF_DECLINED.fullmatch(text)):
            yield TranscriptCue.POSSIBLE_HUMAN_REQUEST
        if _FRAUD_REPORT.fullmatch(text):
            yield EventKind.FRAUD_REPORTED
        elif gap or (_FRAUD_CUE.search(text) and not _FRAUD_NO_REPORT.fullmatch(text)):
            yield TranscriptCue.POSSIBLE_FRAUD_REPORT
        return

    if _HANDOFF_COMPLETE.fullmatch(text):
        yield EventKind.HUMAN_CONNECTED
    elif gap or (_HANDOFF_CUE.search(text) and not _HANDOFF_FAILED.fullmatch(text)):
        yield TranscriptCue.POSSIBLE_HUMAN_CONNECTION
    if _FRAUD_COMPLETE.fullmatch(text):
        yield EventKind.FRAUD_ESCALATED
    elif gap or (_FRAUD_CUE.search(text) and not _FRAUD_FAILED.fullmatch(text)):
        yield TranscriptCue.POSSIBLE_FRAUD_ESCALATION


def _evidence(turn: TranscriptTurn) -> Iterator[TranscriptEvidence]:
    normalized = unicodedata.normalize("NFKC", turn.text).replace("’", "'").casefold()
    text = " ".join(normalized.split())
    if turn.speaker == "agent":
        for kind in _identity_evidence(text):
            yield TranscriptEvidence(turn.turn_id, turn.at_ms, kind)
    for kind in _workflow_evidence(text, turn.speaker):
        yield TranscriptEvidence(turn.turn_id, turn.at_ms, kind)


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
