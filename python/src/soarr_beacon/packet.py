"""Encapsulation packet (CCSDS 133.1-B-3) and CSP v1 header."""

from dataclasses import asdict, dataclass

CSP_HEADER = 4
PACKET_VERSION = 0b111
PROTOCOL_ID_IDLE = 0b000
PROTOCOL_ID_DATA = 0b111  # mission-specific data
LENGTH_FIELD = {0b01: 1, 0b10: 2, 0b11: 4}  # length of length -> bytes


class PacketError(ValueError):
    """The data field holds no valid beacon packet."""


@dataclass(frozen=True)
class Csp:
    """CSP version 1 header. The beacon's values are placeholders (TBD)."""

    priority: int = 2
    source: int = 1
    destination: int = 10
    destination_port: int = 40
    source_port: int = 40
    flags: int = 0

    def pack(self) -> bytes:
        value = (
            self.priority << 30
            | self.source << 25
            | self.destination << 20
            | self.destination_port << 14
            | self.source_port << 8
            | self.flags
        )
        return value.to_bytes(CSP_HEADER, "big")

    @classmethod
    def unpack(cls, header: bytes) -> "Csp":
        value = int.from_bytes(header[:CSP_HEADER], "big")
        return cls(
            priority=value >> 30,
            source=value >> 25 & 0x1F,
            destination=value >> 20 & 0x1F,
            destination_port=value >> 14 & 0x3F,
            source_port=value >> 8 & 0x3F,
            flags=value & 0xFF,
        )

    def to_dict(self) -> dict:
        return asdict(self)


def header_length(data_length: int) -> int:
    """The smallest encapsulation header for this much data."""
    return 2 if data_length + 2 <= 0xFF else 4


def encapsulate(data: bytes) -> bytes:
    """Put data into an encapsulation packet with the smallest header."""
    size = header_length(len(data))
    length = size + len(data)
    if size == 2:
        return (
            bytes([PACKET_VERSION << 5 | PROTOCOL_ID_DATA << 2 | 0b01, length]) + data
        )
    first = PACKET_VERSION << 5 | PROTOCOL_ID_DATA << 2 | 0b10
    return bytes([first, 0]) + length.to_bytes(2, "big") + data


def unpack(data_field: bytes) -> tuple[int, bytes]:
    """The header length and the content of the packet at the start.

    Raises:
        PacketError: no data packet starts there, or it doesn't fit.
    """
    if not data_field:
        raise PacketError("the data field is empty")
    first = data_field[0]
    version, protocol, lol = first >> 5, first >> 2 & 0b111, first & 0b11
    if version != PACKET_VERSION:
        raise PacketError(f"packet version {version}, expected 7 (encapsulation)")
    if protocol == PROTOCOL_ID_IDLE or lol == 0:
        raise PacketError("the frame holds only idle data")
    width = LENGTH_FIELD[lol]
    size = 2 + width if lol >= 0b10 else 1 + width
    if lol == 0b11:
        size += 2  # CCSDS defined field
    if len(data_field) < size:
        raise PacketError("the packet header is cut off")
    length = int.from_bytes(data_field[size - width : size], "big")
    if length < size + CSP_HEADER or length > len(data_field):
        raise PacketError(
            f"packet length {length} doesn't fit "
            f"a data field of {len(data_field)} bytes"
        )
    return size, data_field[size:length]
