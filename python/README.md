# soarr-beacon

Decodes beacon frames of SOARR, a 1U CubeSat by
[ARIS](https://aris-space.ch). The specification and test vectors are in the
[soarr-beacon repository](https://github.com/aris-space/soarr-beacon).

Nothing this package shows is authenticated. Checking that a frame really came
from SOARR needs a secret key, so only ARIS can do it.

## Install

```
pip install "soarr-beacon @ git+https://github.com/aris-space/soarr-beacon#subdirectory=python"
```

## Command line

**Decode** frames in hexadecimal: given directly, from a file with one frame per
line, or from a KISS file that gr-satellites wrote with `--kiss_out`:

```
soarr-beacon decode 1552070598000748423948534C55…
soarr-beacon decode --file frames.txt
soarr-beacon decode --kiss-file pass.kiss
```

In a file, empty lines and lines starting with `#` are skipped, and text before
the last `|` of a line, such as a timestamp, is ignored.

The output shows every field with its unit, and the names of the bits that are
set. `--json` writes one JSON object per frame and line, `--csv` one row per
frame with a column for every field.

**Listen** to your own station: start gr-satellites with `--kiss_server 8100`,
then

```
soarr-beacon listen --kiss localhost:8100
```

**Submit** frames to ARIS, which checks and stores them:

```
soarr-beacon submit --file frames.txt --callsign YOURCALL
soarr-beacon listen --kiss localhost:8100 --submit --callsign YOURCALL
```

The server address comes from `--url` or the environment variable
`SOARR_INGEST_URL`. ARIS hasn't published it yet. Frames that can't be decoded
or have a wrong checksum are not sent.

The command sends a JSON object by HTTP POST: `frame` (hex), `callsign` (your
station, or null) and `received` (time of reception, ISO 8601). This format is
a draft until the server exists.

## Library

```python
import soarr_beacon

beacon = soarr_beacon.decode(frame)  # bytes, as gr-satellites outputs them
beacon.beacon_type                   # "safe", "com", "eps", "adcs", "ampay", "cdh"
beacon.payload["eps"]["vbat"]        # 7400 (mV)
beacon.to_dict()                     # everything, for JSON

result = soarr_beacon.verify(frame, key, last_counter=41)
result.mac_ok, result.replay
```

`decode()` raises `soarr_beacon.DecodeError` for anything that isn't a beacon
frame. `verify()` needs the 32-byte authentication key; there is no default.
