#!/usr/bin/env python3
"""Mine block 1 of an empty regtest chain over JSON-RPC.

A node whose tip is the genesis block counts as syncing and serves no template,
so the block is built here and not from getblocktemplate.
"""
import argparse
import base64
import hashlib
import json
import struct
import sys
import time
import urllib.error
import urllib.request

REGTEST_BITS = "207fffff"
REGTEST_TARGET = 0x7FFFFF << 232
SUBSIDY = 50 * 100_000_000


def sha256d(data):
    return hashlib.sha256(hashlib.sha256(data).digest()).digest()


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--url", default="http://127.0.0.1:18443")
    parser.add_argument("--user", required=True)
    parser.add_argument("--password", required=True)
    arguments = parser.parse_args()
    login = base64.b64encode(f"{arguments.user}:{arguments.password}".encode()).decode()

    def rpc(method, *params):
        body = json.dumps({"id": 1, "method": method, "params": params}).encode()
        request = urllib.request.Request(arguments.url, body, {"Authorization": f"Basic {login}"})
        try:
            with urllib.request.urlopen(request, timeout=10) as response:
                reply = json.load(response)
        except urllib.error.HTTPError as error:
            reply = json.load(error)
        if reply.get("error"):
            raise SystemExit(f"{method}: {reply['error']}")
        return reply["result"]

    if rpc("getblockcount") != 0:
        raise SystemExit("the chain is not empty")
    previous = bytes.fromhex(rpc("getbestblockhash"))[::-1]
    # OP_1 is height 1; the filler takes the transaction past the 65-byte minimum.
    script = b"\x51" + bytes([75]) + b"k" * 75
    coinbase = (struct.pack("<I", 1) + b"\x01" + bytes(32) + b"\xff" * 4 + bytes([len(script)]) + script
                + b"\xff" * 4 + b"\x01" + struct.pack("<Q", SUBSIDY) + b"\x01\x51" + bytes(4))
    prefix = (struct.pack("<I", 0x20000000) + previous + sha256d(coinbase)
              + struct.pack("<I", int(time.time())) + bytes.fromhex(REGTEST_BITS)[::-1])
    nonce = 0
    while int.from_bytes(sha256d(prefix + struct.pack("<I", nonce)), "little") > REGTEST_TARGET:
        nonce += 1
    result = rpc("submitblock", (prefix + struct.pack("<I", nonce) + b"\x01" + coinbase).hex())
    if result is not None:
        raise SystemExit(f"submitblock: {result}")
    for _ in range(20):
        if rpc("getblockcount") == 1:
            print("regtest tip at height 1")
            return 0
        time.sleep(0.5)
    raise SystemExit("the node did not connect block 1")


if __name__ == "__main__":
    sys.exit(main())
