"""
crc24.py — CRC-24 checksum for Mode S ADS-B messages.

The Mode S standard uses a 24-bit CRC with generator polynomial:
    x^24 + x^23 + x^10 + x^3 + 1  →  0xFFF409
"""

GENERATOR = 0xFFF409


def crc24(data: bytes) -> int:
    """
    Compute the CRC-24 checksum over *data*.

    Args:
        data: Raw bytes (without the 3-byte CRC suffix).

    Returns:
        24-bit integer checksum.
    """
    crc = 0
    for byte in data:
        crc ^= byte << 16
        for _ in range(8):
            crc <<= 1
            if crc & 0x1000000:
                crc ^= GENERATOR
    return crc & 0xFFFFFF


def verify_frame(hex_frame: str) -> bool:
    """
    Verify the CRC-24 of a Mode S hex frame.

    The last 3 bytes of the frame are the expected checksum.
    Returns True if the checksum is valid.

    Args:
        hex_frame: Hex string, 14 chars (7-byte short) or 28 chars (14-byte long).

    Raises:
        ValueError: If the hex string length is not valid.
    """
    hex_frame = hex_frame.strip().upper()
    n = len(hex_frame)
    if n not in (14, 28):
        raise ValueError(
            f"Invalid frame length {n} hex chars — expected 14 or 28."
        )
    data = bytes.fromhex(hex_frame)
    payload = data[:-3]
    expected = int.from_bytes(data[-3:], "big")
    return crc24(payload) == expected


def frame_crc(hex_frame: str) -> str:
    """Return the computed CRC of a frame (last 3 bytes ignored) as a hex string."""
    data = bytes.fromhex(hex_frame.strip())
    return format(crc24(data[:-3]), "06X")
