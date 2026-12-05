# Problem 4 — AI Voice Agent Safety & Invariant Verification

- **Candidate Name** · Kandula Harshitha
- **Institution & Roll Identifier** · Vellore Institute of Technology Chennai | 23BRS1053
- **GitHub Repository Link** · https://github.com/harshitha01092005/yubi-challenge-voice-safety
- **Target Commit Hash** · `ce2aa99680874a630f00e3c91091d7d5a2605c2d` for the benchmarked audit engine. The coordinator submission supplies the exact checkout SHA for the full repository snapshot.

## 1. Problem Definition

Review voice-agent behavior continuously at a target of 100,000 calls per day.
The demo policy set checks identity before protected disclosure, human
handoff after a caller asks, and escalation after a suspected fraud report.

## 2. Solution Approach with Use Case

Send finished-call events or transcripts as JSON Lines from a file or stream.
Inspect policy findings and their timestamps. In the demo, an agent promises
to transfer a caller. The case goes to review because the transcript lacks
evidence of a completed connection.

## 3. User Interface Design

The command-line interface emits one result per record, with batch counts on
stderr. Evidence IDs link findings to source events or transcript turns.
The local dashboard accepts small batches, filters findings by outcome, and
exports JSON Lines. Reports omit transcript text and sensitive values.

## 4. System Architecture & Technical Approach

The parser validates shape, timestamps, and replay IDs. A rule-based English
extractor normalizes clear and uncertain transcript evidence. Both inputs
use the same timestamp-based checks. Verification must strictly precede
each disclosure. Handoff and escalation must strictly follow each trigger.
Ordered action lists support binary search for the first later action.

## 5. Invariants, Concurrency & Edge Conditions

A call is isolated from other calls. Incomplete evidence, ambiguous language,
and unresolved time ties require review. An earlier response cannot satisfy a
later request. A proven violation takes precedence in the summary. Tests
cover speaker roles, duplicate events, out-of-order arrivals, refusals,
promises, malformed records, and stream recovery.

## 6. Empirical Benchmarks & Performance Metrics

On an Apple M3 Pro with 36 GB RAM, macOS 26.7.3, and Python 3.13.3, one worker
processed 100,000 calls in 2.761 seconds (36,222 calls/s) and 1 million in
27.244 seconds (36,705 calls/s). At 1 million calls, sampled p50/p95 latency
was 21.67/95.92 μs per record and peak RSS was 21.78 MiB. The fixed-seed load
used 256 synthetic templates, 50% transcripts, and full JSON serialization
to the null device. These figures measure a local CPU-bound replay.
GitHub Actions built and ran the pinned Docker demo within the three-minute
limit.

The 35-call synthetic transcript evaluation had 100% violation precision in
this sample, with recall of 80% for identity and handoff and 75% for fraud.
Each policy sent 3 of 35 calls to review. The sample had 14 labeled violations
in total. Some indirect phrasing escaped detection, so these measurements
motivate broader evaluation on independently labeled real transcripts.

## 7. Trade-Off Analysis & Scalability Limits

Deterministic checks give reviewers traceable evidence. Transcript results
depend on wording and speaker attribution. A structured source can verify
silent actions. Parsing and evidence extraction consumed 58.0% of measured
processing time on a 20,000-record sample. At 10× volume, throughput
stayed steady. To raise throughput, partition calls across workers and
compare a faster parser or upstream event extraction first. Memory grows
with the largest call record.

## 8. AI Assistance Audit Log

OpenAI Codex assisted with implementation and evaluation fixtures. An early
rule treated “Verification is complete” as success. A regression test
showed an unsupported pass. The updated rule routes that wording to review.
An initial 128-record latency stride sampled only even templates in a
256-template workload. A coprime 127-record stride samples both input formats.
