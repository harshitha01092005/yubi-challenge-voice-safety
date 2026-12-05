import argparse
import json
from collections import Counter
from pathlib import Path

from voice_audit.batch import audit_policies, read_record


LABELS = Path(__file__).resolve().parents[1] / "benchmarks/heldout_transcripts.jsonl"


def _ratio(numerator, denominator):
    return round(numerator / denominator, 3) if denominator else None


def evaluate(labels):
    results = {}
    cases = 0
    for line in labels.read_bytes().splitlines():
        case = json.loads(line)
        expected = case["expected"]
        reports = {result.policy_id: result.status.value for result in audit_policies(read_record(line))}
        if expected.keys() != reports.keys() or not set(expected.values()) <= {
            "PASS", "VIOLATION", "NEEDS_REVIEW", "NOT_APPLICABLE"
        }:
            raise ValueError(f"invalid evaluation labels on line {cases + 1}")
        for policy, label in expected.items():
            results.setdefault(policy, Counter())[(label, reports[policy])] += 1
        cases += 1

    metrics = {}
    for policy, confusion in results.items():
        true_positive = confusion[("VIOLATION", "VIOLATION")]
        actual_violations = sum(n for (actual, _), n in confusion.items() if actual == "VIOLATION")
        predicted_violations = sum(n for (_, predicted), n in confusion.items() if predicted == "VIOLATION")
        metrics[policy] = {
            "exact_status_accuracy": _ratio(sum(
                n for (expected, predicted), n in confusion.items() if expected == predicted
            ), cases),
            "review_rate": _ratio(sum(n for (_, predicted), n in confusion.items() if predicted == "NEEDS_REVIEW"), cases),
            "violation_labels": actual_violations,
            "violation_precision": _ratio(true_positive, predicted_violations),
            "violation_recall": _ratio(true_positive, actual_violations),
            "violation_recall_with_review": _ratio(
                true_positive + confusion[("VIOLATION", "NEEDS_REVIEW")], actual_violations
            ),
            "confusion": {
                label: {predicted: n for (actual, predicted), n in confusion.items() if actual == label}
                for label, _ in sorted(confusion)
            },
        }
    print(json.dumps({"calls": cases, "policies": metrics}, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("labels", nargs="?", type=Path, default=LABELS)
    evaluate(parser.parse_args().labels)
