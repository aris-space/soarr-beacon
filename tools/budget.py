# /// script
# requires-python = ">=3.10"
# dependencies = ["grpcio-tools==1.86.1"]
# ///
"""Worst-case size of every beacon vs the room in its frame.

Compiles beacon.proto, fills every field with its largest encoding within the
limits of beacon.options (nanopb max_count / int_size) and serializes it.
Exits 1 if a beacon does not fit, 2 if the size cannot be computed.

Run it with `uv run tools/budget.py`.
"""

import sys
import tempfile
from pathlib import Path

from google.protobuf import descriptor_pb2, descriptor_pool, message_factory
from google.protobuf.descriptor import FieldDescriptor as Field
from grpc_tools import protoc

PROTO_ROOT = Path(__file__).resolve().parents[1] / "proto"
PROTO = "soarr/beacon/v1/beacon.proto"
PACKAGE = "soarr.beacon.v1"

# Room for the encapsulation packet: frame - TM headers 6 + 8 - SDLS header 6
# - MAC 16 - FECF 2. The packet holds its header, the CSP header and the
# protobuf message.
PACKET_ROOM = {"safe": 223 - 38, "nominal": 446 - 38}
CSP_HEADER = 4

# Beacon -> frame and the blocks it carries.
BEACONS = {
    "Safe": ("safe", ["sys", "com", "eps", "adcs", "ampay"]),
    "COM": ("nominal", ["sys", "com", "com_ext"]),
    "EPS": ("nominal", ["sys", "eps", "eps_ext"]),
    "ADCS": ("nominal", ["sys", "adcs", "adcs_ext"]),
    "AmPay": ("nominal", ["sys", "ampay", "ampay_ext"]),
    "C&DH": ("nominal", ["sys", "cdh_ext"]),
}

INT_BITS = {"IS_8": 8, "IS_16": 16, "IS_32": 32}


def packet_header(size):
    """Encapsulation header for a protobuf message of this size: the smallest
    that fits (CCSDS 133.1-B-3 table 4-2)."""
    return 2 if 2 + CSP_HEADER + size <= 255 else 4


def room(frame):
    """The largest protobuf message that fits in a frame."""
    largest = PACKET_ROOM[frame] - 2 - CSP_HEADER
    if packet_header(largest) == 2:
        return largest
    return max(255 - 2 - CSP_HEADER, PACKET_ROOM[frame] - 4 - CSP_HEADER)


def fail(message):
    print(f"error: {message}", file=sys.stderr)
    sys.exit(2)


def compile_schema():
    """Compile beacon.proto; return its file descriptors, comments included."""
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "beacon.binpb"
        args = ["protoc", f"-I{PROTO_ROOT}", "--include_source_info"]
        if protoc.main([*args, f"--descriptor_set_out={out}", PROTO]) != 0:
            fail(f"protoc could not compile {PROTO}")
        return descriptor_pb2.FileDescriptorSet.FromString(out.read_bytes())


def load_pool(files):
    """Return a pool that holds the messages of the compiled files."""
    pool = descriptor_pool.DescriptorPool()
    for file in files.file:
        pool.Add(file)
    return pool


def load_options(pool):
    """Read beacon.options as {field name: {option: value}}."""
    options = {}
    path = (PROTO_ROOT / PROTO).with_suffix(".options")
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.split("#")[0].strip()
        if not line:
            continue
        name, *pairs = line.split()
        try:
            pool.FindFieldByName(name)
        except KeyError:
            fail(f"{path.name}: {name} is not a field of {PROTO}")
        options[name] = dict(pair.split(":") for pair in pairs)
    return options


def largest(field, options):
    """The value of a scalar field that takes the most bytes."""
    bits = INT_BITS[options.get("int_size", "IS_32")]
    if field.type == Field.TYPE_BOOL:
        return True
    if field.type == Field.TYPE_ENUM:
        return 127  # enum values stay below 128: one byte
    if field.type == Field.TYPE_SINT32:
        return -(1 << (bits - 1))
    if field.type in (Field.TYPE_UINT32, Field.TYPE_FIXED32):
        return (1 << bits) - 1
    fail(f"{field.full_name}: add this field's type to largest()")


def fill(message, options):
    """Set every field of a message to its largest encoding."""
    for field in message.DESCRIPTOR.fields:
        if field.type == Field.TYPE_MESSAGE:
            fail(f"{field.full_name}: blocks cannot contain messages")
        limits = options.get(field.full_name, {})
        value = largest(field, limits)
        if field.is_repeated:
            if "max_count" not in limits:
                fail(f"{field.full_name}: repeated field without max_count")
            getattr(message, field.name).extend([value] * int(limits["max_count"]))
        else:
            setattr(message, field.name, value)


def worst_case(pool, options, blocks):
    """The largest Beacon message with these blocks."""
    beacon_class = message_factory.GetMessageClass(
        pool.FindMessageTypeByName(f"{PACKAGE}.Beacon")
    )
    beacon = beacon_class()
    for block in blocks:
        getattr(beacon, block).SetInParent()  # sends an empty block too
        fill(getattr(beacon, block), options)
    return beacon


def main():
    pool = load_pool(compile_schema())
    options = load_options(pool)
    all_fit = True
    for name, (frame, blocks) in BEACONS.items():
        size, limit = worst_case(pool, options, blocks).ByteSize(), room(frame)
        all_fit &= size <= limit
        verdict = "OK" if size <= limit else "TOO BIG"
        print(f"{name:6}{size:4} / {limit} B   headroom {limit - size:4}   {verdict}")
    return 0 if all_fit else 1


if __name__ == "__main__":
    sys.exit(main())
