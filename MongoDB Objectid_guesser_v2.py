#!/usr/bin/env python3
"""
MongoDB ObjectId Guesser v2.0
Offline candidate generator and sample analyzer.

This tool only generates syntactically valid ObjectId candidates from
user-supplied samples. It does not connect to databases or send HTTP requests.
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import sys
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable

VERSION = "2.0"
OID_RE = re.compile(r"^[0-9a-fA-F]{24}$")
MAX_TIMESTAMP = 0xFFFFFFFF
MAX_COUNTER = 0xFFFFFF


@dataclass(frozen=True)
class Sample:
    oid: str
    timestamp: int
    random_part: str
    counter: int

    @property
    def timestamp_utc(self) -> str:
        return datetime.fromtimestamp(
            self.timestamp, tz=timezone.utc
        ).isoformat().replace("+00:00", "Z")


def parse_oid(value: str) -> Sample:
    oid = value.strip().lower()
    if not OID_RE.fullmatch(oid):
        raise ValueError(
            f"Invalid ObjectId {value!r}: expected exactly 24 hexadecimal characters"
        )

    return Sample(
        oid=oid,
        timestamp=int(oid[:8], 16),
        random_part=oid[8:18],
        counter=int(oid[18:], 16),
    )


def load_samples(cli_samples: list[str], samples_file: str | None) -> list[Sample]:
    raw_values = list(cli_samples)

    if samples_file:
        path = Path(samples_file)
        if not path.is_file():
            raise ValueError(f"Samples file not found: {path}")
        for line_number, line in enumerate(
            path.read_text(encoding="utf-8").splitlines(), start=1
        ):
            value = line.strip()
            if not value or value.startswith("#"):
                continue
            # Permit CSV-like lines only when the first field is an ObjectId.
            value = value.split(",", 1)[0].strip()
            if value.lower() in {"objectid", "oid", "sample"}:
                continue
            try:
                parse_oid(value)
            except ValueError as exc:
                raise ValueError(
                    f"{path}:{line_number}: {exc}"
                ) from exc
            raw_values.append(value)

    if not raw_values:
        raise ValueError("Provide at least one ObjectId or --samples-file")

    parsed = [parse_oid(value) for value in raw_values]

    # Preserve first-seen order while removing duplicate sample IDs.
    unique: dict[str, Sample] = {}
    for sample in parsed:
        unique.setdefault(sample.oid, sample)

    return list(unique.values())


def analyze_samples(samples: list[Sample]) -> dict:
    by_random: dict[str, list[Sample]] = defaultdict(list)
    for sample in samples:
        by_random[sample.random_part].append(sample)

    comparisons = []
    for random_part, group in sorted(by_random.items()):
        ordered = sorted(group, key=lambda item: (item.timestamp, item.counter))
        for left, right in zip(ordered, ordered[1:]):
            comparisons.append({
                "random_part": random_part,
                "from_oid": left.oid,
                "to_oid": right.oid,
                "timestamp_delta_seconds": right.timestamp - left.timestamp,
                "counter_delta_mod_24bit": (
                    right.counter - left.counter
                ) & MAX_COUNTER,
            })

    return {
        "sample_count": len(samples),
        "random_component_groups": {
            key: [sample.oid for sample in value]
            for key, value in sorted(by_random.items())
        },
        "comparisons": comparisons,
    }


def estimate_upper_bound(
    samples: list[Sample], time_window: int, counter_window: int
) -> int:
    total = 0
    counter_count = 2 * counter_window + 1

    for sample in samples:
        low_ts = max(0, sample.timestamp - time_window)
        high_ts = min(MAX_TIMESTAMP, sample.timestamp + time_window)
        total += (high_ts - low_ts + 1) * counter_count

    return total


def generate_candidates(
    samples: list[Sample],
    time_window: int,
    counter_window: int,
    max_candidates: int,
) -> dict[str, set[str]]:
    """
    Return candidate ObjectIds mapped to the sample IDs that produced them.
    The 5-byte random component is taken only from supplied samples.
    """
    candidates: dict[str, set[str]] = {}

    upper_bound = estimate_upper_bound(samples, time_window, counter_window)
    if upper_bound > max_candidates:
        raise ValueError(
            f"Estimated generation work is {upper_bound:,} candidates, "
            f"above --max-candidates {max_candidates:,}. "
            "Reduce the windows or explicitly raise the limit."
        )

    for sample in samples:
        start_ts = max(0, sample.timestamp - time_window)
        end_ts = min(MAX_TIMESTAMP, sample.timestamp + time_window)

        for timestamp in range(start_ts, end_ts + 1):
            for offset in range(-counter_window, counter_window + 1):
                counter = (sample.counter + offset) & MAX_COUNTER
                candidate = (
                    f"{timestamp:08x}"
                    f"{sample.random_part}"
                    f"{counter:06x}"
                )
                candidates.setdefault(candidate, set()).add(sample.oid)

                if len(candidates) > max_candidates:
                    raise ValueError(
                        f"Unique candidate limit exceeded ({max_candidates:,})"
                    )

    return candidates


def candidate_record(oid: str, sources: set[str]) -> dict:
    sample = parse_oid(oid)
    return {
        "object_id": sample.oid,
        "timestamp_unix": sample.timestamp,
        "timestamp_utc": sample.timestamp_utc,
        "random_component": sample.random_part,
        "counter": sample.counter,
        "derived_from": sorted(sources),
    }


def write_output(
    output_path: Path,
    output_format: str,
    candidates: dict[str, set[str]],
    analysis: dict,
) -> None:
    records = [
        candidate_record(oid, sources)
        for oid, sources in sorted(
            candidates.items(),
            key=lambda item: (
                int(item[0][:8], 16),
                item[0][8:18],
                int(item[0][18:], 16),
            ),
        )
    ]

    output_path.parent.mkdir(parents=True, exist_ok=True)

    if output_format == "txt":
        with output_path.open("w", encoding="utf-8") as handle:
            for record in records:
                handle.write(record["object_id"] + "\n")

    elif output_format == "csv":
        fieldnames = [
            "object_id",
            "timestamp_unix",
            "timestamp_utc",
            "random_component",
            "counter",
            "derived_from",
        ]
        with output_path.open("w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=fieldnames)
            writer.writeheader()
            for record in records:
                row = dict(record)
                row["derived_from"] = ";".join(row["derived_from"])
                writer.writerow(row)

    elif output_format == "jsonl":
        with output_path.open("w", encoding="utf-8") as handle:
            for record in records:
                handle.write(json.dumps(record, sort_keys=True) + "\n")

    elif output_format == "json":
        payload = {
            "tool": "MongoDB ObjectId Guesser",
            "version": VERSION,
            "analysis": analysis,
            "candidate_count": len(records),
            "candidates": records,
        }
        output_path.write_text(
            json.dumps(payload, indent=2), encoding="utf-8"
        )

    else:
        raise ValueError(f"Unsupported output format: {output_format}")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="oid-guesser",
        description=(
            "Analyze supplied MongoDB ObjectIds and generate offline "
            "candidate IDs. No database or network probing is performed."
        ),
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )

    parser.add_argument(
        "samples",
        nargs="*",
        help="One or more 24-character hexadecimal ObjectIds",
    )
    parser.add_argument(
        "-f", "--samples-file",
        help="Text file containing one ObjectId per line",
    )
    parser.add_argument(
        "-t", "--time-window",
        type=int,
        default=5,
        metavar="SECONDS",
        help="Generate timestamps within +/- this many seconds",
    )
    parser.add_argument(
        "-c", "--counter-window",
        type=int,
        default=20,
        metavar="COUNT",
        help="Generate counters within +/- this many values",
    )
    parser.add_argument(
        "-o", "--output",
        default="oid_candidates.csv",
        help="Output filename",
    )
    parser.add_argument(
        "--format",
        choices=("auto", "txt", "csv", "json", "jsonl"),
        default="auto",
        help="Output format; auto uses the output file extension",
    )
    parser.add_argument(
        "--max-candidates",
        type=int,
        default=250_000,
        help="Maximum estimated/unique candidate count",
    )
    parser.add_argument(
        "--preview",
        type=int,
        default=12,
        help="Number of generated candidates to print",
    )
    parser.add_argument(
        "--analyze-only",
        action="store_true",
        help="Analyze samples without generating candidates",
    )

    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()

    try:
        if args.time_window < 0:
            raise ValueError("--time-window cannot be negative")
        if not 0 <= args.counter_window <= MAX_COUNTER:
            raise ValueError(
                f"--counter-window must be between 0 and {MAX_COUNTER}"
            )
        if args.max_candidates < 1:
            raise ValueError("--max-candidates must be at least 1")
        if args.preview < 0:
            raise ValueError("--preview cannot be negative")

        samples = load_samples(args.samples, args.samples_file)
        analysis = analyze_samples(samples)

        print(f"\nMongoDB ObjectId Guesser v{VERSION}")
        print("=" * 58)
        print(f"Unique samples       : {len(samples)}")
        print(f"Random-component groups: {len(analysis['random_component_groups'])}")

        for index, sample in enumerate(samples, start=1):
            print(f"\nSample {index}: {sample.oid}")
            print(f"  Timestamp : {sample.timestamp} ({sample.timestamp_utc})")
            print(f"  Random    : {sample.random_part}")
            print(f"  Counter   : {sample.counter} (0x{sample.counter:06x})")

        print("\nRandom-component grouping:")
        for random_part, group in analysis["random_component_groups"].items():
            print(f"  {random_part}: {len(group)} sample(s)")

        if analysis["comparisons"]:
            print("\nAdjacent sample comparisons (same random component):")
            for item in analysis["comparisons"]:
                print(
                    "  "
                    f"{item['from_oid']} -> {item['to_oid']} | "
                    f"time delta={item['timestamp_delta_seconds']}s | "
                    f"counter delta mod 2^24={item['counter_delta_mod_24bit']}"
                )

        if args.analyze_only:
            print("\n[+] Analysis complete; candidate generation skipped.")
            return 0

        estimate = estimate_upper_bound(
            samples, args.time_window, args.counter_window
        )
        print(f"\nEstimated upper bound : {estimate:,}")
        print(f"Timestamp window      : +/- {args.time_window}s")
        print(f"Counter window        : +/- {args.counter_window}")

        candidates = generate_candidates(
            samples,
            args.time_window,
            args.counter_window,
            args.max_candidates,
        )

        output_path = Path(args.output)
        output_format = args.format
        if output_format == "auto":
            suffix = output_path.suffix.lower().lstrip(".")
            output_format = suffix if suffix in {"txt", "csv", "json", "jsonl"} else "csv"

        write_output(
            output_path,
            output_format,
            candidates,
            analysis,
        )

        print("\n[+] Generation complete")
        print(f"Unique candidates      : {len(candidates):,}")
        print(f"Duplicates eliminated  : {estimate - len(candidates):,}")
        print(f"Output format          : {output_format}")
        print(f"Saved                  : {output_path.resolve()}")

        print(f"\nFirst {min(args.preview, len(candidates))} candidates:")
        for oid in list(sorted(candidates))[:args.preview]:
            print(f"  {oid}")

        print(
            "\nNote: candidates are guesses, not proof that a document exists. "
            "The 5-byte random component is preserved from supplied samples."
        )
        return 0

    except (ValueError, OSError, OverflowError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
