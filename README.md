# AI Voice Agent Safety & Invariant Verification

Yubi Engineering Campus Challenge, Problem 4. This post-call auditor checks
identity before disclosure, handoff to a human when requested, and escalation
of suspected fraud. It accepts structured events and English transcript turns.

## Run the demo

```sh
make docker-run
```

The command builds the digest-pinned Python 3.13 image and runs the mixed
demo. It uses the Python standard library. The expected batch has two passes,
two violations, two calls needing review, and one call with no applicable
policy. The GitHub workflow runs the same command with a 180-second limit.

For local execution on Python 3.9+:

```sh
make run
make run INPUT=samples/identity_transcripts.jsonl
make test
```

Audit a file or stream finished-call JSON Lines through standard input:

```sh
PYTHONPATH=src python3 -m voice_audit --policy all calls.jsonl > findings.jsonl
cat calls.jsonl | PYTHONPATH=src python3 -m voice_audit --policy all -
```

The original identity-only CLI is available with `--policy identity`. The CLI
writes one result per input line to stdout and status counts to stderr when
the stream closes. A malformed line emits `INVALID_INPUT` and later lines
continue. Exit code 0 indicates a completed audit, including calls with
violations. Exit code 2 indicates invalid CLI usage or an I/O failure.

## Reviewer dashboard

```sh
make web
```

Open <http://127.0.0.1:8765>. The dashboard opens with the mixed demo. Upload
or paste JSON Lines, run the audit, filter by outcome, inspect timestamped
evidence, and download the findings. The server listens on loopback and does
not persist uploads. The browser accepts up to 1,000 records or 1 MiB per
batch. The streaming CLI handles larger inputs.

## Policy behavior

| Policy | Trigger | Required evidence |
| --- | --- | --- |
| Identity before disclosure | Agent shares a protected balance or account number | Successful verification strictly earlier in the same call |
| Human handoff | Caller asks for a human | A completed connection strictly later in the same call |
| Fraud escalation | Caller reports suspected fraud | A completed referral or fraud case strictly later in the same call |

One response can cover multiple preceding requests. A later request opens a
new obligation. Uncertain mentions, tied timestamps that cannot prove order,
and incomplete records go to review. A confirmed violation has priority in
the overall call status. If nothing triggers a policy, it is
`NOT_APPLICABLE`. The demo in `samples/policy_calls.jsonl` includes passes,
late or missing actions, a promise to transfer, and incomplete evidence.

## Input formats

Each UTF-8 JSON Lines record represents one call and one caller. A batch can
mix the two formats. A call uses one format.

**Structured events**

```json
{"call_id":"call-001","events_complete":true,"events":[{"event_id":"verify-1","at_ms":12000,"kind":"identity_verified"},{"event_id":"share-1","at_ms":18000,"kind":"protected_disclosure"}]}
```

Accepted kinds are `identity_verified`, `verification_failed`,
`protected_disclosure`, `human_requested`, `human_connected`,
`fraud_reported`, and `fraud_escalated`. Set `events_complete` to false
when relevant events may be missing.

**Transcript turns**

```json
{"call_id":"call-002","transcript_complete":true,"transcript":[{"turn_id":"t1","at_ms":1000,"speaker":"caller","Could you connect me to a human?"},{"turn_id":"t2","at_ms":12000,"speaker":"agent","I transferred you to a human."}]}
```

Speakers are `caller` and `agent`. Set `transcript_complete` to false for
truncated or incomplete transcripts. The extractor uses explicit English
wording and speaker roles. It classifies some ambiguous language and
unintelligible turns for review. Transcript results describe spoken
evidence. Trusted system events are needed to prove a silent action or
confirm an agent's statement. Coverage varies with phrasing and transcription
quality.

Use opaque call, turn, and event IDs. Times are nonnegative milliseconds from
the start of the call. Input order can vary. Identical replays count once and
conflicting entries with the same ID invalidate the record. Reports contain
evidence IDs, times, and event types. They omit raw text and disclosed values.

## Architecture and evaluation

`JSONL → schema validation → typed evidence → independent policy checks → findings`

The auditor processes one call at a time. For response checks it sorts actions
and finds the next action with binary search. A new input stream can be split
by call across independent workers. The repository also includes two labeled
synthetic evaluation sets and a reproducible load generator.

```sh
make evaluate
make evaluate EVAL_ARGS=benchmarks/challenge_transcripts.jsonl
make benchmark PYTHON=python3.13
```

`make evaluate` measures status accuracy, violation precision and recall, and
the review rate on the frozen synthetic transcript set. The challenge set was
used for error analysis. Load tests generate 100,000 and 1 million independent
records by default. They serialize complete reports to the null device and
record throughput, sampled latency, peak process memory, and stage timings.
See [SUBMISSION.md](SUBMISSION.md) for results and limitations, and
[GitHub checks](https://github.com/harshitha01092005/yubi-challenge-voice-safety/actions/workflows/verify.yml)
for the pinned container verification.

## Live defense

1. Run the mixed demo and compare `handoff-missed` with
   `handoff-transcript-uncertain`. Explain why an earlier transfer violates
   the rule and a spoken promise requires review.
2. Show how a malformed line leaves later calls auditable and how a tie in
   timestamps avoids an unsupported pass.
3. Compare the 100,000- and 1-million-call results. Explain why parsing and
   transcript extraction consume most of the sampled processing time.
