import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


PROJECT = Path(__file__).resolve().parents[1]


class CliTests(unittest.TestCase):
    def run_auditor(self, path, *options):
        return subprocess.run(
            [sys.executable, "-m", "voice_audit", *options, str(path)],
            cwd=PROJECT,
            env={**os.environ, "PYTHONPATH": str(PROJECT / "src")},
            capture_output=True,
            text=True,
            check=False,
        )

    def test_sample_calls_reach_expected_outcomes(self):
        run = self.run_auditor(PROJECT / "samples" / "identity_calls.jsonl")
        self.assertEqual(run.returncode, 0, run.stderr)
        results = [json.loads(line) for line in run.stdout.splitlines()]
        expected = {
            "late-verification": "VIOLATION",
            "verified-first": "PASS",
            "incomplete-call": "NEEDS_REVIEW",
            "same-timestamp": "NEEDS_REVIEW",
            "general-inquiry": "NOT_APPLICABLE",
        }
        self.assertEqual({row["call_id"]: row["status"] for row in results}, expected)
        self.assertEqual(json.loads(run.stderr)["total_records"], len(results))
        self.assertEqual(results[0]["findings"][0]["evidence"][0]["at_ms"], 18_000)

    def test_batch_continues_after_malformed_input_without_echoing_payload(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "mixed.jsonl"
            path.write_bytes(
                b'{broken input PRIVATE_TEXT\n'
                b'{"call_id":"bad-utf8","events":[\xff]}\n'
                b'{"call_id":"bad-schema","events_complete":"yes","events":[]}\n'
                b'{"call_id":"oversized-number","events":[' + b"9" * 6000 + b']}\n'
                b'{"call_id":"duplicate-key","events_complete":false,"events_complete":true,"events":[]}\n'
                b'{"call_id":"invalid-number","events_complete":true,"events":[],"extra":NaN}\n'
                b'{"call_id":"valid","events_complete":true,"events":[]}\n'
            )
            run = self.run_auditor(path)

        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertNotIn("PRIVATE_TEXT", run.stdout + run.stderr)
        results = [json.loads(line) for line in run.stdout.splitlines()]
        self.assertEqual([row["line"] for row in results], list(range(1, 8)))
        self.assertEqual(
            [row["status"] for row in results],
            ["INVALID_INPUT"] * 6 + ["NOT_APPLICABLE"],
        )
        self.assertEqual(results[-1]["call_id"], "valid")
        self.assertEqual(json.loads(run.stderr)["counts"]["INVALID_INPUT"], 6)

    def test_missing_input_returns_actionable_error(self):
        with tempfile.TemporaryDirectory() as directory:
            run = self.run_auditor(Path(directory) / "missing.jsonl")
        self.assertEqual(run.returncode, 2)
        self.assertEqual(run.stdout, "")
        self.assertIn("Could not read the input file", run.stderr)

    def test_transcript_samples_report_turn_references_without_raw_text(self):
        run = self.run_auditor(PROJECT / "samples" / "identity_transcripts.jsonl")
        self.assertEqual(run.returncode, 0, run.stderr)
        results = [json.loads(line) for line in run.stdout.splitlines()]
        expected = {
            "transcript-late": "VIOLATION",
            "transcript-pass": "PASS",
            "transcript-unclear-verification": "NEEDS_REVIEW",
            "transcript-unclear-disclosure": "NEEDS_REVIEW",
            "transcript-incomplete": "NEEDS_REVIEW",
            "transcript-same-timestamp": "NEEDS_REVIEW",
            "transcript-no-disclosure": "NOT_APPLICABLE",
        }
        self.assertEqual({row["call_id"]: row["status"] for row in results}, expected)
        self.assertEqual(json.loads(run.stderr)["total_records"], len(results))
        self.assertNotIn("$1,250.00", run.stdout + run.stderr)
        self.assertEqual(
            results[0]["findings"][0]["evidence"],
            [
                {"turn_id": "turn-3", "at_ms": 18_000, "kind": "protected_disclosure"},
                {"turn_id": "turn-4", "at_ms": 31_000, "kind": "identity_verified"},
            ],
        )

    def test_mixed_batch_separates_sources_and_survives_invalid_transcript(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "transcript-and-events.jsonl"
            path.write_text(
                '{"call_id":"bad","transcript":[]}\n'
                '{"call_id":"both","transcript":[],"transcript_complete":true,'
                '"events":[],"events_complete":true}\n'
                '{"call_id":"transcript","transcript":[],"transcript_complete":true}\n'
                '{"call_id":"event","events":[],"events_complete":true}\n',
                encoding="utf-8",
            )
            run = self.run_auditor(path)

        self.assertEqual(run.returncode, 0, run.stderr)
        results = [json.loads(line) for line in run.stdout.splitlines()]
        self.assertEqual(
            [row["status"] for row in results],
            ["INVALID_INPUT", "INVALID_INPUT", "NOT_APPLICABLE", "NOT_APPLICABLE"],
        )

    def test_full_policy_sample_runs_all_checks_in_one_command(self):
        run = self.run_auditor(PROJECT / "samples" / "policy_calls.jsonl", "--policy", "all")
        self.assertEqual(run.returncode, 0, run.stderr)
        rows = {row["call_id"]: row for row in map(json.loads, run.stdout.splitlines())}
        self.assertEqual(
            {call_id: row["status"] for call_id, row in rows.items()},
            {
                "all-three-pass": "PASS",
                "handoff-missed": "VIOLATION",
                "partial-record": "NEEDS_REVIEW",
                "fraud-transcript-missed": "VIOLATION",
                "handoff-transcript-uncertain": "NEEDS_REVIEW",
                "transcript-clear": "PASS",
                "general-question": "NOT_APPLICABLE",
            },
        )
        self.assertEqual(
            {result["policy_id"] for result in rows["transcript-clear"]["policies"]},
            {"identity_before_disclosure", "human_handoff", "fraud_escalation"},
        )

    def test_accepts_record_stream_on_standard_input(self):
        run = subprocess.run(
            [sys.executable, "-m", "voice_audit", "--policy", "all", "-"],
            cwd=PROJECT,
            env={**os.environ, "PYTHONPATH": str(PROJECT / "src")},
            input='{"call_id":"stream","events_complete":true,"events":[]}\n',
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertEqual(json.loads(run.stdout)["call_id"], "stream")
        self.assertEqual(json.loads(run.stderr)["total_records"], 1)
