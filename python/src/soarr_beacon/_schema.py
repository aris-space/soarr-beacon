"""The beacon schema, built at runtime from the compiled beacon.proto."""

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
