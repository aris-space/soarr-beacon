# Beacon signals

How to receive the SOARR beacons. [frame-format.md](frame-format.md) continues
where this page ends: with a received frame.

Values marked **TBD** are still open, and **preliminary** ones may change.

## The four signals

| | UHF safe | UHF nominal | S-band safe | S-band nominal |
|---|---|---|---|---|
| Frequency | 437.065 MHz | 437.065 MHz | 2403.025 MHz | 2403.025 MHz |
| Modulation | FSK | FSK | BPSK | BPSK |
| Baud rate | 1200 Bd | 9600 Bd | 600 Bd | 1200 Bd |
| Deviation | ±900 Hz | ±4.8 kHz | – | – |
| Differential precoding | no | no | yes (NRZ-M) | yes (NRZ-M) |
| Frame | 223 B | 446 B | 223 B | 446 B |
| Reed-Solomon interleaving | 1 | 2 | 1 | 2 |
| Airtime | 3.88 s | 0.91 s | 7.76 s | 7.28 s |
| Status | decided | decided | preliminary | preliminary |

The baud rate counts the symbols on the air, after coding. The two bands carry
the same frames.

The frequencies are the centres of the bands. On UHF, the satellite may send
on an offset from the centre; that is TBD. The modulation index h is 1.5 at
1200 Bd and 1 at 9600 Bd (deviation = h × baud rate / 2). The deviations are
preliminary: they may change to the exact values of the transceiver on the COM
board.

The necessary bandwidth (ITU-R SM.1138) of the UHF signals is 3.4 kHz at
1200 Bd and 21.1 kHz at 9600 Bd. The 9600 Bd signal needs an emission
bandwidth wider than 20 kHz (TBD, depends on the frequency coordination).

## When the satellite sends what

- **After launch and in safe mode:** always the same beacon, the safe beacon,
  with the essential data of every subsystem. It uses the slower signal,
  because the satellite may be tumbling.
- **In nominal mode:** one beacon per subsystem, in turn: COM, EPS, ADCS,
  AmPay, C&DH, then COM again.

The time between two beacons is TBD, between 10 and 120 s. SOARR can enter safe
mode at any time, so a station should listen for both signals of a band.

## From frame to signal

Each beacon is one burst that carries one frame. The satellite builds it like
this, sending the most significant bit of every byte first:

1. **Reed-Solomon:** CCSDS RS(255,223) with the dual basis adds 32 check bytes
   per 223 bytes of the frame. With interleaving 2, the bytes of the frame go
   to the two codewords in turn.
2. **Randomizer:** frame and check bytes are XORed with the CCSDS 8-bit
   sequence (x⁸ + x⁷ + x⁵ + x³ + 1, starting with all ones: `FF 48 0E C0 …`).
3. **Sync marker:** `1A CF FC 1D` goes in front. It is not randomized.
4. **S-band only:** NRZ-M differential encoding.
5. **Convolutional code:** CCSDS, k = 7, rate ½, G1 = 171 and G2 = 133 (octal),
   G1 first, G2 inverted. The encoder starts with all zeros at the sync marker
   and covers sync marker and code block.
6. **Preamble:** 512 symbols that alternate between 0 and 1, in front of the
   coded sync marker, as the acquisition sequence of CCSDS TC (CCSDS 231.0-B).
   It is added after the convolutional code, so that it reaches the air as
   alternating symbols. Which symbol comes first doesn't matter. The length is
   TBD.
7. **Modulation.** For FSK, a 1 is the higher frequency (TBD, to be confirmed
   with the radio).

The randomizer is the older CCSDS one with 8 bits, not the 17-bit one that
CCSDS now recommends, because gr-satellites only supports the 8-bit one.

Airtime = (512 + (4 + frame + 32 × interleaving) × 8 × 2) / baud rate, with 512
preamble symbols and 4 B sync marker.

## Receiving with gr-satellites

All signals are made for [gr-satellites](https://github.com/daniestevez/gr-satellites)
5.9 without changes. [`satyaml/SOARR.yml`](satyaml/SOARR.yml) describes the four
transmitters; give gr-satellites this file instead of a satellite name. Its
NORAD ID is a placeholder until SOARR has one.

gr-satellites outputs the frames described in [frame-format.md](frame-format.md).
With `--kiss_server 8100`, `soarr-beacon listen --kiss localhost:8100` decodes
them as they arrive.

For the S-band safe beacon at 600 Bd, start gr-satellites with
`--fll_bw 5 --costas_bw 10`. Its default loop bandwidths are given in Hz and
suit faster signals. In a simulation with the defaults, the 600 Bd beacon
needed about 1.3 dB more signal than the 1200 Bd one; with the narrower loops,
at least 2.5 dB less. Keep the defaults for 1200 Bd: there the narrower loops
lost frames when the frequency was off.

On UHF, gr-satellites only tolerates a frequency error of about the deviation,
and never more than about half the baud rate. Correct the Doppler shift, and keep the remaining error below:

| Signal | Largest frequency error |
|---|---|
| UHF safe, 1200 Bd | about ±600 Hz |
| UHF nominal, 9600 Bd | about ±3.8 kHz |

At 437 MHz, an error of 1 ppm in the satellite's oscillator alone is 437 Hz:
tune to the frequency the satellite actually sends on, not the nominal one.

These limits come from [a simulation](https://github.com/aris-space/soarr-beacon/issues/17),
not from tests with a real radio.
