# soarr-beacon

The beacon of **SOARR**, a 1U CubeSat built by students at
[ARIS](https://aris-space.ch) in Switzerland: its specification, its data
format, and soon a decoder.

> [!NOTE]
> Work in progress. SOARR has not launched, and the beacon format may change
> until version 1.0.0.

## The beacon

SOARR sends its health data on UHF and S-band, with the callsign `HB9HSLU` in
every frame. The frames are the same on both bands.

| Signal | Modulation | Baud rate | Frame | Status |
|---|---|---|---|---|
| UHF safe mode | FSK | 1200 Bd | 223 B | Decided |
| UHF nominal mode | FSK | 9600 Bd | 446 B | Decided |
| S-band safe mode | BPSK | 300 Bd | 223 B | Preliminary |
| S-band nominal mode | BPSK | 1200 Bd | 446 B | Preliminary |

- **Safe mode:** one beacon with the essential data of every subsystem.
- **Nominal mode:** one beacon per subsystem, in turn: COM, EPS, ADCS, AmPay,
  C&DH.

Each beacon is one CCSDS TM transfer frame with concatenated coding. The
beacon is authenticated but **not encrypted**, so everyone can read it. Only
ARIS holds the key that proves a beacon really came from SOARR.

Frequencies are still to be announced.

## What is here

| Folder | Content | Status |
|---|---|---|
| [`proto/`](proto/soarr/beacon/v1/beacon.proto) | Beacon fields, with units and meaning | Draft |
| `spec/` | Signals, frame format, SatYAML file for gr-satellites | Planned |
| `python/` | Decoder: library and command line | Planned |
| `test-vectors/` | Example frames with their decoded values | Planned |
| [`tools/`](tools/) | Scripts used to maintain this repository | |
| [`docs/adr/`](docs/adr/) | Design decisions | |

## Changing a beacon field

Edit [`beacon.proto`](proto/soarr/beacon/v1/beacon.proto) and, for arrays and
8/16-bit integers, [`beacon.options`](proto/soarr/beacon/v1/beacon.options).
Then check that every beacon still fits in its frame, using
[uv](https://docs.astral.sh/uv/):

```
uv run tools/budget.py
```

Branch from `dev` and open a pull request into `dev`.

## Licence

The code is under the [MIT licence](LICENSE), the specification in `spec/`
under [CC-BY-4.0](spec/LICENSE).
