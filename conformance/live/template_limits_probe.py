#!/usr/bin/env python3
"""Check the TemplateLimits of a running Template Provider against what it enforces.

A direct, plaintext Template Distribution client. It negotiates 0x4C54, reads
the TemplateLimits (0x09) of the current template, then sends
SubmitSolution.CoinbaseTx (0x08) sequences on both sides of each bound. A
sequence at a bound must leave the connection open, and one past it must close
the connection (CHIP-2026-12 Chunking Rules 5 and 6; matrix rows TD-06, CB-03,
CB-08 and CB-10).

The coinbases are filler, so no block can come out of a run. Point it only at a
node you run: each case opens a connection, and half of them are refused.
"""
import argparse
import socket
import struct
import sys

CORE, EXTENSIONS, LARGE_TEMPLATES = 0x0000, 0x0001, 0x4C54
SETUP_CONNECTION, SETUP_CONNECTION_SUCCESS = 0x00, 0x01
REQUEST_EXTENSIONS, REQUEST_EXTENSIONS_SUCCESS = 0x00, 0x01
COINBASE_OUTPUT_CONSTRAINTS = 0x70
REQUEST_TRANSACTION_DATA, REQUEST_TRANSACTION_DATA_ERROR = 0x73, 0x75
SUBMIT_SOLUTION = 0x76
SUBMIT_SOLUTION_COINBASE_TX, TEMPLATE_LIMITS = 0x08, 0x09
MAX_CORE_BYTES = 65_535  # B0_64K
FILLER = b"\x01"


class Closed(Exception):
    """The provider closed the connection."""


class Moved(Exception):
    """A new template or new limits arrived, so the case or the run must be repeated."""


def frame(extension, message_type, payload):
    return struct.pack("<HB", extension, message_type) + len(payload).to_bytes(3, "little") + payload


def string(value):
    return bytes([len(value)]) + value.encode("ascii")


class Client:
    def __init__(self, host, port, wait):
        self.socket = socket.create_connection((host, port), 10)
        self.socket.settimeout(30)
        self.limits = None
        self.send(CORE, SETUP_CONNECTION, struct.pack("<BHHI", 2, 2, 2, 0) + string(host)
                  + struct.pack("<H", port) + string("probe") + string("") * 3)
        reply = self.read()
        if reply[:2] != (CORE, SETUP_CONNECTION_SUCCESS):
            raise SystemExit(f"setup refused: {reply}")
        self.send(EXTENSIONS, REQUEST_EXTENSIONS, struct.pack("<HHH", 1, 1, LARGE_TEMPLATES))
        reply = self.read()
        if reply[:2] != (EXTENSIONS, REQUEST_EXTENSIONS_SUCCESS):
            raise SystemExit(f"0x4C54 not granted: {reply}")
        self.send(CORE, COINBASE_OUTPUT_CONSTRAINTS, struct.pack("<IH", 100, 2))
        self.socket.settimeout(wait)
        try:
            while self.limits is None:
                self.step()
        except TimeoutError:
            raise SystemExit(f"no template in {wait} seconds: is the node synced?") from None
        self.socket.settimeout(30)

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.socket.close()

    def send(self, extension, message_type, payload):
        self.socket.sendall(frame(extension, message_type, payload))

    def read_exact(self, count):
        data = bytearray()
        while len(data) < count:
            try:
                more = self.socket.recv(count - len(data))
            except ConnectionError as error:
                raise Closed from error
            if not more:
                raise Closed
            data += more
        return bytes(data)

    def read(self):
        header = self.read_exact(6)
        return (struct.unpack("<H", header[:2])[0], header[2],
                self.read_exact(int.from_bytes(header[3:], "little")))

    def step(self):
        extension, message_type, payload = self.read()
        if (extension, message_type) == (LARGE_TEMPLATES, TEMPLATE_LIMITS):
            limits = struct.unpack("<QQQQI", payload)
            if self.limits is not None and limits[0] != self.limits[0]:
                raise Moved
            self.limits = limits
        return extension, message_type

    def piece(self, size):
        self.send(LARGE_TEMPLATES, SUBMIT_SOLUTION_COINBASE_TX,
                  struct.pack("<Q", self.limits[0]) + size.to_bytes(3, "little") + FILLER * size)

    def solution(self, size):
        self.send(CORE, SUBMIT_SOLUTION, struct.pack("<QIII", self.limits[0], 0x20000000, 0, 0)
                  + struct.pack("<H", size) + FILLER * size)

    def is_open(self):
        """Ask for the transactions of template 0, which no provider holds: an
        answer means that everything sent before it was taken."""
        try:
            self.send(CORE, REQUEST_TRANSACTION_DATA, struct.pack("<Q", 0))
            while self.step() != (CORE, REQUEST_TRANSACTION_DATA_ERROR):
                pass
            return True
        except (Closed, ConnectionError):
            return False


def run_case(address, expected_limits, name, expect_open, send):
    for _ in range(5):
        with Client(*address) as client:
            if client.limits[1:] != expected_limits:
                raise Moved
            try:
                send(client)
            except ConnectionError:
                pass  # Refused before the last piece was written.
            try:
                is_open = client.is_open()
            except Moved:
                continue
        passed = is_open == expect_open
        print(f"{'ok  ' if passed else 'FAIL'} {name}: connection {'open' if is_open else 'closed'}")
        return passed
    print(f"FAIL {name}: a new template interrupted every attempt")
    return False


def check(address):
    with Client(*address) as client:
        template_id, *limits = client.limits
    block, max_tx, max_coinbase, min_tx = limits
    print(f"TemplateLimits template={template_id} block_size_limit={block} max_tx_size={max_tx} "
          f"max_coinbase_size={max_coinbase} min_tx_size={min_tx}")
    bounded = 0 < min_tx <= min(max_tx, max_coinbase) and max(max_tx, max_coinbase) <= block
    print(f"{'ok  ' if bounded else 'FAIL'} both maxima are within the block size limit")

    pieces = max(16, -(-max_coinbase // MAX_CORE_BYTES) + 1)

    def coinbase(size, tail=0):
        def send(client):
            client.piece(size - tail - 1)
            client.piece(1)
            if tail:
                client.solution(tail)
        return send

    def flood(count):
        def send(client):
            for _ in range(count):
                client.piece(1)
        return send

    cases = [
        (f"{max_coinbase} coinbase bytes in pieces", True, coinbase(max_coinbase)),
        (f"{max_coinbase + 1} coinbase bytes in pieces", False, coinbase(max_coinbase + 1)),
        (f"{max_coinbase} coinbase bytes with SubmitSolution", True, coinbase(max_coinbase, 10)),
        (f"{max_coinbase + 1} coinbase bytes with SubmitSolution", False, coinbase(max_coinbase + 1, 10)),
        (f"{pieces} pieces", True, flood(pieces)),
        (f"{pieces + 1} pieces", False, flood(pieces + 1)),
    ]
    results = [run_case(address, tuple(limits), *case) for case in cases]
    return bounded and all(results)


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8442)
    parser.add_argument("--wait", type=int, default=30, help="seconds to wait for a template (default 30)")
    arguments = parser.parse_args()
    address = (arguments.host, arguments.port, arguments.wait)

    for _ in range(5):
        try:
            return 0 if check(address) else 1
        except Moved:
            print("the limits changed with a new block: starting over")
    print("FAIL the limits changed in every attempt")
    return 1


if __name__ == "__main__":
    sys.exit(main())
