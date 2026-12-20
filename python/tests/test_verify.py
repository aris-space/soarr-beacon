import inspect

import pytest

from conftest import TEST_KEY, frames
from soarr_beacon import verify

SAFE_FRAME = frames("valid")[0].values[0]


def test_key_has_no_default():
    assert (
        inspect.signature(verify).parameters["key"].default is inspect.Parameter.empty
    )


def test_wrong_key_fails():
    assert not verify(SAFE_FRAME, bytes(32)).mac_ok


@pytest.mark.parametrize("key", [b"", bytes(16), "00" * 32])
def test_key_must_be_32_bytes(key):
    with pytest.raises(ValueError, match="32 bytes"):
        verify(SAFE_FRAME, key)


@pytest.mark.parametrize(
    "last, replay", [(None, None), (41, False), (42, True), (43, True)]
)
def test_counter_against_the_last_one(last, replay):
    result = verify(SAFE_FRAME, TEST_KEY, last_counter=last)
    assert result.counter == 42 and result.replay is replay
