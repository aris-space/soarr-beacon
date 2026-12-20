"""KISS framing as gr-satellites writes it (--kiss_server, --kiss_out).

gr-satellites sends each frame as a KISS data frame (control byte 00),
preceded by a timestamp frame (control byte 09: milliseconds since the Unix
epoch, big-endian, 8 bytes).
"""

from datetime import datetime, timezone

FEND, FESC, TFEND, TFESC = 0xC0, 0xDB, 0xDC, 0xDD
DATA, TIMESTAMP = 0x00, 0x09


def unescape(data: bytes) -> bytes:
    out, escaped = bytearray(), False
    for byte in data:
        if escaped:
            out.append({TFEND: FEND, TFESC: FESC}.get(byte, byte))
            escaped = False
        elif byte == FESC:
            escaped = True
        else:
            out.append(byte)
    return bytes(out)


class KissReader:
    """Turns a KISS byte stream into (timestamp, frame) pairs."""

    def __init__(self):
        self._buffer = bytearray()
        self._timestamp = None

    def feed(self, data: bytes):
        """Yield (timestamp or None, frame) for every complete data frame."""
        self._buffer += data
        while FEND in self._buffer:
            end = self._buffer.index(FEND)
            chunk = unescape(bytes(self._buffer[:end]))
            del self._buffer[: end + 1]
            if not chunk:
                continue
            control, body = chunk[0], chunk[1:]
            if control == TIMESTAMP and len(body) == 8:
                ms = int.from_bytes(body, "big")
                self._timestamp = datetime.fromtimestamp(ms / 1000, timezone.utc)
            elif control == DATA:
                yield self._timestamp, body
                self._timestamp = None


def frames(data: bytes):
    """(timestamp or None, frame) for every data frame in a KISS file."""
    yield from KissReader().feed(data + bytes([FEND]))
