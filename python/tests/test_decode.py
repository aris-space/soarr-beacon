"""Decoding never fails in an unexpected way, whatever the input."""

import contextlib
import random

import pytest

from conftest import TEST_KEY, frames
from soarr_beacon import DecodeError, decode, verify
from soarr_beacon.encode import encode

SAFE_FRAME = frames("valid")[0].values[0]


@pytest.mark.parametrize(
    "frame, reason",
    [
        (b"", "too short"),
        (SAFE_FRAME[:30], "too short"),
        (bytes([0x55]) + SAFE_FRAME[1:], "version"),  # TM frame version 1
        (SAFE_FRAME[:4] + b"\x18\x00" + SAFE_FRAME[6:], "no secondary header"),
        (SAFE_FRAME[:20] + b"\xe0" * 185 + SAFE_FRAME[205:], "idle"),
        (SAFE_FRAME[:20] + b"\x1f" + SAFE_FRAME[21:], "packet version"),
    ],
)
def test_broken_frames_raise_decode_error(frame, reason):
    with pytest.raises(DecodeError, match=reason):
        decode(frame)


def test_random_bytes_raise_only_decode_error():
    rng = random.Random(1)
    for _ in range(2000):
        frame = rng.randbytes(rng.choice([0, 10, 50, 223, 446]))
        with contextlib.suppress(DecodeError):
            decode(frame)


def test_damaged_frames_raise_only_decode_error():
    rng = random.Random(2)
    for _ in range(2000):
        frame = bytearray(SAFE_FRAME)
        for _ in range(rng.randint(1, 5)):
            frame[rng.randrange(len(frame))] = rng.randrange(256)
        try:
            beacon = decode(bytes(frame))
        except DecodeError:
            continue
        assert beacon.fecf_ok or beacon.warnings


def test_wrong_fecf_is_reported_not_rejected():
    beacon = decode(SAFE_FRAME[:-1] + bytes([SAFE_FRAME[-1] ^ 1]))
    assert not beacon.fecf_ok and "FECF" in beacon.warnings[0]
    assert beacon.beacon_type == "safe"


def test_long_beacon_gets_the_4_byte_packet_header():
    payload = {"sys": {}, "ampay": {}, "ampay_ext": {"fault_err": [-30000] * 100}}
    frame = encode(payload, key=TEST_KEY, counter=1)
    beacon = decode(frame)
    assert beacon.packet_header_length == 4
    assert beacon.payload["ampay_ext"]["fault_err"] == [-30000] * 100
    assert verify(frame, TEST_KEY).mac_ok


def test_unexpected_channel_is_a_warning():
    frame = encode({"sys": {}, "cdh_ext": {}}, key=TEST_KEY, counter=1, vcid=2, spi=3)
    assert decode(frame).warnings == (
        "virtual channel 2, the beacon uses 1",
        "SPI 3, the beacon uses 1",
    )


@pytest.mark.parametrize(
    "blocks, expected",
    [
        (["sys", "com", "eps", "adcs", "ampay"], "safe"),
        (["sys", "com", "com_ext"], "com"),
        (["sys", "cdh_ext"], "cdh"),
        (["sys", "com"], "unknown"),
        (["sys", "com", "eps_ext"], "unknown"),
    ],
)
def test_beacon_type_follows_the_blocks(blocks, expected):
    frame = encode(
        {block: {} for block in blocks}, key=TEST_KEY, counter=1, frame_length=446
    )
    assert decode(frame).beacon_type == expected
