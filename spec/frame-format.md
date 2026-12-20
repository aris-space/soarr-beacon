# Frame format

What is inside a SOARR beacon, byte by byte. The starting point is a frame as
gr-satellites outputs it: after Reed-Solomon decoding and derandomizing, without
sync marker and check bytes. [beacon-signals.md](beacon-signals.md) describes
the way there.

Multi-byte numbers are big-endian, except inside the protobuf message. Bit 7 is
the most significant bit of a byte. Values marked **TBD** are placeholders.

## Overview

A safe beacon is a frame of 223 bytes, a nominal beacon one of 446 bytes. One
frame holds exactly one beacon.

| Offset | Bytes | Part |
|---|---|---|
| 0 | 6 | [TM primary header](#tm-primary-header) |
| 6 | 8 | [TM secondary header](#tm-secondary-header): callsign |
| 14 | 6 | [Security header](#security-header) |
| 20 | 2 or 4 | [Encapsulation packet header](#encapsulation-packet-header) |
| 22 or 24 | 4 | [CSP header](#csp-header) |
| 26 or 28 | up to 179 or 400 | [Protobuf message](#protobuf-message): the beacon data |
| | rest | Fill: bytes `E0` |
| 205 or 428 | 16 | [MAC](#mac) |
| 221 or 444 | 2 | [FECF](#fecf): checksum |

The headers, MAC and FECF take 44 bytes, or 46 with the 4-byte encapsulation
header. The first offset applies to the 2-byte header, which every beacon uses
whose protobuf message has at most 249 bytes.

## TM primary header

CCSDS 132.0-B-3, 4.1.2.

| Bits | Field | Value |
|---|---|---|
| 2 | Version | 0 |
| 10 | Spacecraft ID | TBD. The example uses `0x155` (341), a test value. |
| 3 | Virtual channel ID | 1: the beacon has this channel for itself |
| 1 | Operational control field flag | 0 |
| 8 | Master channel frame count | counts all frames, modulo 256 |
| 8 | Virtual channel frame count | counts the beacons, modulo 256 |
| 1 | Secondary header flag | 1 |
| 1 | Synchronization flag | 0 |
| 1 | Packet order flag | 0 |
| 2 | Segment length ID | 3 |
| 11 | First header pointer | 0: the packet starts right after the security header |

## TM secondary header

| Bytes | Field | Value |
|---|---|---|
| 1 | Version (2 bits) and length of this header minus 1 (6 bits) | `07` |
| 7 | Callsign in ASCII | `HB9HSLU` |

## Security header

CCSDS 355.0-B-2 (SDLS). The beacon is authenticated but not encrypted.

| Bytes | Field | Value |
|---|---|---|
| 2 | Security parameter index (SPI) | 1: used for the beacon only |
| 4 | Anti-replay counter | goes up with every beacon |

## Encapsulation packet header

CCSDS 133.1-B-3. The satellite uses the smallest header that fits: 2 bytes if the
whole packet has at most 255 bytes, i.e. the protobuf message at most 249 bytes,
otherwise 4 bytes. Bits 6–7 of the first byte tell which.

| Bits | Field | Value |
|---|---|---|
| 3 | Packet version | 7 |
| 3 | Protocol ID | 7: mission-specific data |
| 2 | Length of length | 1: 2-byte header; 2: 4-byte header |
| 4 | User defined | 0, only in the 4-byte header |
| 4 | Protocol ID extension | 0, only in the 4-byte header |
| 8 or 16 | Packet length | this header + CSP header + protobuf message |

The first byte is therefore `FD` or `FE`. The length of the protobuf message is
the packet length minus the header minus 4.

## CSP header

[CSP](https://github.com/libcsp/libcsp) version 1, 32 bits.

| Bits | Field | Value |
|---|---|---|
| 2 | Priority | 2, TBD |
| 5 | Source address | 1, TBD |
| 5 | Destination address | 10, TBD |
| 6 | Destination port | 40, TBD |
| 6 | Source port | 40, TBD |
| 8 | Flags: 4 reserved, HMAC, XTEA, RDP, CRC32 | 0 |

A decoder should show these values but not reject a frame because of them.

## Protobuf message

One [`Beacon`](../proto/soarr/beacon/v1/beacon.proto) message. Its fields are
listed in [fields.md](fields.md).

The message is a series of fields. Each starts with a tag: field number × 8 +
wire type.

| Wire type | Content |
|---|---|
| 0 | One number as a varint |
| 2 | A varint with a length, then that many bytes: a block, or an array of varints |
| 5 | 4 bytes, **little-endian** |

- **Varint:** 7 bits per byte, lowest bits first. The top bit is set in every
  byte except the last. `A0 8D 06` is 0x20 + 0x0D × 2⁷ + 0x06 × 2¹⁴ = 100000.
- **Signed numbers** (`int…` in the field list) are stored as 0, −1, 1, −2, 2, …
  → 0, 1, 2, 3, 4, … An even number n means n / 2, an odd one −(n + 1) / 2.

The blocks in the message tell which beacon it is:

| Beacon | Blocks |
|---|---|
| Safe | `sys`, `com`, `eps`, `adcs`, `ampay` |
| COM | `sys`, `com`, `com_ext` |
| EPS | `sys`, `eps`, `eps_ext` |
| ADCS | `sys`, `adcs`, `adcs_ext` |
| AmPay | `sys`, `ampay`, `ampay_ext` |
| C&DH | `sys`, `cdh_ext` |

## MAC

AES-256-CMAC, 16 bytes. It covers everything in front of it, from the first byte
of the frame to the last fill byte. The master channel frame count (offset 2) is
taken as 0.

The key is secret, so only ARIS can check the MAC. Everyone else can read the
beacon, but not prove that it came from SOARR. ARIS also uses the anti-replay
counter to recognise a beacon that was received or sent before.

## FECF

CRC-16 over the whole frame in front of it: polynomial `0x1021`, start value
`0xFFFF`, no reflection, no final XOR. Anyone can check it.

## Example

A safe beacon, made with the public test key
`FFEEDDCCBBAA99887766554433221100FFEEDDCCBBAA99887766554433221100`. The values
are invented.

```
15 52 07 05 98 00 07 48 42 39 48 53 4C 55 00 01 00 00 00 2A
FD 53 82 AA 28 00 0A 0F 08 A0 8D 06 10 02 18 01 20 90 1C 28
0F 30 0F 12 11 08 88 27 10 03 20 A1 03 28 E8 39 38 AE 03 40
C1 01 1A 14 08 E8 39 10 EF 01 1A 05 B6 02 00 A7 02 22 03 AA
01 17 30 05 22 09 12 05 F4 03 83 02 5A 20 01 2A 06 08 01 10
6D 28 07 E0 E0 E0 E0 E0 E0 E0 E0 E0 E0 E0 E0 E0 E0 E0 E0 E0
E0 E0 E0 E0 E0 E0 E0 E0 E0 E0 E0 E0 E0 E0 E0 E0 E0 E0 E0 E0
E0 E0 E0 E0 E0 E0 E0 E0 E0 E0 E0 E0 E0 E0 E0 E0 E0 E0 E0 E0
E0 E0 E0 E0 E0 E0 E0 E0 E0 E0 E0 E0 E0 E0 E0 E0 E0 E0 E0 E0
E0 E0 E0 E0 E0 E0 E0 E0 E0 E0 E0 E0 E0 E0 E0 E0 E0 E0 E0 E0
E0 E0 E0 E0 E0 CD 53 4B A3 28 1E CA 9B DA C7 8E 5A 31 B1 CF
99 7A 72
```

| Offset | Bytes | Meaning |
|---|---|---|
| 0 | `15 52` | Version 0, spacecraft `0x155`, virtual channel 1, no operational control field |
| 2 | `07` | Master channel frame count 7 |
| 3 | `05` | Virtual channel frame count 5 |
| 4 | `98 00` | Secondary header present, first header pointer 0 |
| 6 | `07` | Secondary header of 8 bytes |
| 7 | `48 42 39 48 53 4C 55` | `HB9HSLU` |
| 14 | `00 01` | SPI 1 |
| 16 | `00 00 00 2A` | Anti-replay counter 42 |
| 20 | `FD 53` | Encapsulation packet of 83 bytes with a 2-byte header, so 77 bytes of protobuf |
| 22 | `82 AA 28 00` | CSP: priority 2, from address 1 port 40 to address 10 port 40 |
| 26 | `0A 0F … 28 07` | Protobuf message, see below |
| 103 | `E0 … E0` | 102 bytes of fill |
| 205 | `CD 53 4B A3 28 1E CA 9B DA C7 8E 5A 31 B1 CF 99` | MAC |
| 221 | `7A 72` | FECF |

The protobuf message:

| Bytes | Field | Value |
|---|---|---|
| `0A 0F` | **`sys`** | 15 bytes |
| `08 A0 8D 06` | `time` | 100000 s |
| `10 02` | `mode` | 2 = SAFE |
| `18 01` | `safe_cause` | 1 = LOW_BATTERY |
| `20 90 1C` | `mode_time` | 3600 s |
| `28 0F` | `flags` | bits 0–3: all four antennas deployed |
| `30 0F` | `valid` | bits 0–3: COM, EPS, ADCS and AmPay |
| `12 11` | **`com`** | 17 bytes |
| `08 88 27` | `uptime` | 5000 s |
| `10 03` | `boots` | 3 |
| `20 A1 03` | `flags` | 417 = bits 0, 5, 7 and 8: RF_5V_EN, UHF_EN, RF_5V_PGOOD, UHF_PGOOD |
| `28 E8 39` | `vin` | 7400 mV |
| `38 AE 03` | `pa_temp` | 430 → 215 = 21.5 °C |
| `40 C1 01` | `rssi` | 193 → −97 dBm |
| `1A 14` | **`eps`** | 20 bytes |
| `08 E8 39` | `vbat` | 7400 mV |
| `10 EF 01` | `ibat` | 239 → −120 mA: discharging |
| `1A 05 B6 02 00 A7 02` | `ipanel` | 310, 0 and 295 mA |
| `22 03 AA 01 17` | `bat_temp` | 170, 23 → 85, −12 = 8.5 and −1.2 °C |
| `30 05` | `outputs` | outputs 0 and 2 on |
| `22 09` | **`adcs`** | 9 bytes |
| `12 05 F4 03 83 02 5A` | `rate` | 500, 259, 90 → 250, −130, 45 = 2.50, −1.30 and 0.45 °/s |
| `20 01` | `mtq_on` | true |
| `2A 06` | **`ampay`** | 6 bytes |
| `08 01` | `mode` | 1 = SAFE |
| `10 6D` | `pa_temp` | 109 → −55 = −5.5 °C |
| `28 07` | `valid` | bits 0–2: all values valid |

Fields that are missing, such as `com.tc_ok`, are 0.
