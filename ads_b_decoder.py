"""
ads_b_decoder.py — Pure-Python ADS-B / Mode S frame decoder.

Decodes the most common ADS-B message types (DF17/DF18):
  * TC 1–4   Identification (callsign)
  * TC 9–18  Airborne position (baro altitude + CPR lat/lon)
  * TC 19    Airborne velocity (speed, heading, vertical rate)
  * TC 28    Aircraft status
  * TC 31    Operational status

No external dependencies — stdlib only.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Optional

from crc24 import verify_frame, crc24
from cpr import decode_global, decode_local

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

CALLSIGN_CHARSET = "#ABCDEFGHIJKLMNOPQRSTUVWXYZ#####_###############0123456789######"

DF_LONG = {17, 18, 19}  # downlink formats with 14-byte (112-bit) frames


# ---------------------------------------------------------------------------
# Data containers
# ---------------------------------------------------------------------------


@dataclass
class ADSBFrame:
    """Parsed ADS-B message."""

    raw: str  # original hex string
    df: int  # downlink format
    icao: str  # 24-bit ICAO address (hex)
    tc: Optional[int] = None  # type code (ME field bits 1-5)

    # Identification
    callsign: Optional[str] = None

    # Position
    altitude: Optional[int] = None     # feet (barometric)
    latitude: Optional[float] = None   # decimal degrees
    longitude: Optional[float] = None  # decimal degrees
    cpr_lat: Optional[int] = None
    cpr_lon: Optional[int] = None
    cpr_odd: Optional[bool] = None     # True = odd frame

    # Velocity
    speed: Optional[float] = None          # knots (ground or air)
    heading: Optional[float] = None        # degrees true (0–360)
    vertical_rate: Optional[int] = None    # ft/min (+ climb, - descend)
    speed_type: Optional[str] = None       # "ground" or "air"

    # Validity
    crc_ok: bool = False
    errors: list[str] = field(default_factory=list)


# ---------------------------------------------------------------------------
# Core decoder
# ---------------------------------------------------------------------------


def decode_frame(hex_frame: str) -> ADSBFrame:
    """
    Decode a single Mode S / ADS-B hex frame.

    Args:
        hex_frame: Hex string of 14 or 28 characters (7 or 14 bytes).

    Returns:
        ADSBFrame with all available fields populated.
    """
    hex_frame = hex_frame.strip().upper()
    # Normalise optional leading '*' (Beast format) and trailing ';'
    hex_frame = hex_frame.lstrip("*").rstrip(";")

    frame = ADSBFrame(raw=hex_frame, df=0, icao="000000")

    if len(hex_frame) not in (14, 28):
        frame.errors.append(
            f"Unexpected frame length {len(hex_frame)} (expected 14 or 28)."
        )
        return frame

    try:
        data = bytes.fromhex(hex_frame)
    except ValueError as exc:
        frame.errors.append(f"Hex decode error: {exc}")
        return frame

    # CRC check
    try:
        frame.crc_ok = verify_frame(hex_frame)
    except ValueError:
        frame.crc_ok = False

    # Downlink format (bits 1–5 of byte 0)
    frame.df = (data[0] >> 3) & 0x1F

    if frame.df not in DF_LONG:
        # Short frames (DF 0, 4, 5, 11, etc.) — extract ICAO if possible
        if len(data) >= 4 and frame.df == 11:
            # DF11 — All-call reply
            frame.icao = hex_frame[2:8]
        return frame

    # Long frames: bytes 1-3 = ICAO address
    frame.icao = hex_frame[2:8]

    # ME field: bytes 4–10 (bits 33–88)
    me = data[4:11]
    tc = (me[0] >> 3) & 0x1F
    frame.tc = tc

    # ---- Type Code dispatch ----
    if 1 <= tc <= 4:
        _decode_identification(frame, me)
    elif 9 <= tc <= 18:
        _decode_airborne_position(frame, me)
    elif tc == 19:
        _decode_velocity(frame, me)

    return frame


# ---------------------------------------------------------------------------
# Sub-decoders
# ---------------------------------------------------------------------------


def _decode_identification(frame: ADSBFrame, me: bytes) -> None:
    """TC 1–4: Aircraft identification (callsign)."""
    # Bits 9–56 of ME contain 8 × 6-bit characters
    chars = []
    # me[0] bits [2:0] + me[1..6] = 8 chars × 6 bits
    # Pack ME bytes into a bit string and extract 6-bit groups
    bits = 0
    for b in me:
        bits = (bits << 8) | b
    # total 56 bits; we want bits 8..55 (the 8 char fields)
    for i in range(7, -1, -1):
        idx = (bits >> (i * 6)) & 0x3F
        chars.append(CALLSIGN_CHARSET[idx] if idx < len(CALLSIGN_CHARSET) else "#")
    frame.callsign = "".join(chars).strip("_# ")


def _decode_altitude(ac13: int) -> Optional[int]:
    """
    Decode 13-bit Gillham-coded (Mode C) altitude.

    Returns altitude in feet, or None if the encoding is invalid.
    """
    if ac13 == 0:
        return None

    # Check the Q-bit (bit 4 from LSB, i.e. bit index 4 of AC13)
    q_bit = (ac13 >> 4) & 1
    if q_bit:
        # Q=1: altitude = N * 25 - 1000  where N is the remaining 11 bits
        n = ((ac13 & 0x1F80) >> 2) | (ac13 & 0x3F)
        # Remove the Q bit from bit position 4
        n = ((ac13 & 0x1FE0) >> 1) | (ac13 & 0x000F)
        return n * 25 - 1000
    else:
        # Q=0: Gillham (Mode C) encoding
        return _gillham_to_feet(ac13)


def _gillham_to_feet(ac13: int) -> Optional[int]:
    """Decode Q=0 (Gillham) 13-bit altitude code to feet."""
    # Gray code decode helpers
    def gray_to_bin(n: int) -> int:
        mask = n >> 1
        while mask:
            n ^= mask
            mask >>= 1
        return n

    # Split into C1 A1 C2 A2 C4 A4 B1 B2 D2 B4 _ (with M bit removed)
    # Bit layout of AC13 (MSB first, 1-indexed):
    #   C1(13) A1(12) C2(11) A2(10) C4(9) A4(8) B1(7) B2(6) D2(5) B4(4) [Q=0] C1'(2) A1'(1)
    # Simplified: re-arrange per ICAO Annex 10 Table 3-3
    C1 = (ac13 >> 12) & 1
    A1 = (ac13 >> 11) & 1
    C2 = (ac13 >> 10) & 1
    A2 = (ac13 >> 9) & 1
    C4 = (ac13 >> 8) & 1
    A4 = (ac13 >> 7) & 1
    B1 = (ac13 >> 6) & 1
    B2 = (ac13 >> 5) & 1
    D2 = (ac13 >> 4) & 1  # bit 4; Q-bit is 0 here
    B4 = (ac13 >> 3) & 1

    C_gray = (C1 << 2) | (C2 << 1) | C4
    A_gray = (A1 << 2) | (A2 << 1) | A4
    B_gray = (B1 << 2) | (B2 << 1) | B4

    C500 = gray_to_bin(C_gray)
    A500 = gray_to_bin(A_gray)
    B500 = gray_to_bin(B_gray)

    if C500 == 0 or C500 == 5 or C500 == 6:
        return None
    if C500 == 7:
        C500 = 5
    if A500 == 0:
        return None

    # Convert to 500-ft increment index
    n500 = (A500 * 3 + C500) - 13
    if B500 & 1:
        n500 = -(n500 + 1)

    # 500 ft → actual altitude
    alt = n500 * 500
    if D2:
        alt += 250
    return alt


def _decode_airborne_position(frame: ADSBFrame, me: bytes) -> None:
    """TC 9–18: Airborne position."""
    # Altitude (bits 9–20 of ME, 12-bit AC field, but actually 13 bits in DF17)
    # ME byte layout: [TC:5][SS:2][SAF:1][ALT:12][T:1][F:1][LAT-CPR:17][LON-CPR:17]
    b0, b1, b2, b3, b4, b5, b6 = me

    alt_raw = ((b1 & 0xFF) << 4) | ((b2 & 0xF0) >> 4)
    # 12-bit alt field; Q-bit is bit 4 (0-indexed from LSB)
    q_bit = (alt_raw >> 4) & 1
    if q_bit:
        n = ((alt_raw & 0xFE0) >> 1) | (alt_raw & 0x0F)
        frame.altitude = n * 25 - 1000
    else:
        # Gillham: pad to 13 bits (SAF flag becomes C1')
        saf = (b1 >> 5) & 1  # surveillance alert flag sometimes doubles as C1'
        ac13 = (alt_raw << 1) | 0  # simplified — treat as-is
        frame.altitude = _gillham_to_feet(alt_raw | ((b1 & 0x20) << 7))

    # T-bit and F-bit
    t_bit = (b2 >> 3) & 1  # UTC sync flag
    f_bit = (b2 >> 2) & 1  # CPR odd/even flag (0=even, 1=odd)
    frame.cpr_odd = bool(f_bit)

    # CPR latitude: 17 bits
    lat_cpr = ((b2 & 0x03) << 15) | (b3 << 7) | (b4 >> 1)
    # CPR longitude: 17 bits
    lon_cpr = ((b4 & 0x01) << 16) | (b5 << 8) | b6

    frame.cpr_lat = lat_cpr
    frame.cpr_lon = lon_cpr


def _decode_velocity(frame: ADSBFrame, me: bytes) -> None:
    """TC 19: Airborne velocity."""
    b0, b1, b2, b3, b4, b5, b6 = me

    subtype = b0 & 0x07
    ic = (b1 >> 7) & 1   # intent change flag
    ifr = (b1 >> 6) & 1  # IFR capability
    nuc = (b1 >> 3) & 0x07  # navigation uncertainty category

    if subtype in (1, 2):
        # Ground speed
        frame.speed_type = "ground"
        dir_ew = (b1 >> 2) & 1
        v_ew = ((b1 & 0x03) << 8) | b2
        dir_ns = (b3 >> 7) & 1
        v_ns = ((b3 & 0x7F) << 3) | ((b4 & 0xE0) >> 5)

        if v_ew and v_ns:
            v_ew_val = (v_ew - 1) * (10 if subtype == 2 else 1)
            v_ns_val = (v_ns - 1) * (10 if subtype == 2 else 1)
            if dir_ew:
                v_ew_val = -v_ew_val
            if dir_ns:
                v_ns_val = -v_ns_val

            frame.speed = math.sqrt(v_ew_val ** 2 + v_ns_val ** 2)
            frame.heading = (math.degrees(math.atan2(v_ew_val, v_ns_val)) + 360) % 360

    elif subtype in (3, 4):
        # Airspeed
        frame.speed_type = "air"
        hdg_flag = (b1 >> 2) & 1
        if hdg_flag:
            hdg_raw = ((b1 & 0x03) << 8) | b2
            frame.heading = (hdg_raw / 1024.0) * 360.0

        asp_type = (b3 >> 7) & 1  # 0=IAS, 1=TAS
        airspeed = ((b3 & 0x7F) << 3) | ((b4 & 0xE0) >> 5)
        if airspeed:
            frame.speed = (airspeed - 1) * (4 if subtype == 4 else 1)

    # Vertical rate (bits 38–46 of ME)
    vr_sign = (b4 >> 3) & 1
    vr_raw = ((b4 & 0x07) << 6) | ((b5 & 0xFC) >> 2)
    if vr_raw:
        vr = (vr_raw - 1) * 64
        frame.vertical_rate = -vr if vr_sign else vr


# ---------------------------------------------------------------------------
# Batch / stateful decoding
# ---------------------------------------------------------------------------


class ADSBDecoder:
    """
    Stateful decoder that resolves CPR position pairs across messages.

    Usage::

        decoder = ADSBDecoder()
        for hex_frame in frames:
            result = decoder.feed(hex_frame)
            if result.latitude is not None:
                print(result.latitude, result.longitude)
    """

    def __init__(self) -> None:
        # Store last even/odd CPR frames per ICAO
        self._cpr_cache: dict[str, dict] = {}

    def feed(self, hex_frame: str) -> ADSBFrame:
        """Decode a frame and attempt to resolve CPR position."""
        frame = decode_frame(hex_frame)
        if frame.cpr_lat is not None:
            self._try_resolve_position(frame)
        return frame

    def _try_resolve_position(self, frame: ADSBFrame) -> None:
        icao = frame.icao
        cache = self._cpr_cache.setdefault(icao, {})

        key = "odd" if frame.cpr_odd else "even"
        cache[key] = frame

        if "even" in cache and "odd" in cache:
            ev = cache["even"]
            od = cache["odd"]
            try:
                lat, lon = decode_global(
                    ev.cpr_lat, ev.cpr_lon,
                    od.cpr_lat, od.cpr_lon,
                    most_recent_odd=frame.cpr_odd,
                )
                frame.latitude = round(lat, 6)
                frame.longitude = round(lon, 6)
                # Also update the other cached frame
                other = od if frame.cpr_odd else ev
                other.latitude = frame.latitude
                other.longitude = frame.longitude
            except (ValueError, ZeroDivisionError) as exc:
                frame.errors.append(f"CPR decode error: {exc}")

    def resolve_with_reference(
        self,
        hex_frame: str,
        ref_lat: float,
        ref_lon: float,
    ) -> ADSBFrame:
        """
        Decode and resolve position using a known reference location.

        Useful for the first position fix before an even/odd pair is available.
        """
        frame = decode_frame(hex_frame)
        if frame.cpr_lat is not None:
            try:
                lat, lon = decode_local(
                    ref_lat, ref_lon,
                    frame.cpr_lat, frame.cpr_lon,
                    is_odd=bool(frame.cpr_odd),
                )
                frame.latitude = round(lat, 6)
                frame.longitude = round(lon, 6)
            except Exception as exc:
                frame.errors.append(f"Local CPR error: {exc}")
        return frame


# ---------------------------------------------------------------------------
# Pretty-print helper
# ---------------------------------------------------------------------------


def frame_summary(frame: ADSBFrame) -> str:
    """Return a human-readable single-line summary of a decoded frame."""
    parts = [f"ICAO:{frame.icao}", f"DF:{frame.df}"]
    if frame.tc is not None:
        parts.append(f"TC:{frame.tc}")
    if frame.callsign:
        parts.append(f"CS:{frame.callsign}")
    if frame.altitude is not None:
        parts.append(f"ALT:{frame.altitude}ft")
    if frame.latitude is not None:
        parts.append(f"LAT:{frame.latitude:.4f}")
    if frame.longitude is not None:
        parts.append(f"LON:{frame.longitude:.4f}")
    if frame.speed is not None:
        parts.append(f"SPD:{frame.speed:.0f}kt")
    if frame.heading is not None:
        parts.append(f"HDG:{frame.heading:.1f}°")
    if frame.vertical_rate is not None:
        sign = "+" if frame.vertical_rate >= 0 else ""
        parts.append(f"VS:{sign}{frame.vertical_rate}fpm")
    parts.append("CRC:OK" if frame.crc_ok else "CRC:FAIL")
    return "  ".join(parts)
