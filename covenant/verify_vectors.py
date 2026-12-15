#!/usr/bin/env python3
"""
CHIP-2026-12 covenant payout tree template verifier and vector generator.

Stdlib-only reference builder for the node redeem script template in
covenant/tree_node.cashasm and the worked vectors in covenant/vectors.json.
Builds and checks:

  - the output commitment chain H = SHA256(...SHA256(acc || out_i)...)
  - the redeem script bytes and P2SH32 script hash of each node vector
  - the unlocking script (filler zero bytes followed by the redeem script)
  - canonical spending transactions for the single-hash node and for each
    fee-rate variant of the three-rate root
  - the rejected output sets that preserve output count and total value

Push encoding follows Bitcoin Cash minimal pushes: OP_0 for an empty push,
OP_1..OP_16 for one-byte numbers 1..16, one length byte up to 75 bytes,
OP_PUSHDATA1 up to 255 bytes, and OP_PUSHDATA2 up to 65,535 bytes.
"""

import argparse
import hashlib
import json
import pathlib
import struct
import sys
from typing import Any

NODE_COVENANT_VERSION = 1
FAN_OUT = 500
FILLER_BYTES_PER_OUTPUT = 8
MAX_TREE_PAYEES = 250_000
FEE_RATES_SAT_PER_KB = [1000, 2000, 3000]
NODE_TRANSACTION_VERSION = 2
NODE_LOCK_TIME = 0
NODE_SEQUENCE = 0xFFFF_FFFF

OP_0 = 0x00
OP_PUSHDATA1 = 0x4C
OP_PUSHDATA2 = 0x4D
OP_1 = 0x51
OP_2 = 0x52
OP_8 = 0x58
OP_BEGIN = 0x65
OP_UNTIL = 0x66
OP_DROP = 0x75
OP_DUP = 0x76
OP_OVER = 0x78
OP_ROT = 0x7B
OP_SWAP = 0x7C
OP_CAT = 0x7E
OP_NUM2BIN = 0x80
OP_SIZE = 0x82
OP_EQUAL = 0x87
OP_EQUALVERIFY = 0x88
OP_1ADD = 0x8B
OP_BOOLOR = 0x9B
OP_NUMEQUAL = 0x9C
OP_NUMEQUALVERIFY = 0x9D
OP_SHA256 = 0xA8
OP_HASH256 = 0xAA
OP_TXVERSION = 0xC2
OP_TXINPUTCOUNT = 0xC3
OP_TXOUTPUTCOUNT = 0xC4
OP_TXLOCKTIME = 0xC5
OP_UTXOVALUE = 0xC6
OP_INPUTSEQUENCENUMBER = 0xCB
OP_OUTPUTVALUE = 0xCC
OP_OUTPUTBYTECODE = 0xCD
OP_OUTPUTTOKENCATEGORY = 0xD1

# Script lengths pinned by P2Poolv2 tests, plus the two worked intermediate
# lengths in vectors.json (three-output single-hash node, three-output root).
EXPECTED_SCRIPT_LENGTHS = {
    "one_output_node": 101,
    "three_output_node": 102,
    "five_hundred_output_node": 107,
    "root_three_rate_node": 175,
    "root_five_hundred_payees": 180,
}


def sha256(data: bytes) -> bytes:
    return hashlib.sha256(data).digest()


def sha256d(data: bytes) -> bytes:
    return hashlib.sha256(hashlib.sha256(data).digest()).digest()


def encode_script_number(value: int) -> bytes:
    """Minimal little-endian script number for a non-negative integer."""
    if value < 0:
        raise ValueError("script numbers are non-negative here")
    out = bytearray()
    remaining = value
    while remaining > 0:
        out.append(remaining & 0xFF)
        remaining >>= 8
    if out and (out[-1] & 0x80):
        out.append(0)
    return bytes(out)


