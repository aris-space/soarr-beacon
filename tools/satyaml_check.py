"""Checks spec/satyaml/SOARR.yml with gr-satellites.

1. gr-satellites' own SatYAML check accepts the file.
2. Loopback: test-vector frames are coded and modulated as the satellite does
   it (spec/beacon-signals.md), with little noise, and decoded by gr-satellites
   with the file. Every transmitter must return exactly the frames sent, and
   only through itself.

Needs GNU Radio and gr-satellites 5.9 (e.g. radioconda). The randomizer,
convolutional encoder, NRZ-M and modulators are written here, independently
of gr-satellites; only the Reed-Solomon encoder is gr-satellites' own.

Run it with `python tools/satyaml_check.py`. Exits 1 if a check fails.
"""

import sys
import time
from pathlib import Path

import numpy as np
import pmt
from gnuradio import blocks, gr
from gnuradio.filter import firdes
from satellites import encode_rs
from satellites.core import gr_satellites_flowgraph
from satellites.satyaml.satyaml import SatYAML

ROOT = Path(__file__).resolve().parents[1]
SATYAML = ROOT / "spec" / "satyaml" / "SOARR.yml"
SAMPLE_RATE = 48000
ASM = bytes.fromhex("1ACFFC1D")
ES_N0_DB = 20  # per channel symbol
PREAMBLE = np.tile([0, 1], 256)  # channel symbols; the length is TBD
FRAMES = {  # test vectors per frame size: typical and largest beacons
    223: ["001", "007", "001"],
    446: ["002", "003", "004", "005", "006", "008", "009", "010", "011", "012"],
}


def vector(name):
    path = ROOT / "test-vectors" / "valid" / f"{name}.hex"
    return bytes.fromhex(path.read_text().strip())


def reed_solomon(frame, interleaving):
    """The frame and its check bytes, from gr-satellites' encoder."""
    tb = gr.top_block()
    encoder, sink = encode_rs(True, interleaving), blocks.message_debug()
    tb.msg_connect((encoder, "out"), (sink, "store"))
    tb.start()
    message = pmt.cons(pmt.PMT_NIL, pmt.init_u8vector(len(frame), list(frame)))
    encoder.to_basic_block()._post(pmt.intern("in"), message)
    deadline = time.time() + 5
    while not sink.num_messages() and time.time() < deadline:
        time.sleep(0.01)
    tb.stop()
    tb.wait()
    codeblock = bytes(pmt.u8vector_elements(pmt.cdr(sink.get_message(0))))
    assert codeblock[: len(frame)] == frame
    return codeblock


def randomizer(length):
    """CCSDS 8-bit sequence: x^8 + x^7 + x^5 + x^3 + 1, all ones at the start."""
    state, bits = [1] * 8, []
    for _ in range(length * 8):
        bits.append(state[0])
        state = state[1:] + [state[0] ^ state[3] ^ state[5] ^ state[7]]
    return np.packbits(bits)


def convolutional(bits):
    """CCSDS k = 7, rate 1/2: G1 = 171, G2 = 133 inverted, G1 first."""
    padded = np.concatenate([np.zeros(6, int), bits])

    def output(poly):
        taps = [int(c) for c in f"{poly:07b}"]
        return sum(t * padded[6 - i : len(padded) - i] for i, t in enumerate(taps)) % 2

    return np.stack([output(0o171), 1 - output(0o133)], axis=1).ravel()


def nrz_m(bits):
    """Differential encoding: a 1 changes the level, a 0 keeps it."""
    return np.bitwise_xor.accumulate(bits)


def channel_symbols(frame, interleaving, differential):
    assert randomizer(4).tobytes() == bytes.fromhex("FF480EC0")
    codeblock = reed_solomon(frame, interleaving)
    body = np.frombuffer(codeblock, np.uint8) ^ randomizer(len(codeblock))
    bits = np.unpackbits(np.frombuffer(ASM + body.tobytes(), np.uint8))
    bits = bits.astype(int)
    coded = convolutional(nrz_m(bits) if differential else bits)
    return np.concatenate([PREAMBLE, coded])


