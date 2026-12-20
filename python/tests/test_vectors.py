"""Every test vector gives exactly the expected result."""

import json
import re

import pytest

import soarr_beacon
from conftest import ROOT, TEST_KEY, VECTORS, frames

FIRST_COUNTER = 42  # counter of valid/001; the replayed frames come after it


@pytest.mark.parametrize("frame", frames("valid"))
def test_valid_frame_decodes_to_its_json(frame, request):
    name = request.node.callspec.id.split("/")[1]
    expected = json.loads(
        (VECTORS / "valid" / f"{name}.json").read_text(encoding="utf-8")
    )
    assert soarr_beacon.decode(frame).to_dict() == expected


@pytest.mark.parametrize("frame", frames("valid"))
def test_valid_frame_is_authentic(frame):
    result = soarr_beacon.verify(frame, TEST_KEY)
    assert result.mac_ok and result.replay is None


@pytest.mark.parametrize("frame", frames("tampered"))
def test_tampered_frame_fails_the_mac(frame):
    assert not soarr_beacon.verify(frame, TEST_KEY).mac_ok


def test_tampered_frames_with_and_without_fecf():
    fecf = [soarr_beacon.decode(frame).fecf_ok for (frame,), *_ in frames("tampered")]
    assert fecf == [False, True, True]


@pytest.mark.parametrize("frame", frames("replayed"))
def test_replayed_frame_is_authentic_but_a_replay(frame):
    result = soarr_beacon.verify(frame, TEST_KEY, last_counter=FIRST_COUNTER)
    assert result.mac_ok and result.replay and not result.ok


def test_every_beacon_type_has_a_vector():
    types = {soarr_beacon.decode(frame).beacon_type for (frame,), *_ in frames("valid")}
    assert types == {"safe", "com", "eps", "adcs", "ampay", "cdh"}


def test_spec_example_is_the_first_vector():
    spec = (ROOT / "spec" / "frame-format.md").read_text(encoding="utf-8")
    block = re.search(r"```\n(.*?)```", spec[spec.index("## Example") :], re.S)[1]
    assert bytes.fromhex(block) == frames("valid")[0].values[0]