def push_data(data: bytes) -> bytes:
    length = len(data)
    if length == 0:
        return bytes([OP_0])
    if length <= 0x4B:
        return bytes([length]) + data
    if length <= 0xFF:
        return bytes([OP_PUSHDATA1, length]) + data
    if length <= 0xFFFF:
        return bytes([OP_PUSHDATA2]) + struct.pack("<H", length) + data
    raise ValueError("push exceeds 65,535 bytes")


def push_number(value: int) -> bytes:
    if value == 0:
        return bytes([OP_0])
    if 1 <= value <= 16:
        return bytes([OP_1 + value - 1])
    return push_data(encode_script_number(value))


def p2sh32_script(script_hash: bytes) -> bytes:
    if len(script_hash) != 32:
        raise ValueError("P2SH32 script hash must be 32 bytes")
    return bytes([OP_HASH256]) + push_data(script_hash) + bytes([OP_EQUAL])


def outputs_hash(outputs: list[tuple[int, bytes]]) -> bytes:
    """H = SHA256(...SHA256(out_0) || out_1)... with empty acc_0."""
    accumulator = b""
    for value, script in outputs:
        preimage = (
            struct.pack("<Q", value)
            + encode_script_number(len(script))
            + script
        )
        accumulator = sha256(accumulator + preimage)
    if len(accumulator) == 32:
        return accumulator
    return b"\x00" * 32


def redeem_script(
    value: int,
    output_count: int,
    allowed_hashes: list[bytes],
    filler_bytes_per_output: int = FILLER_BYTES_PER_OUTPUT,
) -> bytes:
    if not (1 <= output_count <= FAN_OUT):
        raise ValueError("a node pays 1 to 500 outputs")
    if len(allowed_hashes) not in (1, 3):
        raise ValueError("the template accepts one hash or three hashes")
    for item in allowed_hashes:
        if len(item) != 32:
            raise ValueError("an allowed hash must be 32 bytes")
    filler_length = filler_bytes_per_output * output_count
    script = bytearray()
    script += bytes([OP_0]) + push_number(filler_length)
    script += bytes([OP_NUM2BIN, OP_EQUALVERIFY])
    script += bytes([OP_TXVERSION, OP_2, OP_NUMEQUALVERIFY])
    script += bytes([OP_TXLOCKTIME, OP_0, OP_NUMEQUALVERIFY])
    script += bytes([OP_TXINPUTCOUNT, OP_1, OP_NUMEQUALVERIFY])
    script += bytes([OP_0, OP_INPUTSEQUENCENUMBER])
    script += push_data(encode_script_number(NODE_SEQUENCE))
    script += bytes([OP_NUMEQUALVERIFY])
    script += bytes([OP_0, OP_UTXOVALUE, OP_8, OP_NUM2BIN])
    script += push_data(struct.pack("<Q", value))
    script += bytes([OP_EQUALVERIFY])
    script += bytes([OP_TXOUTPUTCOUNT]) + push_number(output_count)
    script += bytes([OP_NUMEQUALVERIFY])
    script += bytes([OP_0, OP_0, OP_BEGIN])
    script += bytes([OP_DUP, OP_OUTPUTTOKENCATEGORY, OP_0, OP_EQUALVERIFY])
    script += bytes([OP_DUP, OP_OUTPUTVALUE, OP_8, OP_NUM2BIN])
    script += bytes([OP_OVER, OP_OUTPUTBYTECODE, OP_SIZE, OP_SWAP, OP_CAT])
    script += bytes([OP_CAT])
    script += bytes([OP_ROT, OP_SWAP, OP_CAT, OP_SHA256])
    script += bytes([OP_SWAP, OP_1ADD])
    script += bytes([OP_DUP]) + push_number(output_count)
    script += bytes([OP_NUMEQUAL, OP_UNTIL, OP_DROP])
    if len(allowed_hashes) == 1:
        script += push_data(allowed_hashes[0]) + bytes([OP_EQUAL])
    else:
        first, middle, last = allowed_hashes[0], allowed_hashes[1:-1], allowed_hashes[-1]
        script += bytes([OP_DUP]) + push_data(first) + bytes([OP_EQUAL])
        for item in middle:
            script += bytes([OP_OVER]) + push_data(item)
            script += bytes([OP_EQUAL, OP_BOOLOR])
        script += bytes([OP_SWAP]) + push_data(last)
        script += bytes([OP_EQUAL, OP_BOOLOR])
    return bytes(script)


