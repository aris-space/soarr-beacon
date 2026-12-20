# /// script
# requires-python = ">=3.10"
# dependencies = ["grpcio-tools==1.86.1"]
# ///
"""Writes the compiled schema that the Python package reads.

The package builds its message classes from this descriptor at runtime, so it
works with any recent protobuf version and keeps the comments of beacon.proto.
Run it with `uv run tools/gen_descriptor.py` after changing the schema.
"""

from pathlib import Path

from budget import compile_schema

OUTPUT = (
    Path(__file__).resolve().parents[1] / "python/src/soarr_beacon/_gen/beacon.binpb"
)


def main():
    files = compile_schema()
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_bytes(files.SerializeToString(deterministic=True))


if __name__ == "__main__":
    main()
