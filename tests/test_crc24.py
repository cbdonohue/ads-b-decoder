"""Tests for CRC-24 checksum validation."""

import pytest
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from crc24 import crc24, verify_frame, frame_crc

# Known-good DF17 frames with valid CRC-24 (computed from payload)
VALID_FRAMES = [
    "8D4840D6202CC371C32CE0576098",
    "8D40621D58C386435CC412692AD6",
    "8D49D300234994B7284820B29ACA",
    "8D485020994409940838AAA2B3B4",
    "8D40621D990483868008BB221FE4",
    "8D4840D658B985F093C509748E23",
    "8D4840D658B9866F939CE8A4B09E",
]


class TestCRC24:
    def test_crc24_zero_input(self):
        assert crc24(b"\x00") == 0

    def test_crc24_known_value(self):
        # CRC of b'\x8D\x48\x40\xD6\x20\x2C\xC3\x71\xC3\x2C\xE0' should
        # equal the last 3 bytes of the full frame
        data = bytes.fromhex("8D4840D6202CC371C32CE0")
        expected = int("576098", 16)
        assert crc24(data) == expected

    def test_verify_frame_valid(self):
        for frame in VALID_FRAMES:
            assert verify_frame(frame), f"Frame {frame} should be valid"

    def test_verify_frame_corrupted(self):
        # Flip a bit in a known-good frame
        good = "8D4840D6202CC371C32CE0576098"
        corrupted = good[:-2] + "FF"
        assert not verify_frame(corrupted)

    def test_verify_frame_invalid_length(self):
        with pytest.raises(ValueError):
            verify_frame("AABBCC")  # 6 chars — not valid

    def test_frame_crc_returns_hex(self):
        crc = frame_crc("8D4840D6202CC371C32CE0576098")
        assert len(crc) == 6
        assert all(c in "0123456789ABCDEF" for c in crc)

    def test_frame_crc_matches_last_3_bytes(self):
        frame = "8D4840D6202CC371C32CE0576098"
        computed = frame_crc(frame)
        assert computed == frame[-6:].upper()

    def test_crc24_deterministic(self):
        data = bytes.fromhex("8D485020994409940838175B")
        result1 = crc24(data)
        result2 = crc24(data)
        assert result1 == result2

    def test_verify_multiple_valid_frames(self):
        valid_count = sum(1 for f in VALID_FRAMES if verify_frame(f))
        assert valid_count == len(VALID_FRAMES)
