"""Writes test-vectors/ with the public test key.

Run it with
`uv run --project python --with grpcio-tools==1.86.1 tools/make_vectors.py`.
The frames are deterministic: running it again gives the same files.
"""

import json
import shutil
from pathlib import Path

import budget
from soarr_beacon import decode
from soarr_beacon.encode import encode
from soarr_beacon.frame import crc16
from soarr_beacon.payload import parse

# Public test key from gr-soarr (db_client.TEST_AUTH_KEY). Never used in flight.
TEST_KEY = bytes.fromhex("FFEEDDCCBBAA99887766554433221100" * 2)
OUT = Path(__file__).resolve().parents[1] / "test-vectors"

SYS = {
    "time": 100000,
    "mode": "NOMINAL",
    "mode_time": 7200,
    "flags": 15,
    "valid": 31,
}
SAFE = {
    "sys": {
        **SYS,
        "mode": "SAFE",
        "safe_cause": "LOW_BATTERY",
        "mode_time": 3600,
        "valid": 15,
    },
    "com": {
        "uptime": 5000,
        "boots": 3,
        "flags": 0x1A1,
        "vin": 7400,
        "pa_temp": 215,
        "rssi": -97,
    },
    "eps": {
        "vbat": 7400,
        "ibat": -120,
        "outputs": 5,
        "ipanel": [310, 0, 295],
        "bat_temp": [85, -12],
    },
    "adcs": {"rate": [250, -130, 45], "mtq_on": True},
    "ampay": {"mode": "SAFE", "pa_temp": -55, "valid": 7},
}
NOMINAL = {
    "com": {
        "sys": SYS,
        "com": {
            "uptime": 86400,
            "boots": 4,
            "flags": 0x3E1,
            "vin": 7900,
            "iin": 310,
            "pa_temp": 298,
            "rssi": -104,
            "tc_ok": 17,
            "tc_rej": 2,
        },
        "com_ext": {
            "fw_rev": 0x1A2B3C4D,
            "i3v3": 85,
            "irf5v": 420,
            "p_emc": 2450,
            "p_efuse": 2510,
            "pcb_temp": 251,
            "sband_temp": 312,
            "tx_pwr": 27,
            "tx_cnt": 5821,
            "ram": 43,
        },
    },
    "eps": {
        "sys": SYS,
        "eps": {
            "vbat": 8100,
            "ibat": 640,
            "ipanel": [410, 395, 12],
            "bat_temp": [182, 176],
            "outputs": 0x3F,
            "latchups": 1,
            "gnd_wdt": 2790,
        },
        "eps_ext": {
            "vpanel": [5120, 5080, 310],
            "iboost": 790,
            "iout": [120, 85, 0, 230, 40, 15],
            "out_latchups": [0, 1, 0, 0, 0, 0],
            "board_temp": [241, 236, 250, 229],
            "i2c_wdt": 540,
            "csp_wdt": [12, 12],
            "boots": 9,
            "i2c_resets": 1,
            "gnd_resets": 0,
            "csp_resets": 2,
        },
    },
    "adcs": {
        "sys": SYS,
        "adcs": {"rate": [12, -8, 3], "sensors": 0xDFF, "mtq_on": True},
        "adcs_ext": {
            "fw_rev": 0x00C0FFEE,
            "uptime": 86000,
            "q": [7071, 0, 7071, 0],
            "mag": [2140, -1385, 3320],
            "sun": [812, 0, 47, 1023, 5],
            "mtq_i": [35, -20, 0],
            "mtq_cmd": [40, -20, 0],
            "mtq_temp": [205, 198, 210],
        },
    },
    "ampay": {
        "sys": SYS,
        "ampay": {"mode": "RFFULL", "pa_temp": 352, "uplinks": 128, "valid": 7},
        "ampay_ext": {
            "fw_rev": 0xDEADBEEF,
            "uptime": 43200,
            "age": 120,
            "state": 0x1FFFFFF,
            "valid": 0x7FF,
            "rail_v": [3300, 5010, 3290],
            "rail_i": [140, 260, 55],
            "clk": [10000000, 26000000, 0, 0, 0],
            "lo": [435000000, 0, 0],
            "agc_set": 800,
            "agc_det": 790,
            "mcu_temp": 318,
            "reset_cause": "POWER_ON",
            "pa_en": True,
        },
    },
    "cdh": {"sys": SYS, "cdh_ext": {}},
}
TYPES = ["safe", "com", "eps", "adcs", "ampay", "cdh"]
BUDGET_NAMES = dict(zip(TYPES, budget.BEACONS, strict=True))  # safe -> "Safe", ...


def write(folder, number, frame, expected=None):
    path = OUT / folder / f"{number:03d}"
    path.with_suffix(".hex").write_text(
        frame.hex() + "\n", encoding="utf-8", newline="\n"
    )
    if expected is not None:
        text = json.dumps(expected, indent=2, ensure_ascii=False) + "\n"
        path.with_suffix(".json").write_text(text, encoding="utf-8", newline="\n")


def with_byte(frame, offset, value, fecf):
    """The frame with one byte changed; with fecf, the FECF recomputed."""
    frame = bytearray(frame)
    frame[offset] = value
    if fecf:
        frame[-2:] = crc16(frame[:-2]).to_bytes(2, "big")
    return bytes(frame)


def main():
    for folder in ("valid", "tampered", "replayed"):
        shutil.rmtree(OUT / folder, ignore_errors=True)
        (OUT / folder).mkdir(parents=True)
    pool = budget.load_pool(budget.compile_schema())
    options = budget.load_options(pool)

    payloads = [SAFE] + [NOMINAL[name] for name in TYPES[1:]]
    for name in TYPES:  # largest possible beacon of each type
        blocks = budget.BEACONS[BUDGET_NAMES[name]][1]
        largest = budget.worst_case(pool, options, blocks).SerializeToString()
        payloads.append(parse(largest))

    frames = []
    for index, payload in enumerate(payloads):
        counter = 42 + index
        frame = encode(
            payload,
            key=TEST_KEY,
            counter=counter,
            mc_count=7 + index,
            vc_count=5 + index,
        )
        beacon = decode(frame)
        sent = {
            block: {k: v for k, v in beacon.payload[block].items() if k in fields}
            for block, fields in payload.items()
        }
        assert sent == payload, f"payload {index + 1} does not round-trip"
        write("valid", index + 1, frame, beacon.to_dict())
        frames.append(frame)

    # The master channel frame count is not authenticated: still valid.
    first = frames[0]
    changed = with_byte(first, 2, 99, fecf=True)
    write("valid", len(frames) + 1, changed, decode(changed).to_dict())

    payload_byte = 40  # inside the protobuf message
    write(
        "tampered",
        1,
        with_byte(first, payload_byte, first[payload_byte] ^ 1, fecf=False),
    )
    write(
        "tampered",
        2,
        with_byte(first, payload_byte, first[payload_byte] ^ 1, fecf=True),
    )
    write("tampered", 3, with_byte(first, 3, first[3] + 1, fecf=True))  # VC frame count

    write("replayed", 1, first)  # the same frame again
    older = encode(SAFE, key=TEST_KEY, counter=41, mc_count=6, vc_count=4)
    write("replayed", 2, older)  # an authentic frame with a lower counter


if __name__ == "__main__":
    main()
