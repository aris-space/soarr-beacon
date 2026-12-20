# Test vectors

Beacon frames with known content, made by
[`tools/make_vectors.py`](../tools/make_vectors.py) with the soarr-beacon Python
package. Each `.hex` file holds one frame as gr-satellites outputs it: after
Reed-Solomon decoding and derandomizing.

All frames use the **public test key** from gr-soarr. It is not the key of the
satellite:

```
FFEEDDCCBBAA99887766554433221100FFEEDDCCBBAA99887766554433221100
```

The spacecraft ID `0x155` (341) is a test value too.

## What a decoder must do

| Folder | Frames | Expected |
|---|---|---|
| `valid/` | 001–006 | One beacon of each type: safe, COM, EPS, ADCS, AmPay, C&DH. `001` is the example in [frame-format.md](../spec/frame-format.md). |
| | 007–012 | The largest possible beacon of each type, in the same order. Enums carry the value 127, which the schema doesn't know. |
| | 013 | `001` with another master channel frame count. The MAC doesn't cover that count, so the frame is still authentic. |
| `tampered/` | 001 | `001` with one bit changed in the protobuf message: FECF and MAC fail. |
| | 002 | The same, with the FECF recomputed: only the MAC fails. |
| | 003 | `001` with another virtual channel frame count and the FECF recomputed: the MAC fails. |
| `replayed/` | 001 | A copy of `valid/001`. |
| | 002 | An authentic frame with counter 41. |

Each valid frame has a `.json` file with what `soarr_beacon.decode()` returns
for it.

The replayed frames are authentic, but a receiver that has already accepted
`valid/001` (counter 42) must reject them: their counter is not higher.

## Updating

After changing the schema or the encoder, regenerate the vectors:

```
uv run --project python --with grpcio-tools==1.86.1 tools/make_vectors.py
```

The frames are deterministic, so unchanged inputs give unchanged files.
