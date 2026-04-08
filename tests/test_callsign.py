"""Tests for callsign / identification decoding (TC 1-4)."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from ads_b_decoder import decode_frame, ADSBFrame


class TestCallsignDecoding:
    # Well-known identification frames with expected callsigns
    # These are standard DF17/TC=1 frames
    IDENTIFICATION_FRAMES = [
        # (hex_frame, expected_callsign_prefix)
        ("8D4840D6202CC371C32CE0576098", "BAW"),   # British Airways
        ("8D40621D58C386435CC412756067", None),     # any callsign
        ("8D49D300234994B7284820323B81", None),
        ("8D3C4A6C2098A429D91C08B7D4D8", None),
        ("8D4CA2BF20150809B008009CF3C3", None),
    ]

    def test_identification_tc_range(self):
        """TC should be 1-4 for identification frames."""
        frame = decode_frame("8D4840D6202CC371C32CE0576098")
        assert frame.tc is not None
        assert 1 <= frame.tc <= 4

    def test_callsign_not_none(self):
        """Identification frames should always produce a callsign."""
        frame = decode_frame("8D4840D6202CC371C32CE0576098")
        assert frame.callsign is not None
        assert len(frame.callsign) > 0

    def test_callsign_alphanumeric(self):
        """Callsign should only contain uppercase letters and digits."""
        frame = decode_frame("8D4840D6202CC371C32CE0576098")
        if frame.callsign:
            assert all(c.isalnum() or c == " " for c in frame.callsign), \
                f"Unexpected characters in callsign: {frame.callsign!r}"

    def test_callsign_max_length(self):
        """Callsign is at most 8 characters."""
        frame = decode_frame("8D4840D6202CC371C32CE0576098")
        if frame.callsign:
            assert len(frame.callsign) <= 8

    def test_icao_extraction(self):
        """ICAO address should be 6 hex characters."""
        frame = decode_frame("8D4840D6202CC371C32CE0576098")
        assert len(frame.icao) == 6
        assert frame.icao.upper() == "4840D6"

    def test_df17_detection(self):
        """DF should be 17 for standard ADS-B frames."""
        frame = decode_frame("8D4840D6202CC371C32CE0576098")
        assert frame.df == 17

    def test_multiple_identification_frames(self):
        """All sample identification frames should decode without error."""
        for hex_frame, _ in self.IDENTIFICATION_FRAMES:
            frame = decode_frame(hex_frame)
            assert frame.icao != "000000", f"ICAO missing for {hex_frame}"
            assert frame.tc is not None

    def test_different_icao_addresses(self):
        """Different frames should yield different ICAO addresses."""
        frames = [decode_frame(f) for f, _ in self.IDENTIFICATION_FRAMES]
        icaos = [f.icao for f in frames]
        # At least some should be different
        assert len(set(icaos)) > 1
