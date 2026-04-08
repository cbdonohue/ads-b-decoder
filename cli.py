#!/usr/bin/env python3
"""
cli.py — Command-line interface for the ADS-B decoder.

Usage:
    # Decode frames from stdin (one hex frame per line):
    echo "8D4840D6202CC371C32CE0576098" | python cli.py

    # Decode frames from a file:
    python cli.py --file tests/fixtures/sample_frames.txt

    # Simulate with the built-in sample frames:
    python cli.py --simulate

    # Show raw JSON output:
    python cli.py --file frames.txt --json

    # Verbose: include CRC and error details:
    python cli.py --file frames.txt --verbose
"""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import asdict
from pathlib import Path
from typing import Iterable

from ads_b_decoder import ADSBDecoder, frame_summary

SAMPLE_FRAMES_PATH = Path(__file__).parent / "tests" / "fixtures" / "sample_frames.txt"


def load_frames_from_file(path: Path) -> list[str]:
    frames = []
    with path.open() as fh:
        for line in fh:
            line = line.strip()
            if line and not line.startswith("#"):
                frames.append(line)
    return frames


def process_frames(
    frames: Iterable[str],
    as_json: bool = False,
    verbose: bool = False,
) -> None:
    decoder = ADSBDecoder()
    for raw in frames:
        raw = raw.strip()
        if not raw or raw.startswith("#"):
            continue
        frame = decoder.feed(raw)
        if as_json:
            d = asdict(frame)
            if not verbose:
                d.pop("errors", None)
            print(json.dumps(d))
        else:
            summary = frame_summary(frame)
            print(summary)
            if verbose and frame.errors:
                for err in frame.errors:
                    print(f"  ⚠  {err}", file=sys.stderr)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Pure-Python ADS-B Mode S decoder",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    source = parser.add_mutually_exclusive_group()
    source.add_argument(
        "--file", "-f",
        metavar="PATH",
        help="Read hex frames from a file (one per line).",
    )
    source.add_argument(
        "--simulate", "-s",
        action="store_true",
        help="Decode the built-in sample frames (tests/fixtures/sample_frames.txt).",
    )
    parser.add_argument(
        "--json", "-j",
        action="store_true",
        help="Output decoded frames as JSON (one object per line).",
    )
    parser.add_argument(
        "--verbose", "-v",
        action="store_true",
        help="Include CRC status and error details.",
    )
    args = parser.parse_args()

    if args.simulate:
        if not SAMPLE_FRAMES_PATH.exists():
            print(f"Sample frames not found at {SAMPLE_FRAMES_PATH}", file=sys.stderr)
            sys.exit(1)
        frames = load_frames_from_file(SAMPLE_FRAMES_PATH)
        print(f"# Simulating {len(frames)} sample frames\n")
        process_frames(frames, as_json=args.json, verbose=args.verbose)

    elif args.file:
        path = Path(args.file)
        if not path.exists():
            print(f"File not found: {path}", file=sys.stderr)
            sys.exit(1)
        frames = load_frames_from_file(path)
        process_frames(frames, as_json=args.json, verbose=args.verbose)

    else:
        # Read from stdin
        if sys.stdin.isatty():
            print("Reading hex frames from stdin (Ctrl-D to stop)…", file=sys.stderr)
        process_frames(sys.stdin, as_json=args.json, verbose=args.verbose)


if __name__ == "__main__":
    main()
