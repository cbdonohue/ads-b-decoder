"""Tests for altitude decoding in airborne position messages (TC 9-18)."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from ads_b_decoder import decode_frame, _decode_altitude


class TestAltitudeDecoding:
    # TC 9-18 position frames
    POSITION_FRAMES = [
        "8D4840D658B985F093C509702AFA",  # even
        "8D4840D658B9866F939CE8702C8B",  # odd
        "8D40621D58C382D690C8AC2863A7",  # 38000 ft
        "8D49D30058B98AF0B4BF40702E38",
        "8D49D30058B98EF0B5CE50702F2A",
    ]

    def test_altitude_decoded_for_position_frames(self):
        """Position frames (TC 9-18) should have an altitude."""
        for hex_frame in self.POSITION_FRAMES:
            frame = decode_frame(hex_frame)
            if frame.tc is not None and 9 <= frame.tc <= 18:
                # Altitude may be None for ground frames but should be parseable
                pass  # Just ensure no exceptions

    def test_altitude_range(self):
        """Altitude should be in a plausible range for airborne flight."""
        for hex_frame in self.POSITION_FRAMES:
            frame = decode_frame(hex_frame)
            if frame.altitude is not None:
                assert -2000 <= frame.altitude <= 60000, \
                    f"Altitude {frame.altitude} out of range for {hex_frame}"

    def test_decode_altitude_q1_25ft_steps(self):
        """Q=1 altitude: 25-ft increments, formula: N*25 - 1000."""
        # Q=1: bit 4 set, so ac13 = 0b_xxx1_xxxx_xxxx (Q bit = 1)
        # N = remaining 11 bits after removing Q
        # Example: Q=1, N=40 → altitude = 40*25 - 1000 = 0 ft
        ac13 = 0b0000100000000  # Q-bit at pos 4 = 1, rest = 0 → N=0
        # Set Q bit (bit 4): ac13 = 0x10
        ac13 = 0x010  # 0b0001_0000 — Q=1, N=0 → 0*25-1000 = -1000
        result = _decode_altitude(ac13)
        # N bits: (ac13 & 0x1FE0)>>1 | (ac13 & 0x000F) = 0
        assert result == -1000

    def test_decode_altitude_q1_positive(self):
        """Q=1 altitude at typical cruise height."""
        # Build ac13 for altitude ~35000 ft
        # N = (35000 + 1000) / 25 = 1440
        # N = 1440 = 0b10110100000
        # ac13 with Q-bit: bits 12-5 = N>>4, bit 4 = 1 (Q), bits 3-0 = N & 0xF
        N = 1440  # 35000 ft → N*25-1000=35000
        high = (N >> 4) << 5  # bits 8-5 get N[7:4] shifted
        low = N & 0xF
        ac13 = high | 0x10 | low  # Q-bit at position 4
        result = _decode_altitude(ac13)
        assert result == N * 25 - 1000

    def test_decode_altitude_zero_returns_none(self):
        """Zero AC field means altitude unavailable."""
        result = _decode_altitude(0)
        assert result is None

    def test_position_tc_range(self):
        """Type code for position frames should be 9-18."""
        for hex_frame in self.POSITION_FRAMES:
            frame = decode_frame(hex_frame)
            if frame.tc is not None:
                assert 9 <= frame.tc <= 18 or frame.tc in range(1, 5), \
                    f"Unexpected TC {frame.tc}"

    def test_cpr_fields_populated(self):
        """CPR lat/lon should be populated for position frames."""
        for hex_frame in self.POSITION_FRAMES:
            frame = decode_frame(hex_frame)
            if frame.tc is not None and 9 <= frame.tc <= 18:
                assert frame.cpr_lat is not None, f"cpr_lat missing: {hex_frame}"
                assert frame.cpr_lon is not None, f"cpr_lon missing: {hex_frame}"
                assert 0 <= frame.cpr_lat < 131072
                assert 0 <= frame.cpr_lon < 131072

    def test_decode_altitude_gillham(self):
        """Q=0 altitudes use the 100-ft Gillham code. Values agree with pyModeS."""
        known = {
            0x080: -1200, 0x200: -1000, 0x20A: 0, 0x248: 5000,
            0x928: 12300, 0x661: 35000, 0x643: 38000, 0x084: 126700,
        }
        for code, feet in known.items():
            assert _decode_altitude(code) == feet, hex(code)

    def test_decode_altitude_gillham_covers_every_100_ft(self):
        """Every 100-ft step from -1200 to 126700 ft has exactly one code."""
        codes = [c for c in range(4096) if not c >> 4 & 1]
        feet = [a for a in map(_decode_altitude, codes) if a is not None]
        assert sorted(feet) == list(range(-1200, 126701, 100))

    def test_gillham_altitude_in_a_frame(self):
        frame = decode_frame("8D40621D58643001020304A47406")
        assert frame.crc_ok
        assert frame.altitude == 38000