def unlocking_script(
    value: int, output_count: int, allowed_hashes: list[bytes]
) -> tuple[bytes, bytes]:
    script = redeem_script(value, output_count, allowed_hashes)
    filler = b"\x00" * (FILLER_BYTES_PER_OUTPUT * output_count)
    return push_data(filler) + push_data(script), script


def serialize_output(value: int, script: bytes) -> bytes:
    if len(script) < 0xFD:
        length = bytes([len(script)])
    else:
        raise ValueError("payout output scripts are at most 252 bytes")
    return struct.pack("<Q", value) + length + script


def serialize_tx(
    version: int,
    inputs: list[tuple[bytes, int, bytes, int]],
    outputs: list[tuple[int, bytes]],
    lock_time: int,
) -> bytes:
    raw = bytearray()
    raw += struct.pack("<i", version)
    if len(inputs) < 0xFD:
        raw.append(len(inputs))
    else:
        raise ValueError("test transactions have one input")
    for txid, vout, script_sig, sequence in inputs:
        if len(txid) != 32:
            raise ValueError("txid must be 32 bytes")
        if len(script_sig) < 0xFD:
            script_len = bytes([len(script_sig)])
        elif len(script_sig) <= 0xFFFF:
            script_len = b"\xfd" + struct.pack("<H", len(script_sig))
        else:
            raise ValueError("script_sig is too large")
        raw += txid
        raw += struct.pack("<I", vout)
        raw += script_len + script_sig
        raw += struct.pack("<I", sequence)
    if len(outputs) < 0xFD:
        raw.append(len(outputs))
    else:
        raise ValueError("test transactions have few outputs")
    for value, script in outputs:
        raw += serialize_output(value, script)
    raw += struct.pack("<I", lock_time)
    return bytes(raw)


def txid_display(raw_tx: bytes) -> str:
    return sha256d(raw_tx)[::-1].hex()


def p2pkh(number: int) -> bytes:
    pubkey_hash = bytearray([0x11] * 20)
    pubkey_hash[0:2] = struct.pack("<H", number)
    return bytes([0x76, 0xA9, 0x14]) + bytes(pubkey_hash) + bytes([0x88, 0xAC])


