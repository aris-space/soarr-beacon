"""Build beacon frames. For test vectors and tests: the satellite builds its own."""

from .frame import BEACON_SPI, BEACON_VCID, CALLSIGN, build, crc16
from .packet import Csp, encapsulate
from .payload import beacon_type, serialize
from .verify import compute_mac

TEST_SCID = 0x155  # a test value, not SOARR's spacecraft ID
FRAME_LENGTH = {"safe": 223}  # every nominal beacon: 446


def encode(
    payload: dict,
    *,
    key: bytes,
    counter: int,
    mc_count: int = 0,
    vc_count: int = 0,
    scid: int = TEST_SCID,
    vcid: int = BEACON_VCID,
    spi: int = BEACON_SPI,
    callsign: str = CALLSIGN,
    csp: Csp | None = None,
    frame_length: int | None = None,
) -> bytes:
    """A complete beacon frame for {block: {field: value}}.

    Args:
        payload: the blocks and their fields; enum values as names or numbers.
        key: the 32-byte authentication key. There is no default.
        counter: the anti-replay counter.
        csp: the CSP header; by default the placeholder values.
        frame_length: 223 or 446 bytes; by default the length of the beacon
            type the blocks make.
    """
    if frame_length is None:
        frame_length = FRAME_LENGTH.get(beacon_type(payload), 446)
    data = encapsulate((csp or Csp()).pack() + serialize(payload))
    frame = build(
        data,
        frame_length=frame_length,
        scid=scid,
        vcid=vcid,
        mc_count=mc_count,
        vc_count=vc_count,
        spi=spi,
        counter=counter,
        callsign=callsign,
    )
    frame += compute_mac(frame, key)
    return frame + crc16(frame).to_bytes(2, "big")
