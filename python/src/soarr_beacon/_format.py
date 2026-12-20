"""Decoded beacons as text, JSON lines or CSV rows."""

import json

from ._schema import block_fields, field_notes
from .decode import Beacon

HEADER_COLUMNS = [
    "received", "frame_length", "fecf_ok", "scid", "vcid", "mc_count", "vc_count",
    "callsign", "spi", "counter", "beacon_type", "mode",
]  # fmt: skip


def _scaled(value, scale):
    if not isinstance(value, int) or isinstance(value, bool) or scale == 1:
        return str(value)
    if scale >= 1:
        return str(round(value * scale))
    decimals = len(f"{scale:g}".split(".")[1])
    return f"{value * scale:.{decimals}f}"


def _bits(value, names):
    if not isinstance(value, int):
        return str(value)
    width = max(len(names), value.bit_length())
    set_bits = [
        names[n] if n < len(names) and names[n] else f"bit {n}"
        for n in range(width)
        if value >> n & 1
    ]
    return f"0x{value:X}" + (f"  {' '.join(set_bits)}" if set_bits else "")


def field_text(block: str, name: str, value) -> str:
    """One value with its unit, or a bitfield with the names of its set bits."""
    note = field_notes().get((block, name))
    if note and note.bits:
        return _bits(value, note.bits)
    if note and note.hex and isinstance(value, int):
        return f"{value:08x}"
    scale = note.scale if note else 1
    unit = f" {note.unit}" if note and note.unit else ""
    if isinstance(value, list):
        return (" ".join(_scaled(v, scale) for v in value) or "–") + unit
    return _scaled(value, scale) + unit


def text(beacon: Beacon, received=None) -> str:
    h = beacon.headers
    csp = beacon.csp
    lines = [
        f"Frame      {beacon.frame_length} B, "
        f"FECF {'OK' if beacon.fecf_ok else 'WRONG'}"
        + (f", received {received:%Y-%m-%d %H:%M:%S} UTC" if received else ""),
        f"Spacecraft 0x{h.scid:03X}, virtual channel {h.vcid}, "
        f"frame counts {h.mc_count} / {h.vc_count}",
        f"Callsign   {h.callsign}",
        f"SDLS       SPI {h.spi}, counter {h.counter}, MAC not checked",
        f"CSP        priority {csp.priority}, {csp.source}:{csp.source_port}"
        f" -> {csp.destination}:{csp.destination_port}",
        f"Beacon     {beacon.beacon_type}, mode {beacon.mode}",
    ]
    lines += [f"Warning    {warning}" for warning in beacon.warnings]
    for block, fields in beacon.payload.items():
        lines += ["", block]
        width = max((len(name) for name in fields), default=0)
        for name, value in fields.items():
            lines.append(f"  {name:{width}}  {field_text(block, name, value)}")
    return "\n".join(lines)


def json_line(beacon: Beacon, received=None) -> str:
    data = beacon.to_dict()
    data["received"] = received.isoformat() if received else None
    return json.dumps(data, ensure_ascii=False)


def csv_columns() -> list[str]:
    payload = [
        f"{block}.{field}"
        for block, fields in block_fields().items()
        for field in fields
    ]
    return HEADER_COLUMNS + payload + ["error"]


def csv_row(beacon: Beacon | None, received=None, error="") -> dict:
    row = {"received": received.isoformat() if received else "", "error": error}
    if beacon is None:
        return row
    h = beacon.headers
    row.update(
        frame_length=beacon.frame_length,
        fecf_ok=beacon.fecf_ok,
        scid=h.scid,
        vcid=h.vcid,
        mc_count=h.mc_count,
        vc_count=h.vc_count,
        callsign=h.callsign,
        spi=h.spi,
        counter=h.counter,
        beacon_type=beacon.beacon_type,
        mode=beacon.mode,
    )
    for block, fields in beacon.payload.items():
        for name, value in fields.items():
            row[f"{block}.{name}"] = (
                " ".join(map(str, value)) if isinstance(value, list) else value
            )
    return row
