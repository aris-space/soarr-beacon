"""Decode and verify beacon frames of the SOARR CubeSat.

The frame format is described in spec/frame-format.md of the soarr-beacon
repository.
"""

from .decode import Beacon, DecodeError, decode
from .verify import VerifyResult, verify

__all__ = ["Beacon", "DecodeError", "VerifyResult", "decode", "verify"]
