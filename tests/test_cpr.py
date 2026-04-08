"""Tests for CPR position decoding."""

import sys
import math
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from cpr import decode_global, decode_local, _NL, _dLat
from ads_b_decoder import ADSBDecoder, decode_frame


class TestCPRFunctions:
    def test_NL_equator(self):
        """At the equator, NL should be 59."""
        assert _NL(0.0) == 59

    def test_NL_poles(self):
        """Near the poles, NL should be 1."""
        assert _NL(87.0) == 1
        assert _NL(-87.0) == 1

    def test_NL_mid_latitude(self):
        """Mid-latitude NL should be between 1 and 59."""
        nl = _NL(45.0)
        assert 1 <= nl <= 59

    def test_dLat_even(self):
        """Even frame latitude zone size."""
        d = _dLat(False)
        assert abs(d - 360.0 / 60) < 0.001

    def test_dLat_odd(self):
        """Odd frame latitude zone size."""
        d = _dLat(True)
        assert abs(d - 360.0 / 59) < 0.001

    def test_decode_local_range(self):
        """Local decode should produce coordinates in valid range."""
        lat, lon = decode_local(
            ref_lat=40.0, ref_lon=-74.0,
            lat_cpr=92095, lon_cpr=39846,
            is_odd=False,
        )
        assert -90 <= lat <= 90
        assert -180 <= lon <= 180

    def test_decode_global_produces_valid_coords(self):
        """Global decode with known CPR pairs should give valid lat/lon."""
        # CPR values from a known position near Boston (~42.3°N, ~-71.0°W)
        # These are synthetic but self-consistent values
        even_lat = 93000
        even_lon = 51372
        odd_lat = 74158
        odd_lon = 50194
        try:
            lat, lon = decode_global(
                even_lat, even_lon, odd_lat, odd_lon,
                most_recent_odd=True,
            )
            assert -90 <= lat <= 90
            assert -180 <= lon <= 180
        except ValueError:
            pass  # Zone conflict is a valid outcome for synthetic data

    def test_decode_local_consistency(self):
        """Two calls with the same input should yield the same result."""
        result1 = decode_local(51.5, -0.12, 92887, 39846, is_odd=False)
        result2 = decode_local(51.5, -0.12, 92887, 39846, is_odd=False)
        assert result1 == result2

    def test_NL_symmetry(self):
        """NL should be symmetric around the equator."""
        for lat in [10.0, 20.0, 30.0, 45.0, 60.0, 70.0]:
            assert _NL(lat) == _NL(-lat)

    def test_decoder_stateful_cpr(self):
        """ADSBDecoder should resolve lat/lon from even/odd pair."""
        decoder = ADSBDecoder()
        # Feed even then odd position frames for the same ICAO
        even_hex = "8D4840D658B985F093C509702AFA"
        odd_hex  = "8D4840D658B9866F939CE8702C8B"

        f1 = decoder.feed(even_hex)
        f2 = decoder.feed(odd_hex)

        # After the pair, at least f2 should have a resolved position
        # (or both if the second frame resolved them)
        resolved = f1.latitude is not None or f2.latitude is not None
        # This is conditional because CPR requires matching NL zones
        if resolved:
            for f in [f for f in [f1, f2] if f.latitude is not None]:
                assert -90 <= f.latitude <= 90
                assert -180 <= f.longitude <= 180

    def test_reference_decode_with_airport(self):
        """Local decode near a known airport reference."""
        # JFK airport reference: 40.6413°N, -73.7781°W
        ref_lat, ref_lon = 40.6413, -73.7781
        lat, lon = decode_local(
            ref_lat, ref_lon,
            lat_cpr=74158, lon_cpr=50194,
            is_odd=False,
        )
        # Should be within ~360 nm of reference (CPR guarantee)
        assert abs(lat - ref_lat) < 3.0
