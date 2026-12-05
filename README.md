# AI Voice Agent Safety & Invariant Verification

Yubi Engineering Campus Challenge, Problem 4. The auditor checks one post-call
policy. Verify the caller's identity before disclosing protected account
information.

## Run the sample

```sh
make docker-run
```

This builds the digest-pinned Python 3.13 container and runs the structured
event samples. To run the transcript samples in the same container, use
`make docker-run INPUT=samples/identity_transcripts.jsonl`.

Local runs use Python 3.9 or later and the standard library.

```sh
make run
make run INPUT=samples/identity_transcripts.jsonl
make test
```

To audit another JSON Lines file and save findings:

```sh
PYTHONPATH=src python3 -m voice_audit path/to/calls.jsonl > findings.jsonl
```

Each input line gets one result on stdout. Batch counts are printed on stderr.
A malformed input line gets an `INVALID_INPUT` result and processing continues.
Exit code 0 means the batch ran to completion. Exit code 2 covers command usage
or an input/output error. Use the report to determine whether any calls failed
the policy.

## Structured event samples

| Call | Expected result | Why |
| --- | --- | --- |
| `late-verification` | `VIOLATION` | Disclosure at 00:18, verification at 00:31. |
| `verified-first` | `PASS` | Verification succeeds at 00:12, before disclosure at 00:18. |
| `incomplete-call` | `NEEDS_REVIEW` | The event record is incomplete. |
| `same-timestamp` | `NEEDS_REVIEW` | The event timestamps leave ordering unresolved. |
| `general-inquiry` | `NOT_APPLICABLE` | The complete record contains no protected disclosure. |

## Transcript samples

| Call | Expected result | Why |
| --- | --- | --- |
| `transcript-late` | `VIOLATION` | The agent states the balance at 00:18 and confirms verification at 00:31. |
| `transcript-pass` | `PASS` | The agent confirms verification at 00:12 and states the balance at 00:18. |
| `transcript-unclear-verification` | `NEEDS_REVIEW` | The agent's wording leaves the verification result uncertain. |
| `transcript-unclear-disclosure` | `NEEDS_REVIEW` | The transcript is inaudible at the balance amount. |
| `transcript-incomplete` | `NEEDS_REVIEW` | The record is tagged as an incomplete transcript. |
| `transcript-same-timestamp` | `NEEDS_REVIEW` | The transcript timestamps leave ordering unresolved. |
| `transcript-no-disclosure` | `NOT_APPLICABLE` | The caller asks for a balance and the agent explicitly withholds it. |

## Input formats

Each UTF-8 JSON Lines record represents one call. A batch can contain records
of both formats. Each individual record uses one format.

**Structured events**

```json
{"call_id":"call-001","events_complete":true,"events":[{"event_id":"verify-1","at_ms":12000,"kind":"identity_verified"},{"event_id":"disclose-1","at_ms":18000,"kind":"protected_disclosure"}]}
```

An upstream producer labels events as `identity_verified`,
`verification_failed`, or `protected_disclosure` and sets `events_complete`
to attest that relevant events are present. Evidence uses `event_id` values.

**Transcript turns**

```json
{"call_id":"call-002","transcript_complete":true,"transcript":[{"turn_id":"t1","at_ms":12000,"speaker":"agent","I verified your identity."},{"turn_id":"t2","at_ms":18000,"speaker":"agent","Your balance is $42."}]}
```

Set `transcript_complete` to false when turns are missing or the transcript is
truncated. The rules look at agent turns and recognize explicit English
verification outcomes and direct statements of numeric balances or account
numbers. Uncertain mentions and standalone gaps such as `[inaudible]` can
trigger review. Caller turns provide speaker attribution and cannot satisfy
verification or count as agent disclosures. Evidence uses `turn_id` values
and timestamps so reviewers can locate the turns in their source.

Transcript findings describe spoken evidence. A pass means the recognized
agent statement preceded the recognized disclosure. Detecting silent system
verification requires structured events. Indirect wording, unsupported
languages, and speech recognition mistakes can change what the rules detect.

## Policy assumptions

- Each call covers one caller and one verification session. Use opaque call,
  event, and turn IDs. Successful verification applies for the rest of the call.
- Times are nonnegative milliseconds from the start of the call. Events and
  turns can arrive out of order. Identical replays count once. Conflicting
  entries with the same ID invalidate the record.
- A complete call passes only when a successful verification strictly precedes
  every protected disclosure. A confirmed violation takes priority over a
  finding needing review. Incomplete records always need review.

The pipeline reads one call at a time, validates the record, applies the
policy, and writes findings with references and timestamps. Raw transcript
text and disclosed values are excluded from the report. Each call is
independent. Memory grows with the largest call record, and the number of
disclosures in that record determines the work needed to order its findings.
