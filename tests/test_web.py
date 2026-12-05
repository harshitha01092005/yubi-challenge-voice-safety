import json
import unittest

from voice_audit.web import AuditInputError, DEMO, MAX_BYTES, MAX_RECORDS, audit_payload


class ReviewerPayloadTests(unittest.TestCase):
    def test_demo_runs_the_same_three_policies(self):
        audit = audit_payload(DEMO.read_bytes())
        self.assertEqual(audit["total_records"], 7)
        self.assertEqual(audit["counts"]["VIOLATION"], 2)
        self.assertEqual(audit["counts"]["NEEDS_REVIEW"], 2)
        self.assertTrue(all(len(row["policies"]) == 3 for row in audit["results"]))

    def test_payload_reports_invalid_lines_without_copying_text(self):
        audit = audit_payload(b'{private raw content\n{"call_id":"call-1","events_complete":true,"events":[]}')
        self.assertEqual([row["status"] for row in audit["results"]], ["INVALID_INPUT", "NOT_APPLICABLE"])
        self.assertEqual(audit["results"][0]["line"], 1)
        self.assertNotIn("private raw content", json.dumps(audit))

    def test_payload_limits_include_missing_final_newline(self):
        with self.assertRaisesRegex(AuditInputError, "1 MiB"):
            audit_payload(b"x" * (MAX_BYTES + 1))
        with self.assertRaisesRegex(AuditInputError, "1,000 records"):
            audit_payload(b"x\n" * MAX_RECORDS + b"x")
        with self.assertRaisesRegex(AuditInputError, "Add or load"):
            audit_payload(b"\n\t")
