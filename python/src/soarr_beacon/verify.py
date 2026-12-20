"""SDLS authentication of a beacon frame: AES-256-CMAC and anti-replay counter."""

from dataclasses import dataclass

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.ciphers.algorithms import AES
from cryptography.hazmat.primitives.cmac import CMAC

from .frame import MAC, TRAILER, parse_headers

KEY_BYTES = 32


@dataclass(frozen=True)
class VerifyResult:
    mac_ok: bool  # the frame was sent by someone with the key
    counter: int  # the anti-replay counter of the frame
    replay: bool | None  # counter not above last_counter; None without one

    @property
    def ok(self) -> bool:
        """Authentic and not a replay."""
        return self.mac_ok and not self.replay


def _authenticated_part(frame_without_mac: bytes) -> bytes:
    # The master channel frame count (byte 2) is left out: CCSDS 355.0-B-2 4.2.2.6.2.
    return frame_without_mac[:2] + b"\x00" + frame_without_mac[3:]


def _check_key(key: bytes) -> None:
    if not isinstance(key, bytes) or len(key) != KEY_BYTES:
        raise ValueError(f"the key must be {KEY_BYTES} bytes")


def compute_mac(frame_without_mac: bytes, key: bytes) -> bytes:
    """The MAC of a frame up to, not including, the MAC."""
    _check_key(key)
    cmac = CMAC(AES(key))
    cmac.update(_authenticated_part(frame_without_mac))
    return cmac.finalize()


def verify(frame: bytes, key: bytes, last_counter: int | None = None) -> VerifyResult:
    """Check a frame's MAC and anti-replay counter.

    Args:
        frame: the whole frame, MAC and FECF included.
        key: the 32-byte authentication key. There is no default.
        last_counter: the highest counter accepted so far. A frame whose
            counter is not above it is a replay, or a copy of a frame
            already received.

    Raises:
        FrameError: the frame is not a beacon frame.
        ValueError: the key is not 32 bytes.
    """
    _check_key(key)
    headers = parse_headers(frame)
    end = len(frame) - TRAILER
    cmac = CMAC(AES(key))
    cmac.update(_authenticated_part(frame[:end]))
    try:
        cmac.verify(frame[end : end + MAC])
        mac_ok = True
    except InvalidSignature:
        mac_ok = False
    replay = None if last_counter is None else headers.counter <= last_counter
    return VerifyResult(mac_ok=mac_ok, counter=headers.counter, replay=replay)
