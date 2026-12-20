"""The protobuf Beacon message: to and from a plain dict, and its type."""

from google.protobuf.descriptor import FieldDescriptor
from google.protobuf.message import DecodeError as ProtobufError

from ._schema import SAFE_BLOCKS, SUBSYSTEMS, beacon_class


class PayloadError(ValueError):
    """The bytes are not a Beacon message."""


def _value(field, value):
    if field.type == FieldDescriptor.TYPE_ENUM:
        known = field.enum_type.values_by_number.get(value)
        return (
            known.name.removeprefix(_enum_prefix(field.enum_type)) if known else value
        )
    return value


def _enum_prefix(enum) -> str:
    # SysMode -> SYS_MODE_
    return (
        "".join(
            "_" + c if c.isupper() and i else c for i, c in enumerate(enum.name)
        ).upper()
        + "_"
    )


def _is_repeated(field) -> bool:
    # protobuf 7 has is_repeated; older versions only label
    if hasattr(field, "is_repeated"):
        return field.is_repeated
    return field.label == FieldDescriptor.LABEL_REPEATED


def _block_dict(block) -> dict:
    """Every field of a block, missing ones with their zero value."""
    result = {}
    for field in block.DESCRIPTOR.fields:
        value = getattr(block, field.name)
        if _is_repeated(field):
            result[field.name] = [_value(field, item) for item in value]
        else:
            result[field.name] = _value(field, value)
    return result


def beacon_type(blocks) -> str:
    """Which beacon the blocks make: safe, com, eps, adcs, ampay, cdh, unknown."""
    present = set(blocks)
    if present == set(SAFE_BLOCKS):
        return "safe"
    for name, (core, ext) in SUBSYSTEMS.items():
        if present == {"sys", ext} | ({core} if core else set()):
            return name
    return "unknown"


def parse(data: bytes) -> dict:
    """The blocks of a Beacon message, as {block: {field: value}}.

    Enum values are names without their prefix, such as "SAFE"; values the
    schema doesn't know stay numbers. Absent blocks are left out.

    Raises:
        PayloadError: the bytes are not a Beacon message.
    """
    message = beacon_class()()
    try:
        message.ParseFromString(data)
    except ProtobufError as exc:
        raise PayloadError(f"not a Beacon message: {exc}") from None
    return {
        field.name: _block_dict(getattr(message, field.name))
        for field in message.DESCRIPTOR.fields
        if message.HasField(field.name)
    }


def serialize(payload: dict) -> bytes:
    """The Beacon message for {block: {field: value}}.

    An empty dict for a block sends the block without fields.
    """
    message = beacon_class()()
    for block_name, fields in payload.items():
        block = getattr(message, block_name)
        block.SetInParent()
        for name, value in fields.items():
            field = block.DESCRIPTOR.fields_by_name[name]
            if field.type == FieldDescriptor.TYPE_ENUM:
                prefix = _enum_prefix(field.enum_type)
                to_number = lambda v, e=field.enum_type, p=prefix: (  # noqa: E731
                    e.values_by_name[p + v].number if isinstance(v, str) else v
                )
                value = (
                    [to_number(v) for v in value]
                    if _is_repeated(field)
                    else to_number(value)
                )
            if _is_repeated(field):
                getattr(block, name).extend(value)
            else:
                setattr(block, name, value)
    return message.SerializeToString(deterministic=True)
