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
| S-band safe mode | BPSK | 600 Bd | 223 B | Preliminary |
| S-band nominal mode | BPSK | 1200 Bd | 446 B | Preliminary |

- **Safe mode:** one beacon with the essential data of every subsystem.
- **Nominal mode:** one beacon per subsystem, in turn: COM, EPS, ADCS, AmPay,
  C&DH.

Each beacon is one CCSDS TM transfer frame with concatenated coding. The
beacon is authenticated but **not encrypted**, so everyone can read it. Only
ARIS holds the key that proves a beacon really came from SOARR.

Frequencies (preliminary): UHF around 437.065 MHz, S-band 2403.025 MHz. See
[spec/beacon-signals.md](spec/beacon-signals.md) for all signal parameters.

## Decode a frame

With Python 3.10 or newer:

```
git clone https://github.com/aris-space/soarr-beacon && cd soarr-beacon
pip install ./python
soarr-beacon decode --file test-vectors/valid/001.hex
```

This decodes an example frame. Give your own frames in hexadecimal, or decode
them live from gr-satellites; see [`python/`](python/).

## What is here

| Folder | Content | Status |
|---|---|---|
| [`proto/`](proto/soarr/beacon/v1/beacon.proto) | The same fields as a protobuf schema | Draft |
| [`spec/beacon-signals.md`](spec/beacon-signals.md) | How to receive the beacons | Draft |
| [`spec/frame-format.md`](spec/frame-format.md) | What is in a frame, with an example | Draft |
| [`spec/fields.md`](spec/fields.md) | Every beacon field, with unit and meaning | Draft |
| [`spec/satyaml/SOARR.yml`](spec/satyaml/SOARR.yml) | The four transmitters, for gr-satellites | Draft |
| [`python/`](python/) | Decoder: library and command line tool | Draft |
| [`test-vectors/`](test-vectors/) | Example frames with their decoded values | Draft |
| [`tools/`](tools/) | Scripts used to maintain this repository | |
| [`docs/adr/`](docs/adr/) | Design decisions | |

## Changing a beacon field

Edit [`beacon.proto`](proto/soarr/beacon/v1/beacon.proto) and, for arrays and
8/16-bit integers, [`beacon.options`](proto/soarr/beacon/v1/beacon.options).
Then, using [uv](https://docs.astral.sh/uv/), check that every beacon still fits
in its frame, and update the generated files and the test vectors:

```
uv run tools/budget.py
uv run tools/gen_fields_doc.py
uv run tools/gen_descriptor.py
uv run --project python --with grpcio-tools==1.86.1 tools/make_vectors.py
```

CI fails if any of them is out of date.

Branch from `dev` and open a pull request into `dev`.

## Licence

The code is under the [MIT licence](LICENSE), the specification in `spec/`
under [CC-BY-4.0](spec/LICENSE).
