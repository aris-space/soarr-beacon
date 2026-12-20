from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
VECTORS = ROOT / "test-vectors"
TEST_KEY = bytes.fromhex("FFEEDDCCBBAA99887766554433221100" * 2)


def frames(folder):
    """(name, frame) of every vector in a folder."""
    return [
        pytest.param(
            bytes.fromhex(path.read_text().strip()), id=f"{folder}/{path.stem}"
        )
        for path in sorted((VECTORS / folder).glob("*.hex"))
    ]
