# soarr-beacon

Decodes beacon frames of SOARR, a 1U CubeSat by
[ARIS](https://aris-space.ch). The specification and test vectors are in the
[soarr-beacon repository](https://github.com/aris-space/soarr-beacon).

```python
import soarr_beacon

beacon = soarr_beacon.decode(bytes.fromhex(frame_hex))
print(beacon.beacon_type, beacon.payload["sys"]["mode"])
```

`verify` checks the authentication of a frame. It needs the secret key, so only
ARIS can use it with real frames.
