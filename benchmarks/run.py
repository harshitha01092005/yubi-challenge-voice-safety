import argparse
import json
from math import ceil
import os
from pathlib import Path
import platform
import random
import resource
import subprocess
import sys
from time import perf_counter, perf_counter_ns

from voice_audit.batch import audit_records, read_record, report_call, status_counts


ROOT = Path(__file__).resolve().parents[1]
TEMPLATE_COUNT = 256
LATENCY_SAMPLE_STRIDE = 127  # Coprime with TEMPLATE_COUNT, so samples cover every template.


def payloads(seed):
    rng = random.Random(seed)
    samples = [json.loads(line) for line in (ROOT / "samples/policy_calls.jsonl").read_text().splitlines()]
    event_samples = [sample for sample in samples if "events" in sample]
    transcript_samples = [sample for sample in samples if "transcript" in sample]
    records = []
    for index in range(TEMPLATE_COUNT):
        source = "transcript" if index % 2 else "events"
        sample = rng.choice(transcript_samples if source == "transcript" else event_samples)
        record = {key: value for key, value in sample.items() if key != "call_id"}
        offset = rng.randrange(5_000)
        items = [{**item, "at_ms": item["at_ms"] + offset} for item in sample[source]]
        if source == "transcript" and index % 16 == 1:
            items.extend(
                {
                    "turn_id": f"small-talk-{turn}",
                    "speaker": "agent" if turn % 2 == 0 else "caller",
                    "at_ms": turn * 400,
                    "text": "Thanks for your patience." if turn % 2 == 0 else "Okay, thank you.",
                }
                for turn in range(24)
            )
        rng.shuffle(items)
        record[source] = items
        records.append(json.dumps(record, separators=(",", ":")).encode("utf-8")[1:])
    return records


def workload(count, seed):
    templates = payloads(seed)
    for index in range(count):
        prefix = b'{"call_id":"load-%d",' % index
        yield prefix + templates[index % len(templates)]


def measure(count, seed):
    counts = status_counts()
    latencies = []
    records = audit_records(workload(count, seed), all_policies=True)
    with open(os.devnull, "w", encoding="utf-8") as sink:
        start = perf_counter()
        for index in range(count):
            sample_latency = index % LATENCY_SAMPLE_STRIDE == 0
            if sample_latency:
                tick = perf_counter_ns()
            row = next(records)
            counts[row["status"]] += 1
            sink.write(json.dumps(row) + "\n")
            if sample_latency:
                latencies.append((perf_counter_ns() - tick) / 1_000)
        sink.flush()
        elapsed = perf_counter() - start

    max_rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    if sys.platform != "darwin":
        max_rss *= 1024
    latencies.sort()
    return {
        "calls": count,
        "seconds": round(elapsed, 3),
        "calls_per_second": round(count / elapsed),
        "peak_rss_mib": round(max_rss / (1024 ** 2), 2),
        "sample_latency_us": {
            "p50": round(latencies[ceil(0.50 * len(latencies)) - 1], 2),
            "p95": round(latencies[ceil(0.95 * len(latencies)) - 1], 2),
            "samples": len(latencies),
        },
        "counts": counts,
    }


def profile_stages(count, seed):
    elapsed_ns = [0, 0, 0]
    for line in workload(count, seed):
        t0 = perf_counter_ns()
        call = read_record(line)
        t1 = perf_counter_ns()
        report = report_call(call, all_policies=True)
        t2 = perf_counter_ns()
        json.dumps(report)
        t3 = perf_counter_ns()
        elapsed_ns[0] += t1 - t0
        elapsed_ns[1] += t2 - t1
        elapsed_ns[2] += t3 - t2
    total = sum(elapsed_ns)
    return {
        stage: round(100 * duration / total, 1)
        for stage, duration in zip(("parse_and_extract", "audit_and_report", "encode_json"), elapsed_ns)
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--sizes", type=int, nargs="+", default=[100_000, 1_000_000])
    parser.add_argument("--profile-calls", type=int, default=20_000)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--worker", type=int, help=argparse.SUPPRESS)
    args = parser.parse_args()
    if min(args.sizes + [args.profile_calls, args.worker if args.worker is not None else 1]) < 1:
        parser.error("call counts must be positive")
    if args.worker is not None:
        print(json.dumps(measure(args.worker, args.seed)))
        return

    results = [
        json.loads(subprocess.check_output(
            [sys.executable, __file__, "--worker", str(size), "--seed", str(args.seed)]
        ))
        for size in args.sizes
    ]
    print(json.dumps({
        "environment": {"os": platform.platform(), "python": platform.python_version()},
        "workload": {
            "seed": args.seed,
            "templates": TEMPLATE_COUNT,
            "transcript_share": 0.5,
            "workers": 1,
            "sink": os.devnull,
            "latency_sample_stride": LATENCY_SAMPLE_STRIDE,
        },
        "load_runs": results,
        "stage_profile_calls": args.profile_calls,
        "stage_time_percent": profile_stages(args.profile_calls, args.seed),
    }, indent=2))


if __name__ == "__main__":
    main()