def ceil_div(numerator: int, denominator: int) -> int:
    return -(-numerator // denominator)


def build_node_vector(
    name: str,
    purpose: str,
    value: int,
    output_count: int,
    allowed_hashes: list[bytes],
) -> dict[str, Any]:
    unlock, script = unlocking_script(value, output_count, allowed_hashes)
    script_hash = sha256d(script)
    locking = p2sh32_script(script_hash)
    node_output = serialize_output(value, locking)
    return {
        "name": name,
        "purpose": purpose,
        "value": value,
        "output_count": output_count,
        "allowed_hashes": [item.hex() for item in allowed_hashes],
        "filler_length": FILLER_BYTES_PER_OUTPUT * output_count,
        "redeem_script_length": len(script),
        "redeem_script_hex": script.hex(),
        "script_hash": script_hash.hex(),
        "locking_script_hex": locking.hex(),
        "node_output_hex": node_output.hex(),
        "unlocking_script_length": len(unlock),
        "unlocking_script_hex": unlock.hex(),
    }


def build_spend_entry(
    previous_output_txid: bytes,
    previous_output_vout: int,
    unlock: bytes,
    outputs: list[tuple[int, bytes]],
    extra: dict[str, Any] | None = None,
) -> dict[str, Any]:
    raw = serialize_tx(
        NODE_TRANSACTION_VERSION,
        [(previous_output_txid, previous_output_vout, unlock, NODE_SEQUENCE)],
        outputs,
        NODE_LOCK_TIME,
    )
    entry: dict[str, Any] = {
        "outputs": [
            {"value": value, "script_pubkey_hex": script.hex()}
            for value, script in outputs
        ],
        "outputs_hash": outputs_hash(outputs).hex(),
        "transaction_hex": raw.hex(),
        "transaction_size": len(raw),
        "txid": txid_display(raw),
    }
    if extra:
        entry.update(extra)
    return entry


def build_vectors() -> dict[str, Any]:
    # Rust test fixture in bch_payout_covenant/tests.rs: one output of 0x0102
    # to script 0x51, hashed once and hashed twice.
    fixture_output = [(0x0102, bytes([0x51]))]

    # Simple three-payee single-hash node, also spent below.
    simple_outputs = [
        (10_000, p2pkh(0)),
        (10_001, p2pkh(1)),
        (10_002, p2pkh(2)),
    ]
    simple_hash = outputs_hash(simple_outputs)

    # Three-payee root at fee rates 1000, 2000 and 3000 sat/kB. A single node
    # transaction pays all three payees directly (fan-out 500, one node).
    payee_amounts = [100_000, 100_001, 100_002]
    root_value = sum(payee_amounts)
    dummy_root_hashes = [b"\x00" * 32] * len(FEE_RATES_SAT_PER_KB)
    dummy_unlock, _ = unlocking_script(root_value, 3, dummy_root_hashes)
    placeholder_outputs = [(0, p2pkh(index)) for index in range(3)]
    root_size = len(
        serialize_tx(
            NODE_TRANSACTION_VERSION,
            [(b"\x44" * 32, 0, dummy_unlock, NODE_SEQUENCE)],
            placeholder_outputs,
            NODE_LOCK_TIME,
        )
    )
    payee_output_sizes = [len(serialize_output(0, p2pkh(index))) for index in range(3)]
    other_bytes = root_size - sum(payee_output_sizes)

    root_variants: list[dict[str, Any]] = []
    root_hashes: list[bytes] = []
    for rate_per_kb in FEE_RATES_SAT_PER_KB:
        shared_fee = ceil_div(other_bytes * rate_per_kb, 1000 * len(payee_amounts))
        payee_fees = [
            ceil_div(size * rate_per_kb, 1000) + shared_fee
            for size in payee_output_sizes
        ]
        outputs = [
            (amounts - fee, p2pkh(index))
            for index, (amounts, fee) in enumerate(zip(payee_amounts, payee_fees))
        ]
        root_hashes.append(outputs_hash(outputs))
        root_fee = root_value - sum(value for value, _ in outputs)
        rounding_excess = root_fee - ceil_div(
            root_size * rate_per_kb, 1000
        )
        root_variants.append(
            {
                "rate_per_kb": rate_per_kb,
                "shared_fee_satoshis": shared_fee,
                "payee_fees_satoshis": payee_fees,
                "outputs": outputs,
                "outputs_hash": outputs_hash(outputs).hex(),
                "root_fee_satoshis": root_fee,
                "rounding_excess_satoshis": rounding_excess,
            }
        )

    node_vectors = [
        build_node_vector(
            "one_output_node",
            "Minimum one-output node; pins OP_1 output count and 101-byte script.",
            1000,
            1,
            [b"\x01" * 32],
        ),
        build_node_vector(
            "three_output_node",
            "Single-hash node with three payees; worked spend below; 102-byte script.",
            30_303,
            3,
            [simple_hash],
        ),
        build_node_vector(
            "five_hundred_output_node",
            "Fan-out 500 node; pins OP_PUSHDATA2 filler of 4,000 zero bytes and 107-byte script.",
            1000,
            500,
            [b"\x01" * 32],
        ),
        build_node_vector(
            "root_three_rate_node",
            "Root accepting three fee-rate variants in ascending order; 175-byte script.",
            root_value,
            3,
            root_hashes,
        ),
        build_node_vector(
            "root_five_hundred_payees",
            "Template length check: root with fan-out 500 and three hashes; 180-byte script.",
            150_000_000,
            500,
            [b"\x01" * 32, b"\x02" * 32, b"\x03" * 32],
        ),
    ]

    simple_unlock, _ = unlocking_script(30_303, 3, [simple_hash])
    simple_prev_txid = b"\x33" * 32
    simple_valid = build_spend_entry(
        simple_prev_txid, 1, simple_unlock, simple_outputs
    )
    tampered_simple = [
        (9_999, p2pkh(0)),
        (10_001, p2pkh(1)),
        (10_003, p2pkh(2)),
    ]
    simple_invalid = build_spend_entry(
        simple_prev_txid, 1, simple_unlock, tampered_simple
    )
    simple_invalid["note"] = (
        "Moves one satoshi from payee 0 to payee 2. Output count, scripts, "
        "total value and fee are unchanged, but the output hash is not allowed."
    )

    root_unlock, _ = unlocking_script(root_value, 3, root_hashes)
    root_prev_txid = b"\x44" * 32
    root_valid_spends = []
    for variant in root_variants:
        extra = {
            "rate_per_kb": variant["rate_per_kb"],
            "shared_fee_satoshis": variant["shared_fee_satoshis"],
            "payee_fees_satoshis": variant["payee_fees_satoshis"],
            "root_fee_satoshis": variant["root_fee_satoshis"],
            "rounding_excess_satoshis": variant["rounding_excess_satoshis"],
        }
        root_valid_spends.append(
            build_spend_entry(
                root_prev_txid, 0, root_unlock, variant["outputs"], extra
            )
        )
    tampered_root = [
        (99_880, p2pkh(0)),
        (99_883, p2pkh(1)),
        (99_883, p2pkh(2)),
    ]
    root_invalid = build_spend_entry(root_prev_txid, 0, root_unlock, tampered_root)
    root_invalid["note"] = (
        "Moves one satoshi from payee 0 to payee 1 in the 1,000 sat/kB output "
        "set. Output count, scripts, total value and fee are unchanged, but the "
        "output hash is none of the three allowed hashes."
    )

    return {
        "spec": "CHIP-2026-12",
        "version": "0.0.1",
        "constants": {
            "node_covenant_version": NODE_COVENANT_VERSION,
            "fan_out": FAN_OUT,
            "filler_bytes_per_output": FILLER_BYTES_PER_OUTPUT,
            "max_tree_payees": MAX_TREE_PAYEES,
            "fee_rates_sat_per_kb": FEE_RATES_SAT_PER_KB,
            "node_transaction_version": NODE_TRANSACTION_VERSION,
            "node_lock_time": NODE_LOCK_TIME,
            "node_sequence": NODE_SEQUENCE,
        },
        "output_hash_vectors": [
            {
                "name": "single_and_repeated_output",
                "outputs": [
                    {
                        "value": value,
                        "script_pubkey_hex": script.hex(),
                    }
                    for value, script in fixture_output
                ],
                "single_hash": outputs_hash(fixture_output).hex(),
                "duplicated_hash": outputs_hash(
                    fixture_output + fixture_output
                ).hex(),
            },
            {
                "name": "three_payee_root_variants",
                "variants": [
                    {
                        "rate_per_kb": variant["rate_per_kb"],
                        "outputs": [
                            {
                                "value": value,
                                "script_pubkey_hex": script.hex(),
                            }
                            for value, script in variant["outputs"]
                        ],
                        "outputs_hash": variant["outputs_hash"],
                    }
                    for variant in root_variants
                ],
            },
        ],
        "node_vectors": node_vectors,
        "spend_vectors": [
            {
                "name": "single_hash_node_spend",
                "node": "three_output_node",
                "previous_output": {
                    "txid_hex": simple_prev_txid.hex(),
                    "vout": 1,
                },
                "valid_spends": [simple_valid],
                "invalid_spend": simple_invalid,
            },
            {
                "name": "root_three_rate_spend",
                "node": "root_three_rate_node",
                "previous_output": {
                    "txid_hex": root_prev_txid.hex(),
                    "vout": 0,
                },
                "payee_amounts_satoshis": payee_amounts,
                "valid_spends": root_valid_spends,
                "invalid_spend": root_invalid,
            },
        ],
    }


def outputs_from_json(items: list[dict[str, Any]]) -> list[tuple[int, bytes]]:
    return [
        (int(item["value"]), bytes.fromhex(item["script_pubkey_hex"]))
        for item in items
    ]


def verify_vectors(vectors: dict[str, Any]) -> int:
    constants = vectors["constants"]
    assert constants["node_covenant_version"] == 1
    assert constants["fan_out"] == 500
    assert constants["filler_bytes_per_output"] == 8
    assert constants["max_tree_payees"] == 250_000
    assert constants["fee_rates_sat_per_kb"] == [1000, 2000, 3000]
    assert constants["node_transaction_version"] == 2
    assert constants["node_lock_time"] == 0
    assert constants["node_sequence"] == 0xFFFF_FFFF

    nodes: dict[str, dict[str, Any]] = {}
    for node in vectors["node_vectors"]:
        name = node["name"]
        hashes = [bytes.fromhex(item) for item in node["allowed_hashes"]]
        rebuilt = build_node_vector(
            name, node["purpose"], int(node["value"]), int(node["output_count"]), hashes
        )
        for key, value in rebuilt.items():
            assert node[key] == value, f"node {name}: field {key} differs from template"
        assert node["redeem_script_length"] == EXPECTED_SCRIPT_LENGTHS[name], (
            f"node {name}: unexpected script length {node['redeem_script_length']}"
        )
        nodes[name] = node
    assert len(nodes) == len(EXPECTED_SCRIPT_LENGTHS)

    output_hash_vectors = {item["name"]: item for item in vectors["output_hash_vectors"]}
    fixture = output_hash_vectors["single_and_repeated_output"]
    fixture_outputs = outputs_from_json(fixture["outputs"])
    assert fixture["single_hash"] == outputs_hash(fixture_outputs).hex()
    assert fixture["duplicated_hash"] == outputs_hash(
        fixture_outputs + fixture_outputs
    ).hex()
    fixture_variants = output_hash_vectors["three_payee_root_variants"]["variants"]
    assert [item["rate_per_kb"] for item in fixture_variants] == [1000, 2000, 3000]
    root_node = nodes["root_three_rate_node"]
    assert [item["outputs_hash"] for item in fixture_variants] == root_node["allowed_hashes"]
    for variant in fixture_variants:
        outputs = outputs_from_json(variant["outputs"])
        assert variant["outputs_hash"] == outputs_hash(outputs).hex()

    for spend in vectors["spend_vectors"]:
        node = nodes[spend["node"]]
        value = int(node["value"])
        output_count = int(node["output_count"])
        hashes = [bytes.fromhex(item) for item in node["allowed_hashes"]]
        unlock, script = unlocking_script(value, output_count, hashes)
        assert unlock.hex() == node["unlocking_script_hex"]
        assert script.hex() == node["redeem_script_hex"]
        prev_txid = bytes.fromhex(spend["previous_output"]["txid_hex"])
        vout = int(spend["previous_output"]["vout"])
        allowed = set(hashes)
        valid_sums = []
        for valid in spend["valid_spends"]:
            outputs = outputs_from_json(valid["outputs"])
            assert len(outputs) == output_count
            digest = outputs_hash(outputs)
            assert digest.hex() == valid["outputs_hash"]
            assert digest in allowed, f"spend {spend['name']}: valid output hash not allowed"
            raw = serialize_tx(
                NODE_TRANSACTION_VERSION,
                [(prev_txid, vout, unlock, NODE_SEQUENCE)],
                outputs,
                NODE_LOCK_TIME,
            )
            assert raw.hex() == valid["transaction_hex"]
            assert len(raw) == valid["transaction_size"]
            assert txid_display(raw) == valid["txid"]
            if "rate_per_kb" in valid:
                rate = int(valid["rate_per_kb"])
                amounts = [int(item) for item in spend["payee_amounts_satoshis"]]
                sizes = [len(serialize_output(0, script_bytes)) for _, script_bytes in outputs]
                other = len(raw) - sum(sizes)
                shared = ceil_div(other * rate, 1000 * output_count)
                payee_fees = [
                    ceil_div(size * rate, 1000) + shared for size in sizes
                ]
                assert valid["shared_fee_satoshis"] == shared
                assert valid["payee_fees_satoshis"] == payee_fees
                expected_outputs = [
                    amount - fee for amount, fee in zip(amounts, payee_fees)
                ]
                assert [item[0] for item in outputs] == expected_outputs
                root_fee = value - sum(item[0] for item in outputs)
                assert valid["root_fee_satoshis"] == root_fee
                assert valid["rounding_excess_satoshis"] == root_fee - ceil_div(
                    len(raw) * rate, 1000
                )
                assert 0 <= valid["rounding_excess_satoshis"] < output_count
            valid_sums.append(sum(item[0] for item in outputs))
        invalid = spend["invalid_spend"]
        bad_outputs = outputs_from_json(invalid["outputs"])
        assert len(bad_outputs) == output_count
        bad_digest = outputs_hash(bad_outputs)
        assert bad_digest.hex() == invalid["outputs_hash"]
        assert bad_digest not in allowed
        bad_raw = serialize_tx(
            NODE_TRANSACTION_VERSION,
            [(prev_txid, vout, unlock, NODE_SEQUENCE)],
            bad_outputs,
            NODE_LOCK_TIME,
        )
        assert bad_raw.hex() == invalid["transaction_hex"]
        assert txid_display(bad_raw) == invalid["txid"]
        assert sum(item[0] for item in bad_outputs) == valid_sums[0]
        assert bad_raw.hex() != spend["valid_spends"][0]["transaction_hex"]

    return len(nodes)


def writes_ascii(text: str) -> bool:
    return all(ord(ch) < 128 for ch in text)


def main() -> int:
    parser = argparse.ArgumentParser(description="Verify CHIP-2026-12 covenant vectors")
    parser.add_argument(
        "--generate",
        action="store_true",
        help="Regenerate vectors.json from the reference template builder",
    )
    args = parser.parse_args()

    covenant_dir = pathlib.Path(__file__).resolve().parent
    vectors_path = covenant_dir / "vectors.json"
    template_path = covenant_dir / "tree_node.cashasm"

    vectors = build_vectors()
    if args.generate:
        payload = json.dumps(vectors, indent=2) + "\n"
        if not writes_ascii(payload):
            raise AssertionError("vectors.json contains non-ASCII characters")
        vectors_path.write_text(payload, encoding="utf-8")
        print(f"Generated covenant vectors -> {vectors_path}")

    if not vectors_path.exists():
        print(f"Missing {vectors_path}; run with --generate first", file=sys.stderr)
        return 1

    loaded = json.loads(vectors_path.read_text(encoding="utf-8"))
    if loaded != vectors:
        raise AssertionError(
            "covenant/vectors.json differs from the reference builder; run with --generate"
        )
    node_count = verify_vectors(loaded)
    assert template_path.exists(), "missing covenant/tree_node.cashasm"
    assert writes_ascii(template_path.read_text(encoding="utf-8"))
    assert writes_ascii(vectors_path.read_text(encoding="utf-8"))
    print(
        f"OK: {node_count} covenant node vectors, "
        f"{len(loaded['spend_vectors'])} spend vectors, "
        f"{len(loaded['output_hash_vectors'])} output-hash vectors verified, template and vectors pure ASCII."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
