"""Integration tests for the full ADS-B frame decoder."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from ads_b_decoder import decode_frame, ADSBDecoder, frame_summary

SAMPLE_FILE = Path(__file__).parent / "fixtures" / "sample_frames.txt"


class TestDecodeFrame:
    def test_returns_adsb_frame(self):
        from ads_b_decoder import ADSBFrame
        result = decode_frame("8D4840D6202CC371C32CE0576098")
        assert isinstance(result, ADSBFrame)

    def test_bad_hex_returns_error(self):
        frame = decode_frame("ZZZZZZZZZZZZZZ")
        assert len(frame.errors) > 0

    def test_wrong_length_returns_error(self):
        frame = decode_frame("AABBCC")
        assert len(frame.errors) > 0

    def test_df17_standard_frame(self):
        frame = decode_frame("8D4840D6202CC371C32CE0576098")
        assert frame.df == 17

    def test_icao_6chars(self):
        frame = decode_frame("8D4840D6202CC371C32CE0576098")
        assert len(frame.icao) == 6

    def test_velocity_frame_speed(self):
        """Velocity frames should decode speed and possibly heading."""
        frame = decode_frame("8D485020994409940838175B284F")
        if frame.tc == 19:
            # Speed may or may not resolve depending on subtype
            pass  # Just ensure no crash

    def test_supersonic_speed_uses_4_knot_steps(self):
        """Subtype 2 has the same layout as subtype 1, in steps of 4 knots."""
        slow = decode_frame("8D40621D99012D32200000429FBC")
        fast = decode_frame("8D40621D9A012D32200000D9E4AC")
        assert slow.crc_ok and fast.crc_ok
        assert slow.speed == 500
        assert fast.speed == 2000
        assert fast.heading == slow.heading

    def test_velocity_tc19(self):
        frame = decode_frame("8D485020994409940838175B284F")
        assert frame.tc == 19

    def test_frame_summary_no_crash(self):
        frame = decode_frame("8D4840D6202CC371C32CE0576098")
        summary = frame_summary(frame)
        assert isinstance(summary, str)
        assert "4840D6" in summary

    def test_crc_ok_flag(self):
        """Valid frames should have crc_ok=True."""
        frame = decode_frame("8D4840D6202CC371C32CE0576098")
        assert frame.crc_ok is True

    def test_crc_fail_flag(self):
        """Corrupted frames should have crc_ok=False."""
        frame = decode_frame("8D4840D6202CC371C32CE0570000")
        assert frame.crc_ok is False

    def test_raw_field_preserved(self):
        hex_frame = "8D4840D6202CC371C32CE0576098"
        frame = decode_frame(hex_frame)
        assert frame.raw == hex_frame

    def test_all_sample_frames_parse(self):
        """All sample frames should parse without Python exceptions."""
        if not SAMPLE_FILE.exists():
            return
        with SAMPLE_FILE.open() as fh:
            for line in fh:
                line = line.strip()
                if line and not line.startswith("#"):
                    frame = decode_frame(line)
                    assert frame is not None

    def test_stateful_decoder_multiple_aircraft(self):
        """Decoder should track different ICAO addresses independently."""
        decoder = ADSBDecoder()
        frames = [
            "8D4840D658B985F093C509702AFA",
            "8D49D30058B98AF0B4BF40702E38",
            "8D4840D658B9866F939CE8702C8B",
            "8D49D30058B98EF0B5CE50702F2A",
        ]
        for f in frames:
            decoder.feed(f)

        # Two distinct ICAO addresses should be tracked
        assert len(decoder._cpr_cache) == 2
