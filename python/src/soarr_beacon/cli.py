"""soarr-beacon: decode SOARR beacon frames, live or from files, and submit them."""

import argparse
import csv
import json
import os
import socket
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from importlib.metadata import version

from . import _format, kiss
from .decode import DecodeError, decode

INGEST_URL_VARIABLE = "SOARR_INGEST_URL"


class Output:
    """Writes decoded frames as text, JSON lines or CSV."""

    def __init__(self, kind, stream=None):
        self.kind, self.first = kind, True
        self.stream = stream or sys.stdout
        if kind == "csv":
            self.csv = csv.DictWriter(
                self.stream, _format.csv_columns(), lineterminator="\n"
            )
            self.csv.writeheader()

    def beacon(self, beacon, received=None):
        if self.kind == "json":
            print(_format.json_line(beacon, received), file=self.stream)
        elif self.kind == "csv":
            self.csv.writerow(_format.csv_row(beacon, received))
        else:
            print(
                ("" if self.first else "\n") + _format.text(beacon, received),
                file=self.stream,
            )
        self.first = False
        self.stream.flush()

    def error(self, message, received=None):
        if self.kind == "csv":
            self.csv.writerow(_format.csv_row(None, received, message))
        elif self.kind == "json":
            line = {
                "error": message,
                "received": received.isoformat() if received else None,
            }
            print(json.dumps(line), file=self.stream)
        print(f"error: {message}", file=sys.stderr)
        self.stream.flush()


def parse_hex(text: str) -> bytes:
    """A frame from hex; text before the last '|' (e.g. a timestamp) is ignored."""
    text = text.rsplit("|", 1)[-1]
    try:
        return bytes.fromhex("".join(text.split()))
    except ValueError:
        raise ValueError(f"not hexadecimal: {text.strip()[:40]}") from None


def _read_text(path):
    with open(path, encoding="utf-8") as stream:
        return stream.read()


def read_frames(args):
    """(timestamp or None, frame or error message) from the decode arguments."""
    for text in args.frames:
        yield None, text
    if args.file:
        lines = (
            sys.stdin.read() if args.file == "-" else _read_text(args.file)
        ).splitlines()
        for line in lines:
            if line.strip() and not line.lstrip().startswith("#"):
                yield None, line
    if args.kiss_file:
        with open(args.kiss_file, "rb") as stream:
            yield from kiss.frames(stream.read())


def handle(output, frame, received=None) -> bool:
    try:
        output.beacon(decode(frame), received)
        return True
    except DecodeError as exc:
        output.error(str(exc), received)
        return False


def cmd_decode(args) -> int:
    output, ok = Output(args.format), True
    for received, item in read_frames(args):
        if isinstance(item, str):
            try:
                item = parse_hex(item)
            except ValueError as exc:
                output.error(str(exc))
                ok = False
                continue
        ok &= handle(output, item, received)
    return 0 if ok else 1


def submit(frame: bytes, url: str, callsign=None, received=None) -> str:
    """Send a frame to the ARIS server; return its answer.

    Raises:
        DecodeError: the frame is no beacon or has errors, so it isn't sent.
        OSError: the server can't be reached or refuses the frame.
    """
    beacon = decode(frame)
    if not beacon.fecf_ok:
        raise DecodeError("FECF wrong: the frame has errors and is not sent")
    body = {
        "frame": frame.hex(),
        "callsign": callsign,
        "received": (received or datetime.now(timezone.utc)).isoformat(),
    }
    request = urllib.request.Request(
        url,
        data=json.dumps(body).encode(),
        headers={
            "Content-Type": "application/json",
            "User-Agent": f"soarr-beacon/{version('soarr-beacon')}",
        },
    )
    with urllib.request.urlopen(request, timeout=15) as response:
        return f"{response.status} {response.reason}"


def ingest_url(args) -> str | None:
    url = args.url or os.environ.get(INGEST_URL_VARIABLE)
    if not url:
        print(
            f"error: no server address: set {INGEST_URL_VARIABLE} or use --url",
            file=sys.stderr,
        )
    return url