def fsk(symbols, baud, deviation):
    per_symbol = SAMPLE_RATE / baud
    index = np.minimum(
        (np.arange(int(len(symbols) * per_symbol)) / per_symbol), len(symbols) - 1
    )
    levels = 2.0 * symbols[index.astype(int)] - 1
    return np.exp(2j * np.pi * deviation * np.cumsum(levels) / SAMPLE_RATE)


def bpsk(symbols, baud):
    per_symbol = int(SAMPLE_RATE / baud)
    impulses = np.zeros(len(symbols) * per_symbol)
    impulses[::per_symbol] = 2.0 * symbols - 1
    taps = firdes.root_raised_cosine(1, SAMPLE_RATE, baud, 0.35, 11 * per_symbol)
    return np.convolve(impulses, taps).astype(complex)


def bursts(transmitter, frames):
    """IQ samples of the frames as bursts, with silence before and after."""
    interleaving = transmitter.get("RS interleaving", 1)
    baud = transmitter["baudrate"]
    differential = transmitter.get("precoding") == "differential"
    gap = np.zeros(int(0.3 * SAMPLE_RATE), complex)
    parts = [gap]
    for frame in frames:
        symbols = channel_symbols(frame, interleaving, differential)
        if transmitter["modulation"] == "FSK":
            signal = fsk(symbols, baud, transmitter["deviation"])
        else:
            signal = bpsk(symbols, baud)
        parts += [signal / np.max(np.abs(signal)), gap]
    # GNU Radio drops what is still in its filters when the input ends: a
    # station never stops, so a long tail stands in for the samples to come.
    parts.append(np.zeros(int(2000 * SAMPLE_RATE / baud), complex))
    samples = np.concatenate(parts)
    # Noise as at a good station. With almost none, the FLL of gr-satellites'
    # BPSK demodulator can run off at 600 Bd, which no real signal shows.
    burst = np.abs(samples) > 0.05
    symbol_energy = np.mean(np.abs(samples[burst]) ** 2) * SAMPLE_RATE / baud
    sigma = np.sqrt(symbol_energy / 10 ** (ES_N0_DB / 10) / 2)
    rng = np.random.default_rng(1)
    noise = rng.standard_normal(len(samples)) + 1j * rng.standard_normal(len(samples))
    return (samples + sigma * noise).astype(np.complex64)


def decode(samples):
    """(transmitter, frame) for everything gr-satellites decodes."""
    tb = gr.top_block()
    source = blocks.vector_source_c(samples, False)
    decoder = gr_satellites_flowgraph(
        file=str(SATYAML), samp_rate=SAMPLE_RATE, iq=True, grc_block=True, options=""
    )
    sink = blocks.message_debug()
    tb.connect(source, decoder)
    tb.msg_connect((decoder, "out"), (sink, "store"))
    tb.run()
    time.sleep(0.5)  # let the last messages arrive
    found = []
    for i in range(sink.num_messages()):
        message = sink.get_message(i)
        transmitter = pmt.symbol_to_string(
            pmt.dict_ref(pmt.car(message), pmt.intern("transmitter"), pmt.PMT_NIL)
        )
        found.append((transmitter, bytes(pmt.u8vector_elements(pmt.cdr(message)))))
    return found


def main():
    SatYAML().check_yaml(str(SATYAML))
    print(f"{SATYAML.name}: accepted by gr-satellites' SatYAML check")
    transmitters = SatYAML().get_yamldata(str(SATYAML))["transmitters"]
    ok = True
    for name, transmitter in transmitters.items():
        sent = [vector(v) for v in FRAMES[transmitter["frame size"]]]
        received = decode(bursts(transmitter, sent))
        frames = [frame for _, frame in received]
        others = {t for t, _ in received} - {name}
        passed = sorted(frames) == sorted(sent) and not others
        ok &= passed
        verdict = "OK" if passed else "FAILED"
        if others:
            verdict += f"  (also decoded by: {', '.join(sorted(others))})"
        print(f"{name:36} {len(frames)} of {len(sent)} frames  {verdict}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
