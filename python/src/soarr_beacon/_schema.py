"""The beacon schema, built at runtime from the compiled beacon.proto."""

import re
from dataclasses import dataclass
from functools import cache
from importlib.resources import files

from google.protobuf import descriptor_pb2, descriptor_pool, message_factory

PACKAGE = "soarr.beacon.v1"

# Main block of each subsystem and its detail block, in round-robin order.
SUBSYSTEMS = {
    "com": ("com", "com_ext"),
    "eps": ("eps", "eps_ext"),
    "adcs": ("adcs", "adcs_ext"),
    "ampay": ("ampay", "ampay_ext"),
    "cdh": (None, "cdh_ext"),  # the C&DH main block is not defined yet
}
SAFE_BLOCKS = ("sys", "com", "eps", "adcs", "ampay")


@cache
def beacon_class():
    """The protobuf class of the Beacon message."""
    data = files(__package__).joinpath("_gen/beacon.binpb").read_bytes()
    pool = descriptor_pool.DescriptorPool()
    for file in descriptor_pb2.FileDescriptorSet.FromString(data).file:
        pool.Add(file)
    descriptor = pool.FindMessageTypeByName(f"{PACKAGE}.Beacon")
    return message_factory.GetMessageClass(descriptor)


@dataclass(frozen=True)
class FieldNote:
    """What the comment of a field in beacon.proto says about its value."""

    unit: str = ""  # without the scale, such as "°C"
    scale: float = 1  # value x scale = value in unit
    bits: tuple[str, ...] = ()  # name of bit 0, 1, ...
    hex: bool = False  # an identifier such as a git hash, shown in hex


def _note(comment: str, hex_value: bool) -> FieldNote:
    unit, scale, bits = "", 1, ()
    found = re.search(r"Unit: (.+?)\.(?= |$)", comment)
    if found and found.group(1) != "raw":
        unit = found.group(1)
        scaled = re.fullmatch(r"(\d+(?:\.\d+)?) (.+)", unit)
        if scaled:
            scale, unit = float(scaled.group(1)), scaled.group(2)
    found = re.search(r"Bits: (.+?)\.(?= |$|\s*TODO)", comment)
    if found:
        names = dict(item.split(" ", 1) for item in found.group(1).split(", "))
        bits = tuple(names.get(str(n), "") for n in range(max(map(int, names)) + 1))
    return FieldNote(unit, scale, bits, hex_value)


@cache
def field_notes() -> dict[tuple[str, str], FieldNote]:
    """{(block, field): note} from the comments in beacon.proto."""
    data = files(__package__).joinpath("_gen/beacon.binpb").read_bytes()
    (file,) = descriptor_pb2.FileDescriptorSet.FromString(data).file
    comments = {
        tuple(location.path): " ".join(location.leading_comments.split())
        for location in file.source_code_info.location
    }
    blocks = {
        field.type_name.rsplit(".", 1)[1]: field.name
        for message in file.message_type
        if message.name == "Beacon"
        for field in message.field
    }
    notes = {}
    for m, message in enumerate(file.message_type):
        if message.name in blocks:
            for f, field in enumerate(message.field):
                comment = comments.get((4, m, 2, f), "")
                fixed = field.type == descriptor_pb2.FieldDescriptorProto.TYPE_FIXED32
                notes[blocks[message.name], field.name] = _note(comment, fixed)
    return notes


@cache
def block_fields() -> dict[str, list[str]]:
    """{block: [field, ...]} in the order of beacon.proto."""
    beacon = beacon_class().DESCRIPTOR
    return {
        field.name: [f.name for f in field.message_type.fields]
        for field in beacon.fields
    }
