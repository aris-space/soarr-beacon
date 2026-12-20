"""Decode a beacon frame, without checking its authentication."""

from dataclasses import asdict, dataclass

from .frame import (
    BEACON_SPI,
    BEACON_VCID,
    FRAME_LENGTHS,
    TRAILER,
    FrameError,
    FrameHeaders,
    fecf_ok,
    parse_headers,
)
from .packet import CSP_HEADER, Csp, PacketError, unpack
from .payload import PayloadError, beacon_type, parse


class DecodeError(ValueError):
    """The bytes are not a beacon frame that can be decoded."""


@dataclass(frozen=True)
class Beacon:
    """A decoded beacon frame. Nothing here is authenticated: see verify()."""

    frame_length: int
    fecf_ok: bool
    headers: FrameHeaders
    packet_header_length: int
    csp: Csp
    beacon_type: str  # safe, com, eps, adcs, ampay, cdh or unknown
    payload: dict  # {block: {field: value}}, see spec/fields.md
    warnings: tuple[str, ...]

    @property
    def mode(self):
        """The system mode in the beacon, such as "SAFE"."""
        return self.payload.get("sys", {}).get("mode")

    def to_dict(self) -> dict:
        """The decoded frame as plain data, for JSON."""
        headers = asdict(self.headers)
        del headers["data_start"]
        return {
            "frame_length": self.frame_length,
            "fecf_ok": self.fecf_ok,
            "headers": headers,
            "packet_header_length": self.packet_header_length,
            "csp": self.csp.to_dict(),
            "beacon_type": self.beacon_type,
            "mode": self.mode,
            "payload": self.payload,
            "warnings": list(self.warnings),
        }


def _warnings(frame: bytes, headers: FrameHeaders, ok: bool) -> list[str]:
    found = []
    if not ok:
        found.append("FECF wrong: the frame has errors")
    if len(frame) not in FRAME_LENGTHS:
        found.append(f"frame of {len(frame)} bytes, expected 223 or 446")
    if headers.vcid != BEACON_VCID:
        found.append(f"virtual channel {headers.vcid}, the beacon uses {BEACON_VCID}")
    if headers.spi != BEACON_SPI:
        found.append(f"SPI {headers.spi}, the beacon uses {BEACON_SPI}")
    return found


def decode(frame: bytes) -> Beacon:
    """Decode a frame as gr-satellites outputs it.

    The frame is decoded even if its FECF is wrong; fecf_ok and warnings say
    so.

    Raises:
        DecodeError: the bytes are not a beacon frame.
    """
    frame = bytes(frame)
    try:
        headers = parse_headers(frame)
        data_field = frame[headers.data_start : len(frame) - TRAILER]
        header_length, content = unpack(data_field)
        if headers.first_header_pointer != 0:
            raise DecodeError(
                f"first header pointer {headers.first_header_pointer}: "
                "the frame does not start with a packet"
            )
        payload = parse(content[CSP_HEADER:])
    except (FrameError, PacketError, PayloadError) as exc:
        raise DecodeError(str(exc)) from None
    ok = fecf_ok(frame)
    return Beacon(
        frame_length=len(frame),
        fecf_ok=ok,
        headers=headers,
        packet_header_length=header_length,
        csp=Csp.unpack(content),
        beacon_type=beacon_type(payload),
        payload=payload,
        warnings=tuple(_warnings(frame, headers, ok)),
    )
