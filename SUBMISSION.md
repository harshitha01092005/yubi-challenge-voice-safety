# Problem 4 — AI Voice Agent Safety & Invariant Verification

Development draft for the first milestone.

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

The parser validates typed events before the deterministic policy runs. Each
call uses one verification session. The policy compares every disclosure to the
earliest successful verification timestamp. The runner streams records and
keeps only aggregate counts across calls.

## Invariants, Concurrency & Edge Conditions

Passing a disclosure requires a strictly earlier successful verification in a
complete record. Incomplete records and unresolved timestamp ties require
review. Tests cover late and failed verifications, out-of-order events,
duplicate events, conflicting IDs, and recovery after malformed input.

## Empirical Benchmarks & Performance Metrics

The sample and regression tests exercise the structured-event policy.
Benchmarking at 100,000 and 1 million calls and labeled transcript evaluation
are pending.

## Trade-Off Analysis & Scalability Limits

Structured events make policy checks deterministic and traceable. The policy
depends on the quality and completeness of events from an upstream producer.
Peak memory depends on the largest record. The smoke test does not establish
the bottleneck at 10× volume.

## AI Assistance Audit Log

OpenAI Codex assisted with the implementation. The first CLI caught JSON
syntax errors but missed the generic `ValueError` raised by Python's integer
decoder on a 6,000-digit number. A regression test reproduced the batch abort.
The fix catches decoding failures at the record boundary and allows later
records to be audited.
