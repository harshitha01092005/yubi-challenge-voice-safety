# AI Voice Agent Safety & Invariant Verification

Yubi Engineering Campus Challenge, Problem 4. This first milestone is a
post-call auditor for one policy: verify the caller's identity before disclosing
protected account information.

## Run the sample

```sh
make docker-run
```

This builds the digest-pinned Python 3.13 container and runs all five sample
calls. For local development with Python 3.9 or later and no third-party
dependencies:

```sh
make run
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

## Sample calls

| Call | Expected result | Why |
| --- | --- | --- |
| `late-verification` | `VIOLATION` | Disclosure at 00:18, verification at 00:31. |
| `verified-first` | `PASS` | Verification succeeds at 00:12, before disclosure at 00:18. |
| `incomplete-call` | `NEEDS_REVIEW` | The event record is incomplete. |
| `same-timestamp` | `NEEDS_REVIEW` | The event timestamps leave ordering unresolved. |
| `general-inquiry` | `NOT_APPLICABLE` | The complete record contains no protected disclosure. |

## Input and policy assumptions

```json
{"call_id":"call-001","events_complete":true,"events":[{"event_id":"verify-1","at_ms":12000,"kind":"identity_verified"},{"event_id":"disclose-1","at_ms":18000,"kind":"protected_disclosure"}]}
```

- Each call covers one caller and one verification session. Use opaque call
  and event IDs. A successful verification applies for the rest of that call.
- An upstream producer labels events as `identity_verified`,
  `verification_failed`, or `protected_disclosure` and sets `events_complete`
  to attest that relevant events are present. This milestone uses synthetic
  structured events. Audio and transcript classification remain future work.
- Event times are nonnegative milliseconds from the start of the call. Events
  can arrive out of order. Identical event replays count once. Conflicting
  entries with the same event ID invalidate the record.
- A complete call passes only when a successful verification strictly precedes
  every protected disclosure. A confirmed violation takes priority over a
  finding needing review. Incomplete records always need review.

The pipeline reads one call at a time, validates the record, applies the policy,
and writes findings with event IDs and timestamps as evidence. Raw input text
and disclosure contents are excluded from findings. Each call is independent.
Memory grows with the largest call record, and the number of disclosures in
that record determines the work needed to order its findings.
