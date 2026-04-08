"""
cpr.py — Compact Position Reporting (CPR) decoder for ADS-B.

CPR encodes latitude/longitude into 17-bit fields.  A full position fix
requires either:
  * Two consecutive frames — one odd (F=1) and one even (F=0).
  * A reference position combined with a single frame (local decode).

Reference:
    ICAO Annex 10, Volume IV, Section 3.1.2.9.6 (ADS-B CPR)
"""

import math

NZ = 15  # Number of latitude zones (even)


def _NL(lat: float) -> int:
    """Number of longitude zones for a given latitude."""
    if abs(lat) >= 87.0:
        return 1
    if abs(lat) == 0.0:
        return 59
    nl = math.floor(
        2 * math.pi
        / math.acos(
            1.0
            - (1 - math.cos(math.pi / (2 * NZ)))
            / (math.cos(math.pi / 180.0 * abs(lat)) ** 2)
        )
    )
    return max(nl, 1)


def _dLat(is_odd: bool) -> float:
    """Latitude zone size in degrees."""
    return 360.0 / (4 * NZ - (1 if is_odd else 0))


def decode_global(
    even_lat_cpr: int,
    even_lon_cpr: int,
    odd_lat_cpr: int,
    odd_lon_cpr: int,
    most_recent_odd: bool,
) -> tuple[float, float]:
    """
    Global CPR decode using an even/odd pair.

    Args:
        even_lat_cpr: 17-bit CPR latitude from the *even* frame.
        even_lon_cpr: 17-bit CPR longitude from the *even* frame.
        odd_lat_cpr:  17-bit CPR latitude from the *odd* frame.
        odd_lon_cpr:  17-bit CPR longitude from the *odd* frame.
        most_recent_odd: True if the most recently received frame was odd.

    Returns:
        (latitude, longitude) in decimal degrees.

    Raises:
        ValueError: If the position cannot be determined (e.g., zone conflict).
    """
    # Normalise CPR values to [0, 1)
    Rlat_e = even_lat_cpr / 131072.0
    Rlat_o = odd_lat_cpr / 131072.0
    Rlon_e = even_lon_cpr / 131072.0
    Rlon_o = odd_lon_cpr / 131072.0

    dlat_e = _dLat(False)
    dlat_o = _dLat(True)

    j = math.floor(59 * Rlat_e - 60 * Rlat_o + 0.5)

    lat_e = dlat_e * ((j % 60) + Rlat_e)
    lat_o = dlat_o * ((j % 59) + Rlat_o)

    # Wrap to [-90, 90]
    if lat_e >= 270:
        lat_e -= 360
    if lat_o >= 270:
        lat_o -= 360

    # Both latitudes must be in the same NL band
    if _NL(lat_e) != _NL(lat_o):
        raise ValueError("CPR: even/odd latitudes span different NL zones.")

    lat = lat_o if most_recent_odd else lat_e

    nl = _NL(lat)
    if most_recent_odd:
        ni = max(nl - 1, 1)
        dlon = 360.0 / ni
        m = math.floor(Rlon_e * (nl - 1) - Rlon_o * nl + 0.5)
        lon = dlon * ((m % ni) + Rlon_o)
    else:
        ni = max(nl, 1)
        dlon = 360.0 / ni
        m = math.floor(Rlon_e * (nl - 1) - Rlon_o * nl + 0.5)
        lon = dlon * ((m % ni) + Rlon_e)

    if lon >= 180:
        lon -= 360

    return lat, lon


def decode_local(
    ref_lat: float,
    ref_lon: float,
    lat_cpr: int,
    lon_cpr: int,
    is_odd: bool,
) -> tuple[float, float]:
    """
    Local (single-frame) CPR decode given a reference position.

    Args:
        ref_lat: Reference latitude in decimal degrees.
        ref_lon: Reference longitude in decimal degrees.
        lat_cpr: 17-bit CPR latitude.
        lon_cpr: 17-bit CPR longitude.
        is_odd: True if this is an odd frame.

    Returns:
        (latitude, longitude) in decimal degrees.
    """
    dlat = _dLat(is_odd)
    Rlat = lat_cpr / 131072.0

    j = math.floor(ref_lat / dlat) + math.floor(
        0.5 + ((ref_lat % dlat) / dlat) - Rlat
    )
    lat = dlat * (j + Rlat)

    nl = _NL(lat)
    ni = max(nl - (1 if is_odd else 0), 1)
    dlon = 360.0 / ni
    Rlon = lon_cpr / 131072.0

    m = math.floor(ref_lon / dlon) + math.floor(
        0.5 + ((ref_lon % dlon) / dlon) - Rlon
    )
    lon = dlon * (m + Rlon)

    if lon >= 180:
        lon -= 360
    if lon < -180:
        lon += 360

    return lat, lon