def cmd_submit(args) -> int:
    url = ingest_url(args)
    if not url:
        return 2
    ok = True
    for received, item in read_frames(args):
        try:
            frame = parse_hex(item) if isinstance(item, str) else item
            answer = submit(frame, url, args.callsign, received)
            print(f"sent {frame[:16].hex()}…: {answer}")
        except (ValueError, OSError) as exc:  # DecodeError is a ValueError
            print(f"error: {exc}", file=sys.stderr)
            ok = False
    return 0 if ok else 1


def cmd_listen(args) -> int:
    host, _, port = args.kiss.rpartition(":")
    url = ingest_url(args) if args.submit else None
    if args.submit and not url:
        return 2
    output, count = Output(args.format), 0
    while True:
        try:
            with socket.create_connection(
                (host or "localhost", int(port)), timeout=10
            ) as sock:
                sock.settimeout(None)
                print(f"listening on {args.kiss}", file=sys.stderr)
                reader = kiss.KissReader()
                while data := sock.recv(4096):
                    for received, frame in reader.feed(data):
                        received = received or datetime.now(timezone.utc)
                        if handle(output, frame, received) and url:
                            try:
                                submit(frame, url, args.callsign, received)
                            except (ValueError, OSError) as exc:
                                print(f"error: not submitted: {exc}", file=sys.stderr)
                        count += 1
                        if args.count and count >= args.count:
                            return 0
        except OSError as exc:
            print(f"error: {args.kiss}: {exc}", file=sys.stderr)
        if args.count:  # a fixed number of frames: give up instead of retrying
            return 1
        print("connection lost, retrying in 5 s", file=sys.stderr)
        time.sleep(5)


def parser() -> argparse.ArgumentParser:
    top = argparse.ArgumentParser(
        prog="soarr-beacon",
        description="Decode beacon frames of the SOARR CubeSat. Nothing shown is "
        "authenticated: only ARIS can check the MAC.",
    )
    top.add_argument("--version", action="version", version=version("soarr-beacon"))
    commands = top.add_subparsers(dest="command", required=True)

    def output_options(command):
        group = command.add_mutually_exclusive_group()
        group.add_argument(
            "--json",
            dest="format",
            action="store_const",
            const="json",
            help="one JSON object per frame and line",
        )
        group.add_argument(
            "--csv",
            dest="format",
            action="store_const",
            const="csv",
            help="one CSV row per frame",
        )
        command.set_defaults(format="text")

    def input_options(command):
        command.add_argument(
            "frames", nargs="*", metavar="HEX", help="frames in hexadecimal"
        )
        command.add_argument(
            "--file", help="one frame in hex per line; '-' reads stdin"
        )
        command.add_argument(
            "--kiss-file", help="frames from gr-satellites' --kiss_out"
        )

    def submit_options(command):
        command.add_argument("--callsign", help="callsign of your station")
        command.add_argument(
            "--url", help=f"server address; default: ${INGEST_URL_VARIABLE}"
        )

    decode_cmd = commands.add_parser("decode", help="decode frames")
    input_options(decode_cmd)
    output_options(decode_cmd)
    decode_cmd.set_defaults(run=cmd_decode)

    listen_cmd = commands.add_parser(
        "listen", help="decode frames live from gr-satellites (--kiss_server)"
    )
    listen_cmd.add_argument(
        "--kiss",
        required=True,
        metavar="HOST:PORT",
        help="gr-satellites' KISS server, e.g. localhost:8100",
    )
    listen_cmd.add_argument("--count", type=int, help="stop after this many frames")
    listen_cmd.add_argument(
        "--submit", action="store_true", help="also send each frame to the ARIS server"
    )
    submit_options(listen_cmd)
    output_options(listen_cmd)
    listen_cmd.set_defaults(run=cmd_listen)

    submit_cmd = commands.add_parser("submit", help="send frames to the ARIS server")
    input_options(submit_cmd)
    submit_options(submit_cmd)
    submit_cmd.set_defaults(run=cmd_submit)
    return top


def main(argv=None) -> int:
    args = parser().parse_args(argv)
    if args.command != "listen" and not (args.frames or args.file or args.kiss_file):
        parser().error("give frames as HEX, --file or --kiss-file")
    try:
        return args.run(args)
    except KeyboardInterrupt:
        return 130


if __name__ == "__main__":
    sys.exit(main())
