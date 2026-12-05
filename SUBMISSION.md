# Problem 4 — AI Voice Agent Safety & Invariant Verification

Development draft for the identity-verification milestone.

## Problem Definition

Audit post-call records for voice-agent safety violations at a target volume of
100,000 calls per day. This milestone checks whether identity verification
preceded each disclosure of protected account information.

## Solution Approach with Use Case

A reviewer runs the auditor on a JSON Lines file and inspects findings and their
event references. A disclosure at 00:18 followed by verification at 00:31
produces a violation with both timestamps.

## User Interface Design

The CLI writes one JSON result per input line and batch status counts to stderr.

## System Architecture & Technical Approach

The parser validates structured events or timestamped transcript turns. An
English rule-based extractor distinguishes explicit agent statements from
uncertain mentions. Both formats use the same policy to compare each
disclosure against earlier verification evidence. The runner streams calls
and keeps only aggregate counts across calls.

## Invariants, Concurrency & Edge Conditions

Passing a disclosure requires a strictly earlier successful verification in a
complete record. Incomplete records and unresolved timestamp ties require
review. Tests cover late and failed verifications, out-of-order evidence,
replays, conflicting IDs, malformed input, negation, caller attribution, and
unclear transcript text. Transcript findings cite turn IDs and times.

## Empirical Benchmarks & Performance Metrics

The synthetic samples and regression tests exercise structured events and
transcripts. Benchmarking at 100,000 and 1 million calls and accuracy
measurement on a held-out transcript set are pending.

## Trade-Off Analysis & Scalability Limits

The transcript extractor favors narrow, explainable matches. Phrasing outside
the supported rules can be missed, and spoken verification is only a proxy
for the system action. Peak memory depends on the largest record. The 10×
bottleneck still needs measurement.

## AI Assistance Audit Log

OpenAI Codex assisted with the implementation. The first CLI caught JSON
syntax errors but missed the generic `ValueError` raised by Python's integer
decoder on a 6,000-digit number. A regression test reproduced the batch abort.
The fix catches decoding failures at the record boundary and allows later
records to be audited.

The initial transcript matcher treated “Verification is complete” as success.
A regression test showed that it passed a later disclosure without evidence
of a successful outcome. The matcher now sends that sequence to review.
