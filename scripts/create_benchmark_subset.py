"""Create an upload-friendly contiguous subset of a large telemetry CSV."""

from __future__ import annotations

import argparse
from pathlib import Path


def create_subset(source: Path, destination: Path, target_bytes: int = 50_000_000) -> tuple[int, int]:
    """Copy complete CSV rows through *target_bytes*, retaining the original header."""
    destination.parent.mkdir(parents=True, exist_ok=True)
    rows = 0
    with source.open("rb") as input_file, destination.open("wb") as output_file:
        header = input_file.readline()
        if not header:
            raise ValueError("Source CSV is empty.")
        output_file.write(header)
        written = len(header)
        for row in input_file:
            if written + len(row) > target_bytes:
                break
            output_file.write(row)
            written += len(row)
            rows += 1
    return rows, written


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("destination", type=Path)
    parser.add_argument("--target-mb", type=float, default=50.0)
    args = parser.parse_args()
    rows, size = create_subset(args.source, args.destination, int(args.target_mb * 1_000_000))
    print(f"Created {args.destination}: {rows:,} data rows, {size / 1_000_000:.2f} MB")
