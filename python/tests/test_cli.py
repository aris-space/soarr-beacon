"""The command line tool, on the test vectors and with fake gr-satellites and server."""

import csv
import io
import json
import re
import socket
import struct
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from conftest import VECTORS, frames
from soarr_beacon import kiss
from soarr_beacon.cli import main

SAFE_HEX = (VECTORS / "valid" / "001.hex").read_text().strip()
TIMESTAMP_MS = 1_800_000_000_000  # 2027-01-15 08:00:00 UTC


def kiss_bytes(frame, timestamp_ms=None):
    """A frame as gr-satellites' KISS output writes it."""

    def escape(data):
        return data.replace(b"\xdb", b"\xdb\xdd").replace(b"\xc0", b"\xdb\xdc")

    out = b""
    if timestamp_ms is not None:
        out += b"\xc0" + escape(b"\x09" + struct.pack(">Q", timestamp_ms)) + b"\xc0"
    return out + b"\xc0" + escape(b"\x00" + frame) + b"\xc0"


def test_decode_shows_units_and_bit_names(capsys):
    assert main(["decode", SAFE_HEX]) == 0
    out = capsys.readouterr().out
    assert "Callsign   HB9HSLU" in out
    assert "pa_temp      21.5 °C" in out
    assert "ANT1_DEPLOYED ANT2_DEPLOYED" in out
    assert "MAC not checked" in out


def test_firmware_revision_is_hex(capsys):
    main(["decode", "--file", str(VECTORS / "valid" / "002.hex")])
    assert re.search(r"fw_rev +1a2b3c4d$", capsys.readouterr().out, re.M)


def test_json_lines_match_the_vectors(capsys):
    paths = sorted((VECTORS / "valid").glob("*.hex"))
    assert main(["decode", "--json", *[p.read_text().strip() for p in paths]]) == 0
    lines = capsys.readouterr().out.splitlines()
    for path, line in zip(paths, lines, strict=True):
        decoded = json.loads(line)
        assert decoded.pop("received") is None
        assert decoded == json.loads(
            path.with_suffix(".json").read_text(encoding="utf-8")
        )


def test_csv_has_one_row_per_frame(capsys, tmp_path):
    listing = tmp_path / "frames.txt"
    listing.write_text(
        f"# frames from a pass\n2027-01-15 08:00:00|{SAFE_HEX}\n\nnot hex\n{SAFE_HEX}\n"
    )
    assert (
        main(["decode", "--csv", "--file", str(listing)]) == 1
    )  # one line is no frame
    rows = list(csv.DictReader(io.StringIO(capsys.readouterr().out)))
    assert [row["counter"] for row in rows] == ["42", "", "42"]
    assert rows[1]["error"].startswith("not hexadecimal")
    assert rows[0]["com.pa_temp"] == "215" and rows[0]["eps.ipanel"] == "310 0 295"


def test_undecodable_frame_gives_exit_code_1(capsys):
    assert main(["decode", "c0ffee"]) == 1
    assert "error:" in capsys.readouterr().err


def test_kiss_file_with_timestamps(capsys, tmp_path):
    path = tmp_path / "pass.kiss"
    path.write_bytes(kiss_bytes(bytes.fromhex(SAFE_HEX), TIMESTAMP_MS) * 2)
    assert main(["decode", "--json", "--kiss-file", str(path)]) == 0
    lines = [json.loads(line) for line in capsys.readouterr().out.splitlines()]
    assert [line["received"] for line in lines] == ["2027-01-15T08:00:00+00:00"] * 2


def test_kiss_unescapes_special_bytes():
    frame = bytes([0xC0, 0xDB, 0x01])
    assert list(kiss.frames(kiss_bytes(frame))) == [(None, frame)]


def test_listen_decodes_frames_from_gr_satellites(capsys):
    server = socket.create_server(("127.0.0.1", 0))
    port = server.getsockname()[1]

    def gr_satellites():
        connection, _ = server.accept()
        with connection:
            for (frame,), *_ in frames("valid")[:2]:
                connection.sendall(kiss_bytes(frame, TIMESTAMP_MS))

    threading.Thread(target=gr_satellites, daemon=True).start()
    assert (
        main(["listen", "--kiss", f"127.0.0.1:{port}", "--count", "2", "--json"]) == 0
    )
    server.close()
    lines = [json.loads(line) for line in capsys.readouterr().out.splitlines()]
    assert [line["beacon_type"] for line in lines] == ["safe", "com"]


@pytest.fixture
def ingest():
    """A fake ARIS server that records what it receives."""
    received = []

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            length = int(self.headers["Content-Length"])
            received.append(json.loads(self.rfile.read(length)))
            self.send_response(202)
            self.end_headers()

        def log_message(self, *args):
            pass

    server = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}/frames", received
    server.shutdown()


def test_submit_sends_the_frame(ingest, capsys):
    url, received = ingest
    assert main(["submit", SAFE_HEX, "--url", url, "--callsign", "HB9XYZ"]) == 0
    assert received[0]["frame"] == SAFE_HEX and received[0]["callsign"] == "HB9XYZ"
    assert "202" in capsys.readouterr().out


def test_submit_refuses_a_frame_with_errors(ingest, capsys):
    url, received = ingest
    broken = SAFE_HEX[:-2] + ("00" if SAFE_HEX[-2:] != "00" else "01")
    assert main(["submit", broken, "--url", url]) == 1
    assert received == [] and "FECF" in capsys.readouterr().err


def test_submit_needs_a_server_address(monkeypatch, capsys):
    monkeypatch.delenv("SOARR_INGEST_URL", raising=False)
    assert main(["submit", SAFE_HEX]) == 2
    assert "SOARR_INGEST_URL" in capsys.readouterr().err
