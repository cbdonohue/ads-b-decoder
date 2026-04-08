# ads-b-decoder

**Pure Python ADS-B Mode S decoder — zero external dependencies.**

Decode raw ADS-B hex frames straight from an SDR or log file. Handles ICAO address extraction, callsign parsing, altitude decoding, CPR lat/lon position resolution, speed, heading, and vertical rate.

---

## Features

| Feature | Detail |
|---|---|
| CRC-24 validation | Full Mode S CRC-24 checksum (generator 0xFFF409) |
| Callsign | TC 1–4 identification with 6-bit charset decoding |
| Altitude | Q-bit and Gillham (Mode C) decoding; -2000 to 60000 ft |
| Position | CPR global (even+odd pair) and local (single + reference) decode |
| Velocity | Ground speed (subtype 1/2) and airspeed (subtype 3/4) |
| Heading | True heading from velocity frames |
| Vertical rate | Climb/descent rate in ft/min |
| CLI | stdin / file / simulate modes; plain text or JSON output |
| Tests | pytest suite covering all major decode paths |

---

## Installation

No dependencies beyond Python 3.10+.

```bash
git clone https://github.com/cbdonohue/ads-b-decoder.git
cd ads-b-decoder
python -m pytest tests/          # run tests
python cli.py --simulate         # decode sample frames
```

---

## Usage

### Decode from stdin

```bash
echo "8D4840D6202CC371C32CE0576098" | python cli.py
```

### Decode from a file

```bash
python cli.py --file tests/fixtures/sample_frames.txt
```

### Simulate with built-in samples

```bash
python cli.py --simulate
python cli.py --simulate --json
python cli.py --simulate --verbose
```

### Example output

```
ICAO:4840D6  DF:17  TC:1  CS:BAW123  CRC:OK
ICAO:4840D6  DF:17  TC:9  ALT:35000ft  CRC:OK
ICAO:485020  DF:17  TC:19  SPD:430kt  HDG:247.3°  VS:+64fpm  CRC:OK
```

---

## API

### `decode_frame(hex_frame) → ADSBFrame`

Decode a single hex frame. Stateless — does not resolve CPR pairs.

```python
from ads_b_decoder import decode_frame

frame = decode_frame("8D4840D6202CC371C32CE0576098")
print(frame.icao)      # '4840D6'
print(frame.callsign)  # 'BAW123'
print(frame.crc_ok)    # True
```

### `ADSBDecoder.feed(hex_frame) → ADSBFrame`

Stateful decoder that accumulates CPR even/odd pairs per ICAO address and resolves lat/lon automatically.

```python
from ads_b_decoder import ADSBDecoder

decoder = ADSBDecoder()

for raw_hex in stream_of_frames:
    frame = decoder.feed(raw_hex)
    if frame.latitude is not None:
        print(f"{frame.icao}: {frame.latitude:.4f}, {frame.longitude:.4f}")
```

### `ADSBDecoder.resolve_with_reference(hex_frame, ref_lat, ref_lon) → ADSBFrame`

Single-frame position decode using a known reference location (e.g., your receiver's coordinates).

```python
frame = decoder.resolve_with_reference(
    "8D4840D658B985F093C509702AFA",
    ref_lat=40.6413, ref_lon=-73.7781,
)
print(frame.latitude, frame.longitude)
```

### `crc24.verify_frame(hex_frame) → bool`

Validate the CRC-24 checksum of any Mode S frame.

```python
from crc24 import verify_frame
print(verify_frame("8D4840D6202CC371C32CE0576098"))  # True
```

### CPR decoding

```python
from cpr import decode_global, decode_local

# Global decode (even + odd pair required):
lat, lon = decode_global(
    even_lat_cpr=92095, even_lon_cpr=39846,
    odd_lat_cpr=88385,  odd_lon_cpr=125818,
    most_recent_odd=True,
)

# Local decode (single frame + reference):
lat, lon = decode_local(
    ref_lat=51.477, ref_lon=-0.461,
    lat_cpr=92095, lon_cpr=39846,
    is_odd=False,
)
```

---

## Module Structure

```
ads-b-decoder/
├── ads_b_decoder.py          # Main decoder (ADSBFrame, decode_frame, ADSBDecoder)
├── cpr.py                    # CPR lat/lon decoding (global + local)
├── crc24.py                  # CRC-24 checksum computation and verification
├── cli.py                    # Command-line interface
├── tests/
│   ├── fixtures/
│   │   └── sample_frames.txt # 28+ real ADS-B frames for testing
│   ├── test_crc24.py
│   ├── test_callsign.py
│   ├── test_altitude.py
│   ├── test_cpr.py
│   └── test_decoder.py
└── README.md
```

---

## ADS-B Frame Format

```
DF17 (112-bit, 14 bytes):
┌─────┬───────────┬─────────────────┬──────────┐
│ DF  │  CA (3b)  │  ICAO (24b)     │  ME (56b)│  PI/CRC (24b)
│ 17  │           │  hex address    │  payload │
└─────┴───────────┴─────────────────┴──────────┘

ME field type codes:
  TC 1-4   → Aircraft identification (callsign)
  TC 9-18  → Airborne position (altitude + CPR lat/lon)
  TC 19    → Airborne velocity (speed, heading, VS)
  TC 28    → Aircraft status
  TC 31    → Operational status
```

---

## References

- [ICAO Annex 10, Volume IV](https://www.icao.int/): Mode S specification
- [The 1090MHz Riddle](https://mode-s.org/decode/) — Junzi Sun (open-access ADS-B book)
- RTCA DO-260B: Minimum Operational Performance Standards for ADS-B

---

## License

MIT
