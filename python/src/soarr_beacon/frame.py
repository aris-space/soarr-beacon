"""TM transfer frame with SDLS: headers, security header, MAC and FECF."""

from dataclasses import dataclass

PRIMARY_HEADER = 6
SECURITY_HEADER = 6  # SPI 2 + anti-replay counter 4
MAC = 16
FECF = 2
TRAILER = MAC + FECF

BEACON_VCID = 1
BEACON_SPI = 1
CALLSIGN = "HB9HSLU"
FRAME_LENGTHS = {223: "safe", 446: "nominal"}


class FrameError(ValueError):
    """The bytes are not a beacon frame."""


@dataclass(frozen=True)
class FrameHeaders:
    """What the TM and SDLS headers of a frame say. Not authenticated."""

    scid: int
    vcid: int
    mc_count: int
    vc_count: int
    first_header_pointer: int
    callsign: str
    spi: int
    counter: int
    data_start: int  # offset of the data field, after the security header


def crc16(data: bytes) -> int:
    """CRC-16/CCITT-FALSE: polynomial 0x1021, start 0xFFFF, no reflection."""
    crc = 0xFFFF
    for byte in data:
        crc ^= byte << 8
        for _ in range(8):
            crc = ((crc << 1) ^ 0x1021) if crc & 0x8000 else crc << 1
            crc &= 0xFFFF
    return crc


def fecf_ok(frame: bytes) -> bool:
    """Whether the last two bytes are the CRC of the rest of the frame."""
    return crc16(frame[:-FECF]) == int.from_bytes(frame[-FECF:], "big")


def parse_headers(frame: bytes) -> FrameHeaders:
    """Read the primary, secondary and security header.

    Raises:
        FrameError: the frame is too short, is not a TM frame, or has no
            secondary header.
    """
    if len(frame) < PRIMARY_HEADER + 1:
        raise FrameError(f"{len(frame)} bytes are too short for a TM frame")
    first = int.from_bytes(frame[0:2], "big")
    status = int.from_bytes(frame[4:6], "big")
    if first >> 14 != 0:
        raise FrameError(f"TM frame version {first >> 14}, expected 0")
    if first & 1:
        raise FrameError("the frame has an operational control field")
    if not status >> 15:
        raise FrameError("the frame has no secondary header, so no callsign")
    secondary = (frame[PRIMARY_HEADER] & 0x3F) + 1
    data_start = PRIMARY_HEADER + secondary + SECURITY_HEADER
    if len(frame) < data_start + TRAILER:
        raise FrameError(f"{len(frame)} bytes are too short for a beacon frame")
    callsign = frame[PRIMARY_HEADER + 1 : PRIMARY_HEADER + secondary]
    security = frame[PRIMARY_HEADER + secondary : data_start]
    return FrameHeaders(
        scid=first >> 4 & 0x3FF,
        vcid=first >> 1 & 0x7,
        mc_count=frame[2],
        vc_count=frame[3],
        first_header_pointer=status & 0x7FF,
        callsign=callsign.decode("ascii", errors="replace"),
        spi=int.from_bytes(security[:2], "big"),
        counter=int.from_bytes(security[2:], "big"),
        data_start=data_start,
    )


def build(
    data: bytes,
    *,
    frame_length: int,
    scid: int,
    vcid: int,
    mc_count: int,
    vc_count: int,
    spi: int,
    counter: int,
    callsign: str = CALLSIGN,
) -> bytes:
    """A frame without MAC and FECF: headers, data, then idle fill (E0)."""
    header = (scid << 4 | vcid << 1).to_bytes(2, "big")
    header += bytes([mc_count, vc_count]) + (1 << 15 | 3 << 11).to_bytes(2, "big")
    sign = callsign.encode("ascii")
    header += bytes([len(sign)]) + sign
    header += spi.to_bytes(2, "big") + counter.to_bytes(4, "big")
    fill = frame_length - TRAILER - len(header) - len(data)
    if fill < 0:
        raise FrameError(f"the data is {-fill} bytes too long for the frame")
    return header + data + b"\xe0" * fill
