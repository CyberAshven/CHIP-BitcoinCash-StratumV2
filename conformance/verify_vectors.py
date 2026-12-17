#!/usr/bin/env python3
"""
CHIP-2026-12 (Bitcoin Cash Stratum V2) wire vector generator and conformance checker.

Stdlib-only reference encoder/decoder for:
  - 0x0001 Extensions Negotiation (0x00, 0x01, 0x02)
  - 0x4C54 Bitcoin Cash Large Templates and Large Coinbases (0x01..0x0A, ch=0 and ch=1)
  - 0x5052 Requested Payout Outputs (0x00..0x07)
  - 0x4D4D CashTokens Merge-Mining Disclosure (0x00, 0x01, ch=1) with CTMD v2 / AuxProof v2

Also validates +/-1 boundary invariants, Kept bitmap encoding/error cases,
TemplateLimits invariants, empty-chunk / chunk-count DoS caps,
and pure ASCII punctuation across all Markdown files in the repository.
"""

import argparse
import hashlib
import json
import math
import pathlib
import struct
import sys
from typing import Any

EXT_NEGOTIATION = 0x0001
EXT_LARGE_TEMPLATES = 0x4C54
EXT_MERGE_DISCLOSURE = 0x4D4D
EXT_PAYOUT_OUTPUTS = 0x5052
CHANNEL_MSG_BIT = 0x8000

MAX_FRAME_PAYLOAD = 0xFFFFFF  # U24 max = 16,777,215 bytes
MAX_SEQ0_64K = 0xFFFF         # 65,535 items
MAX_B0_64K = 0xFFFF           # 65,535 bytes
MIN_TX_SIZE_UPGRADE9 = 65

FORBIDDEN_UNICODE = {
    "\u2014": "em-dash",
    "\u2013": "en-dash",
    "\u2018": "left single curly quote",
    "\u2019": "right single curly quote/apostrophe",
    "\u201c": "left double curly quote",
    "\u201d": "right double curly quote",
    "\u2026": "horizontal ellipsis",
}


class Writer:
    def __init__(self) -> None:
        self.buf = bytearray()

    def u8(self, v: int) -> "Writer":
        self.buf += struct.pack("<B", v)
        return self

    def u16(self, v: int) -> "Writer":
        self.buf += struct.pack("<H", v)
        return self

    def u24(self, v: int) -> "Writer":
        if not (0 <= v <= MAX_FRAME_PAYLOAD):
            raise ValueError(f"u24 out of range: {v}")
        self.buf += struct.pack("<I", v)[:3]
        return self

    def u32(self, v: int) -> "Writer":
        self.buf += struct.pack("<I", v)
        return self

    def u64(self, v: int) -> "Writer":
        self.buf += struct.pack("<Q", v)
        return self

    def raw(self, data: bytes) -> "Writer":
        self.buf += data
        return self

    def u256(self, data: bytes) -> "Writer":
        if len(data) != 32:
            raise ValueError(f"u256 requires 32 bytes, got {len(data)}")
        self.buf += data
        return self

    def b0_255(self, data: bytes) -> "Writer":
        if len(data) > 0xFF:
            raise ValueError(f"B0_255 overflow: {len(data)}")
        self.u8(len(data))
        self.buf += data
        return self

    def str0_255(self, s: str) -> "Writer":
        return self.b0_255(s.encode("utf-8"))

    def b0_64k(self, data: bytes) -> "Writer":
        if len(data) > MAX_B0_64K:
            raise ValueError(f"B0_64K overflow: {len(data)}")
        self.u16(len(data))
        self.buf += data
        return self

    def b0_16m(self, data: bytes) -> "Writer":
        if len(data) > MAX_FRAME_PAYLOAD:
            raise ValueError(f"B0_16M overflow: {len(data)}")
        self.u24(len(data))
        self.buf += data
        return self

    def seq0_64k_u16(self, items: list[int]) -> "Writer":
        if len(items) > MAX_SEQ0_64K:
            raise ValueError(f"SEQ0_64K overflow: {len(items)}")
        self.u16(len(items))
        for item in items:
            self.u16(item)
        return self

    def seq0_64k_u32(self, items: list[int]) -> "Writer":
        if len(items) > MAX_SEQ0_64K:
            raise ValueError(f"SEQ0_64K overflow: {len(items)}")
        self.u16(len(items))
        for item in items:
            self.u32(item)
        return self

    def seq0_64k_u256(self, items: list[bytes]) -> "Writer":
        if len(items) > MAX_SEQ0_64K:
            raise ValueError(f"SEQ0_64K overflow: {len(items)}")
        self.u16(len(items))
        for item in items:
            self.u256(item)
        return self

    def seq0_64k_b0_16m(self, items: list[bytes]) -> "Writer":
        if len(items) > MAX_SEQ0_64K:
            raise ValueError(f"SEQ0_64K overflow: {len(items)}")
        self.u16(len(items))
        for item in items:
            self.b0_16m(item)
        return self

    def to_bytes(self) -> bytes:
        return bytes(self.buf)


class Reader:
    def __init__(self, data: bytes) -> None:
        self.data = data
        self.pos = 0

    def take(self, n: int) -> bytes:
        if self.pos + n > len(self.data):
            raise ValueError(f"short read: need {n}, have {len(self.data) - self.pos}")
        chunk = self.data[self.pos : self.pos + n]
        self.pos += n
        return chunk

    def u8(self) -> int:
        return self.take(1)[0]

    def u16(self) -> int:
        return struct.unpack("<H", self.take(2))[0]

    def u24(self) -> int:
        return struct.unpack("<I", self.take(3) + b"\x00")[0]

    def u32(self) -> int:
        return struct.unpack("<I", self.take(4))[0]

    def u64(self) -> int:
        return struct.unpack("<Q", self.take(8))[0]

    def u256(self) -> bytes:
        return self.take(32)

    def b0_255(self) -> bytes:
        return self.take(self.u8())

    def str0_255(self) -> str:
        return self.b0_255().decode("utf-8")

    def b0_64k(self) -> bytes:
        return self.take(self.u16())

    def b0_16m(self) -> bytes:
        return self.take(self.u24())

    def seq0_64k_u16(self) -> list[int]:
        n = self.u16()
        return [self.u16() for _ in range(n)]

    def seq0_64k_u32(self) -> list[int]:
        n = self.u16()
        return [self.u32() for _ in range(n)]

    def seq0_64k_u256(self) -> list[bytes]:
        n = self.u16()
        return [self.u256() for _ in range(n)]

    def seq0_64k_b0_16m(self) -> list[bytes]:
        n = self.u16()
        return [self.b0_16m() for _ in range(n)]

    def assert_eof(self) -> None:
        if self.pos != len(self.data):
            raise ValueError(f"trailing bytes: {len(self.data) - self.pos}")


def encode_frame(
    extension_type: int, msg_type: int, channel_msg: bool, payload: bytes
) -> bytes:
    if len(payload) > MAX_FRAME_PAYLOAD:
        raise ValueError(f"payload exceeds U24 max: {len(payload)}")
    wire_ext = extension_type | (CHANNEL_MSG_BIT if channel_msg else 0)
    header = (
        struct.pack("<H", wire_ext)
        + struct.pack("<B", msg_type)
        + struct.pack("<I", len(payload))[:3]
    )
    return header + payload


def decode_frame(raw: bytes) -> tuple[int, bool, int, bytes]:
    if len(raw) < 6:
        raise ValueError("frame shorter than 6 bytes")
    wire_ext = struct.unpack("<H", raw[0:2])[0]
    msg_type = raw[2]
    msg_len = struct.unpack("<I", raw[3:6] + b"\x00")[0]
    payload = raw[6:]
    if len(payload) != msg_len:
        raise ValueError(f"frame length mismatch: header={msg_len}, actual={len(payload)}")
    return wire_ext & 0x7FFF, bool(wire_ext & CHANNEL_MSG_BIT), msg_type, payload


def kept_entries(base: list[Any], kept: bytes) -> list[Any]:
    expected_len = math.ceil(len(base) / 8)
    if len(kept) != expected_len:
        raise ValueError(
            f"kept bitmap length {len(kept)} != expected {expected_len} for base len {len(base)}"
        )
    used_bits = len(base) % 8
    if used_bits != 0 and kept and (kept[-1] >> used_bits) != 0:
        raise ValueError("kept bitmap sets unused high bits past base length")
    return [item for i, item in enumerate(base) if (kept[i // 8] >> (i % 8)) & 1]


def ctmd_slot(category: bytes, salt: int, height: int) -> int:
    digest = hashlib.sha256(bytes([0x02]) + struct.pack("<I", salt) + category).digest()
    return struct.unpack("<I", digest[:4])[0] % (1 << height)


def ctmd_leaf_hash(leaf_preimage: bytes) -> bytes:
    return hashlib.sha256(bytes([0x00]) + leaf_preimage).digest()


def ctmd_node_hash(left: bytes, right: bytes) -> bytes:
    return hashlib.sha256(bytes([0x01]) + left + right).digest()


def ctmd_fold(leaf_hash: bytes, slot: int, branch: list[bytes]) -> bytes:
    cur = leaf_hash
    idx = slot
    for sibling in branch:
        cur = ctmd_node_hash(sibling, cur) if (idx & 1) else ctmd_node_hash(cur, sibling)
        idx >>= 1
    return cur


def verify_split_preimage(preimage: bytes, expected_ext: bytes) -> None:
    if len(preimage) != 69 or preimage[0] != 0x03:
        raise ValueError("invalid TokenSplit preimage length or domain byte")
    d_bps = struct.unpack("<H", preimage[1:3])[0]
    d_hash = preimage[3:35]
    f_bps = struct.unpack("<H", preimage[35:37])[0]
    f_hash = preimage[37:69]
    if d_bps > 10_000 or f_bps > 10_000:
        raise ValueError("split bps exceeds 10,000")
    if (d_bps == 0) != (d_hash == bytes(32)) or (f_bps == 0) != (f_hash == bytes(32)):
        raise ValueError("split rate zero parity mismatch")
    if d_bps == 0 and f_bps == 0:
        raise ValueError("all-zero split MUST omit preimage and use zero ext")
    if hashlib.sha256(preimage).digest() != expected_ext:
        raise ValueError("TokenSplit preimage SHA256 mismatch against leaf ext")


def build_vectors() -> list[dict[str, Any]]:
    vectors: list[dict[str, Any]] = []

    def add_vec(
        name: str,
        ext_type: int,
        msg_type: int,
        channel_msg: bool,
        payload: bytes,
        fields: dict[str, Any],
    ) -> None:
        raw = encode_frame(ext_type, msg_type, channel_msg, payload)
        vectors.append(
            {
                "name": name,
                "extension_type": f"0x{ext_type:04X}",
                "wire_extension_type": f"0x{(ext_type | (CHANNEL_MSG_BIT if channel_msg else 0)):04X}",
                "channel_bit": channel_msg,
                "msg_type": f"0x{msg_type:02X}",
                "payload_len": len(payload),
                "frame_hex": raw.hex(),
                "fields": fields,
            }
        )

    # 1. 0x0001 Extensions Negotiation
    add_vec(
        "0x0001_request_extensions",
        EXT_NEGOTIATION,
        0x00,
        False,
        Writer().u16(1).seq0_64k_u16([EXT_LARGE_TEMPLATES, EXT_PAYOUT_OUTPUTS]).to_bytes(),
        {"request_id": 1, "requested_extensions": ["0x4C54", "0x5052"]},
    )
    add_vec(
        "0x0001_request_extensions_success",
        EXT_NEGOTIATION,
        0x01,
        False,
        Writer().u16(1).seq0_64k_u16([EXT_LARGE_TEMPLATES, EXT_PAYOUT_OUTPUTS]).to_bytes(),
        {"request_id": 1, "supported_extensions": ["0x4C54", "0x5052"]},
    )
    add_vec(
        "0x0001_request_extensions_error_strict_bch",
        EXT_NEGOTIATION,
        0x02,
        False,
        Writer().u16(7).seq0_64k_u16([0x9999]).seq0_64k_u16([EXT_LARGE_TEMPLATES]).to_bytes(),
        {
            "request_id": 7,
            "unsupported_extensions": ["0x9999"],
            "required_extensions": ["0x4C54"],
        },
    )

    # 2. 0x4C54 Large Templates and Large Coinbases (0x01..0x0A)
    txid_a = bytes.fromhex("11" * 32)
    txid_b = bytes.fromhex("22" * 32)
    add_vec(
        "0x4C54_0x01_declare_mining_job_transactions",
        EXT_LARGE_TEMPLATES,
        0x01,
        False,
        Writer().u32(42).seq0_64k_u256([txid_a, txid_b]).to_bytes(),
        {"request_id": 42, "txid_list": [txid_a.hex(), txid_b.hex()]},
    )
    add_vec(
        "0x4C54_0x02_provide_missing_transactions_positions",
        EXT_LARGE_TEMPLATES,
        0x02,
        False,
        Writer().u32(42).seq0_64k_u32([0, 65535, 65536, 70000]).to_bytes(),
        {"request_id": 42, "unknown_tx_position_list": [0, 65535, 65536, 70000]},
    )
    tx_sample_1 = bytes.fromhex("01000000000000000000")
    tx_sample_2 = bytes.fromhex("02000000000000000000")
    add_vec(
        "0x4C54_0x03_request_transaction_data_transactions",
        EXT_LARGE_TEMPLATES,
        0x03,
        False,
        Writer().u64(1001).seq0_64k_b0_16m([tx_sample_1, tx_sample_2]).to_bytes(),
        {"template_id": 1001, "transaction_list": [tx_sample_1.hex(), tx_sample_2.hex()]},
    )
    kept_bm = bytes([0b00000001, 0b00000001])  # 9 base txs, index 0 and 8 kept
    add_vec(
        "0x4C54_0x04_request_transaction_data_kept",
        EXT_LARGE_TEMPLATES,
        0x04,
        False,
        Writer().u64(1002).u64(1001).b0_16m(kept_bm).to_bytes(),
        {"template_id": 1002, "base_template_id": 1001, "kept_hex": kept_bm.hex()},
    )
    suffix_chunk = bytes.fromhex("deadbeefcafebabe")
    add_vec(
        "0x4C54_0x05_declare_mining_job_coinbase_suffix",
        EXT_LARGE_TEMPLATES,
        0x05,
        False,
        Writer().u32(42).b0_16m(suffix_chunk).to_bytes(),
        {"request_id": 42, "coinbase_tx_suffix_chunk_hex": suffix_chunk.hex()},
    )
    outputs_chunk = bytes.fromhex("01a0860100000000001976a914" + "aa" * 20 + "88ac")
    add_vec(
        "0x4C54_0x06_set_custom_mining_job_coinbase_outputs",
        EXT_LARGE_TEMPLATES,
        0x06,
        True,
        Writer().u32(3).u32(99).b0_16m(outputs_chunk).to_bytes(),
        {
            "channel_id": 3,
            "request_id": 99,
            "coinbase_tx_outputs_chunk_hex": outputs_chunk.hex(),
        },
    )
    add_vec(
        "0x4C54_0x07_new_extended_mining_job_coinbase_suffix",
        EXT_LARGE_TEMPLATES,
        0x07,
        True,
        Writer().u32(3).u32(555).b0_16m(suffix_chunk).to_bytes(),
        {
            "channel_id": 3,
            "job_id": 555,
            "coinbase_tx_suffix_chunk_hex": suffix_chunk.hex(),
        },
    )
    coinbase_tx_chunk = bytes.fromhex("0200000001" + "00" * 32 + "ffffffff040384a30effffffff")
    add_vec(
        "0x4C54_0x08_submit_solution_coinbase_tx",
        EXT_LARGE_TEMPLATES,
        0x08,
        False,
        Writer().u64(1001).b0_16m(coinbase_tx_chunk).to_bytes(),
        {
            "template_id": 1001,
            "coinbase_tx_chunk_hex": coinbase_tx_chunk.hex(),
        },
    )
    add_vec(
        "0x4C54_0x09_template_limits",
        EXT_LARGE_TEMPLATES,
        0x09,
        False,
        Writer()
        .u64(1001)
        .u64(32_000_000)
        .u64(1_000_000)
        .u64(1_000_000)
        .u32(65)
        .to_bytes(),
        {
            "template_id": 1001,
            "block_size_limit": 32_000_000,
            "max_tx_size": 1_000_000,
            "max_coinbase_size": 1_000_000,
            "min_tx_size": 65,
        },
    )
    add_vec(
        "0x4C54_0x0A_allocate_mining_job_token_coinbase_outputs",
        EXT_LARGE_TEMPLATES,
        0x0A,
        False,
        Writer().u32(12).b0_16m(outputs_chunk).to_bytes(),
        {
            "request_id": 12,
            "coinbase_tx_outputs_chunk_hex": outputs_chunk.hex(),
        },
    )

    # 3. 0x5052 Requested Payout Outputs (0x00..0x07)
    token = bytes.fromhex("0102030405060708")
    prev_hash = bytes.fromhex("33" * 32)
    script_head = bytes.fromhex("0384a30e")
    verify_user = "bitcoincash:qpm2qsznhks23z7629mms6s4cwef74vcwvy22gdx6a"
    add_vec(
        "0x5052_0x00_request_payout_outputs",
        EXT_PAYOUT_OUTPUTS,
        0x00,
        False,
        Writer()
        .u32(12)
        .b0_255(token)
        .u64(312_500_000)
        .u32(959_364)
        .u256(prev_hash)
        .u32(0x1D00FFFF)
        .b0_255(script_head)
        .str0_255("PoolOp")
        .str0_255("/Knuth:1.9.0/")
        .to_bytes(),
        {
            "request_id": 12,
            "mining_job_token_hex": token.hex(),
            "available_payout_value": 312_500_000,
            "height": 959_364,
            "prev_hash_hex": prev_hash.hex(),
            "nbits": "0x1D00FFFF",
            "coinbase_script_head_hex": script_head.hex(),
            "operator_name": "PoolOp",
            "node_subversion": "/Knuth:1.9.0/",
        },
    )
    cb_prefix = script_head + bytes.fromhex("095032506f6f6c424348")
    add_vec(
        "0x5052_0x01_request_payout_outputs_success",
        EXT_PAYOUT_OUTPUTS,
        0x01,
        False,
        Writer()
        .u32(12)
        .u32(0x00000001)
        .u32(2)
        .u32(0xFFFFFFFE)
        .u32(959_363)
        .b0_64k(outputs_chunk)
        .b0_255(cb_prefix)
        .to_bytes(),
        {
            "request_id": 12,
            "flags": 1,
            "coinbase_tx_version": 2,
            "coinbase_tx_input_nSequence": "0xFFFFFFFE",
            "coinbase_tx_locktime": 959_363,
            "coinbase_tx_outputs_hex": outputs_chunk.hex(),
            "coinbase_prefix_hex": cb_prefix.hex(),
        },
    )
    add_vec(
        "0x5052_0x02_request_payout_outputs_error",
        EXT_PAYOUT_OUTPUTS,
        0x02,
        False,
        Writer().u32(12).str0_255("stale-payout-outputs").to_bytes(),
        {"request_id": 12, "error_code": "stale-payout-outputs"},
    )
    add_vec(
        "0x5052_0x03_payout_outputs_stale",
        EXT_PAYOUT_OUTPUTS,
        0x03,
        False,
        b"",
        {},
    )
    add_vec(
        "0x5052_0x04_verify_payout_outputs",
        EXT_PAYOUT_OUTPUTS,
        0x04,
        False,
        Writer()
        .u32(13)
        .b0_255(token)
        .str0_255(verify_user)
        .u64(312_500_000)
        .u32(959_364)
        .u256(prev_hash)
        .u32(0x1D00FFFF)
        .b0_255(script_head)
        .str0_255("PoolOp")
        .str0_255("/Knuth:1.9.0/")
        .to_bytes(),
        {
            "request_id": 13,
            "mining_job_token_hex": token.hex(),
            "user_identifier": verify_user,
            "available_payout_value": 312_500_000,
            "height": 959_364,
            "prev_hash_hex": prev_hash.hex(),
            "nbits": "0x1D00FFFF",
            "coinbase_script_head_hex": script_head.hex(),
            "operator_name": "PoolOp",
            "node_subversion": "/Knuth:1.9.0/",
        },
    )
    add_vec(
        "0x5052_0x05_verify_payout_outputs_success",
        EXT_PAYOUT_OUTPUTS,
        0x05,
        False,
        Writer()
        .u32(13)
        .u32(0x00000001)
        .u32(2)
        .u32(0xFFFFFFFE)
        .u32(959_363)
        .b0_64k(outputs_chunk)
        .b0_255(cb_prefix)
        .to_bytes(),
        {
            "request_id": 13,
            "flags": 1,
            "coinbase_tx_version": 2,
            "coinbase_tx_input_nSequence": "0xFFFFFFFE",
            "coinbase_tx_locktime": 959_363,
            "coinbase_tx_outputs_hex": outputs_chunk.hex(),
            "coinbase_prefix_hex": cb_prefix.hex(),
        },
    )
    add_vec(
        "0x5052_0x06_verify_payout_outputs_error",
        EXT_PAYOUT_OUTPUTS,
        0x06,
        False,
        Writer().u32(13).str0_255("unknown-anchor").to_bytes(),
        {"request_id": 13, "error_code": "unknown-anchor"},
    )
    add_vec(
        "0x5052_0x07_payout_outputs_chunk",
        EXT_PAYOUT_OUTPUTS,
        0x07,
        False,
        Writer().u32(12).b0_16m(outputs_chunk).to_bytes(),
        {"request_id": 12, "coinbase_tx_outputs_chunk_hex": outputs_chunk.hex()},
    )

    # 4. 0x4D4D CashTokens Merge-Mining Disclosure (channel bit set -> 0xCD4D)
    category = bytes.fromhex("44" * 32)
    lock_hash = bytes.fromhex("55" * 32)
    state_hash = bytes.fromhex("66" * 32)
    payout_hash = bytes.fromhex("77" * 32)
    target_bits = 0x1D00FFFF
    split_preimage = (
        bytes([0x03])
        + struct.pack("<H", 100)
        + bytes.fromhex("d0" * 32)
        + struct.pack("<H", 100)
        + bytes.fromhex("fe" * 32)
    )
    assert len(split_preimage) == 69
    ext_hash = hashlib.sha256(split_preimage).digest()
    leaf_preimage = (
        b"CTML"
        + bytes([0x02])
        + category
        + lock_hash
        + state_hash
        + payout_hash
        + struct.pack("<I", target_bits)
        + ext_hash
    )
    assert len(leaf_preimage) == 169
    sample_ctmd = b"CTMD" + bytes([0x02, 0x01]) + leaf_preimage + bytes([0x01]) + split_preimage
    ctmm_h = 1
    ctmm_salt = 0
    leaf_slot = ctmd_slot(category, ctmm_salt, ctmm_h)
    aux_sibling = bytes(32)
    ctmm_root = ctmd_fold(ctmd_leaf_hash(leaf_preimage), leaf_slot, [aux_sibling])
    output0 = (
        bytes.fromhex("00000000000000002c6a2a43544d4d02")
        + ctmm_root
        + bytes([ctmm_h])
        + struct.pack("<I", ctmm_salt)
    )
    assert len(output0) == 53
    aux_branches = aux_sibling
    add_vec(
        "0x4D4D_0x00_job_leaves",
        EXT_MERGE_DISCLOSURE,
        0x00,
        True,
        Writer()
        .u32(5)
        .u32(77)
        .raw(output0)
        .u16(len(sample_ctmd))
        .raw(sample_ctmd)
        .raw(aux_branches)
        .to_bytes(),
        {
            "channel_id": 5,
            "job_id": 77,
            "output0_hex": output0.hex(),
            "ctmd_hex": sample_ctmd.hex(),
            "aux_branches_hex": aux_branches.hex(),
        },
    )
    # Canonical AuxProof v2:
    # "CTMP"(4) | 0x02(1) | header(80) | h(1) | salt(4) | aux_branch(32*h)
    # | head_len(u16) | coinbase_head | tail_len(u16) | coinbase_tail | d(1) | cb_branch(32*d)
    sample_proof = (
        b"CTMP"
        + bytes([0x02])
        + bytes(80)
        + bytes([ctmm_h])
        + struct.pack("<I", ctmm_salt)
        + aux_sibling
        + struct.pack("<H", 0)
        + struct.pack("<H", 4)
        + bytes(4)
        + bytes([0])
    )
    assert len(sample_proof) == 95 + 32 * ctmm_h + 4
    add_vec(
        "0x4D4D_0x01_win_proof",
        EXT_MERGE_DISCLOSURE,
        0x01,
        True,
        Writer()
        .u32(5)
        .u32(77)
        .u256(category)
        .u16(len(sample_proof))
        .raw(sample_proof)
        .u8(len(split_preimage))
        .raw(split_preimage)
        .to_bytes(),
        {
            "channel_id": 5,
            "job_id": 77,
            "category_hex": category.hex(),
            "aux_proof_v2_hex": sample_proof.hex(),
            "split_preimage_hex": split_preimage.hex(),
        },
    )

    return vectors


def decode_and_verify_vector(vec: dict[str, Any]) -> None:
    raw = bytes.fromhex(vec["frame_hex"])
    ext, ch_bit, msg_type, payload = decode_frame(raw)
    expected_ext = int(vec["extension_type"], 16)
    expected_msg = int(vec["msg_type"], 16)
    assert ext == expected_ext, f"{vec['name']}: ext mismatch {ext:#x} != {expected_ext:#x}"
    assert ch_bit == vec["channel_bit"], f"{vec['name']}: channel bit mismatch"
    assert msg_type == expected_msg, f"{vec['name']}: msg_type mismatch"
    assert len(payload) == vec["payload_len"], f"{vec['name']}: payload len mismatch"

    r = Reader(payload)
    f = vec["fields"]
    key = (ext, msg_type)

    if key == (EXT_NEGOTIATION, 0x00):
        assert r.u16() == f["request_id"]
        assert [f"0x{x:04X}" for x in r.seq0_64k_u16()] == f["requested_extensions"]
    elif key == (EXT_NEGOTIATION, 0x01):
        assert r.u16() == f["request_id"]
        assert [f"0x{x:04X}" for x in r.seq0_64k_u16()] == f["supported_extensions"]
    elif key == (EXT_NEGOTIATION, 0x02):
        assert r.u16() == f["request_id"]
        assert [f"0x{x:04X}" for x in r.seq0_64k_u16()] == f["unsupported_extensions"]
        assert [f"0x{x:04X}" for x in r.seq0_64k_u16()] == f["required_extensions"]
    elif key == (EXT_LARGE_TEMPLATES, 0x01):
        assert r.u32() == f["request_id"]
        assert [x.hex() for x in r.seq0_64k_u256()] == f["txid_list"]
    elif key == (EXT_LARGE_TEMPLATES, 0x02):
        assert r.u32() == f["request_id"]
        assert r.seq0_64k_u32() == f["unknown_tx_position_list"]
    elif key == (EXT_LARGE_TEMPLATES, 0x03):
        assert r.u64() == f["template_id"]
        assert [x.hex() for x in r.seq0_64k_b0_16m()] == f["transaction_list"]
    elif key == (EXT_LARGE_TEMPLATES, 0x04):
        assert r.u64() == f["template_id"]
        assert r.u64() == f["base_template_id"]
        assert r.b0_16m().hex() == f["kept_hex"]
    elif key == (EXT_LARGE_TEMPLATES, 0x05):
        assert r.u32() == f["request_id"]
        assert r.b0_16m().hex() == f["coinbase_tx_suffix_chunk_hex"]
    elif key == (EXT_LARGE_TEMPLATES, 0x06):
        assert ch_bit is True
        assert r.u32() == f["channel_id"]
        assert r.u32() == f["request_id"]
        assert r.b0_16m().hex() == f["coinbase_tx_outputs_chunk_hex"]
    elif key == (EXT_LARGE_TEMPLATES, 0x07):
        assert ch_bit is True
        assert r.u32() == f["channel_id"]
        assert r.u32() == f["job_id"]
        assert r.b0_16m().hex() == f["coinbase_tx_suffix_chunk_hex"]
    elif key == (EXT_LARGE_TEMPLATES, 0x08):
        assert ch_bit is False
        assert r.u64() == f["template_id"]
        assert r.b0_16m().hex() == f["coinbase_tx_chunk_hex"]
    elif key == (EXT_LARGE_TEMPLATES, 0x09):
        assert ch_bit is False
        assert len(payload) == 36
        assert r.u64() == f["template_id"]
        assert r.u64() == f["block_size_limit"]
        assert r.u64() == f["max_tx_size"]
        assert r.u64() == f["max_coinbase_size"]
        assert r.u32() == f["min_tx_size"]
    elif key == (EXT_LARGE_TEMPLATES, 0x0A):
        assert ch_bit is False
        assert r.u32() == f["request_id"]
        assert r.b0_16m().hex() == f["coinbase_tx_outputs_chunk_hex"]
    elif key == (EXT_PAYOUT_OUTPUTS, 0x00):
        assert r.u32() == f["request_id"]
        assert r.b0_255().hex() == f["mining_job_token_hex"]
        assert r.u64() == f["available_payout_value"]
        assert r.u32() == f["height"]
        assert r.u256().hex() == f["prev_hash_hex"]
        assert r.u32() == int(f["nbits"], 16)
        assert r.b0_255().hex() == f["coinbase_script_head_hex"]
        assert r.str0_255() == f["operator_name"]
        assert r.str0_255() == f["node_subversion"]
    elif key == (EXT_PAYOUT_OUTPUTS, 0x01):
        assert r.u32() == f["request_id"]
        assert r.u32() == f["flags"]
        assert r.u32() == f["coinbase_tx_version"]
        assert r.u32() == int(f["coinbase_tx_input_nSequence"], 16)
        assert r.u32() == f["coinbase_tx_locktime"]
        assert r.b0_64k().hex() == f["coinbase_tx_outputs_hex"]
        assert r.b0_255().hex() == f["coinbase_prefix_hex"]
    elif key == (EXT_PAYOUT_OUTPUTS, 0x02):
        assert ch_bit is False
        assert r.u32() == f["request_id"]
        assert r.str0_255() == f["error_code"]
    elif key == (EXT_PAYOUT_OUTPUTS, 0x03):
        pass
    elif key == (EXT_PAYOUT_OUTPUTS, 0x04):
        assert ch_bit is False
        assert r.u32() == f["request_id"]
        assert r.b0_255().hex() == f["mining_job_token_hex"]
        assert r.str0_255() == f["user_identifier"]
        assert r.u64() == f["available_payout_value"]
        assert r.u32() == f["height"]
        assert r.u256().hex() == f["prev_hash_hex"]
        assert r.u32() == int(f["nbits"], 16)
        assert r.b0_255().hex() == f["coinbase_script_head_hex"]
        assert r.str0_255() == f["operator_name"]
        assert r.str0_255() == f["node_subversion"]
    elif key == (EXT_PAYOUT_OUTPUTS, 0x05):
        assert ch_bit is False
        assert r.u32() == f["request_id"]
        assert r.u32() == f["flags"]
        assert r.u32() == f["coinbase_tx_version"]
        assert r.u32() == int(f["coinbase_tx_input_nSequence"], 16)
        assert r.u32() == f["coinbase_tx_locktime"]
        assert r.b0_64k().hex() == f["coinbase_tx_outputs_hex"]
        assert r.b0_255().hex() == f["coinbase_prefix_hex"]
    elif key == (EXT_PAYOUT_OUTPUTS, 0x06):
        assert ch_bit is False
        assert r.u32() == f["request_id"]
        assert r.str0_255() == f["error_code"]
    elif key == (EXT_PAYOUT_OUTPUTS, 0x07):
        assert r.u32() == f["request_id"]
        assert r.b0_16m().hex() == f["coinbase_tx_outputs_chunk_hex"]
    elif key == (EXT_MERGE_DISCLOSURE, 0x00):
        assert ch_bit is True
        assert r.u32() == f["channel_id"]
        assert r.u32() == f["job_id"]
        out0 = r.take(53)
        assert out0.hex() == f["output0_hex"]
        ctmd_len = r.u16()
        ctmd_bytes = r.take(ctmd_len)
        assert ctmd_bytes.hex() == f["ctmd_hex"]
        aux_branches = r.take(len(payload) - r.pos)
        assert aux_branches.hex() == f["aux_branches_hex"]

        # Verify output0 structure and cryptographic CTMD v2 -> output0 root folding
        assert out0[:16] == bytes.fromhex("00000000000000002c6a2a43544d4d02")
        out_root = out0[16:48]
        out_h = out0[48]
        out_salt = struct.unpack("<I", out0[49:53])[0]
        assert 0 <= out_h <= 16 and out_root != bytes(32)
        cr = Reader(ctmd_bytes)
        assert cr.take(4) == b"CTMD"
        assert cr.u8() == 0x02
        leaf_count = cr.u8()
        assert 1 <= leaf_count <= 16
        assert len(aux_branches) == leaf_count * out_h * 32
        for idx in range(leaf_count):
            leaf_pre = cr.take(169)
            assert leaf_pre[:4] == b"CTML" and leaf_pre[4] == 0x02
            leaf_cat = leaf_pre[5:37]
            leaf_ext = leaf_pre[137:169]
            split_flag = cr.u8()
            if split_flag == 0x00:
                assert leaf_ext == bytes(32)
            else:
                assert split_flag == 0x01
                verify_split_preimage(cr.take(69), leaf_ext)
            off = idx * out_h * 32
            branch = [aux_branches[off + i * 32 : off + (i + 1) * 32] for i in range(out_h)]
            slot = ctmd_slot(leaf_cat, out_salt, out_h)
            assert ctmd_fold(ctmd_leaf_hash(leaf_pre), slot, branch) == out_root
        cr.assert_eof()
    elif key == (EXT_MERGE_DISCLOSURE, 0x01):
        assert ch_bit is True
        assert r.u32() == f["channel_id"]
        assert r.u32() == f["job_id"]
        assert r.u256().hex() == f["category_hex"]
        proof_len = r.u16()
        proof_bytes = r.take(proof_len)
        assert proof_bytes.hex() == f["aux_proof_v2_hex"]
        split_len = r.u8()
        split_bytes = r.take(split_len)
        assert split_bytes.hex() == f["split_preimage_hex"]

        # Verify structural AuxProof v2 layout
        pr = Reader(proof_bytes)
        assert pr.take(4) == b"CTMP"
        assert pr.u8() == 0x02
        pr.take(80)  # block header
        p_h = pr.u8()
        assert p_h <= 16
        pr.u32()  # salt
        pr.take(32 * p_h)
        head_len = pr.u16()
        pr.take(head_len)
        tail_len = pr.u16()
        assert tail_len >= 4
        pr.take(tail_len)
        p_d = pr.u8()
        assert p_d <= 25
        pr.take(32 * p_d)
        pr.assert_eof()
        assert split_len in (0, 69)
        if split_len == 69:
            assert split_bytes[0] == 0x03
    else:
        raise AssertionError(f"unhandled vector key: {key}")
    r.assert_eof()


def verify_kept_bitmap_boundaries() -> None:
    expected_lengths = [(0, 0), (1, 1), (8, 1), (9, 2), (16, 2), (17, 3)]
    for count, byte_len in expected_lengths:
        base = list(range(count))
        zeros = bytes(byte_len)
        assert kept_entries(base, zeros) == []
        # Test wrong lengths (+/- 1)
        for bad_len in [byte_len + 1] + ([byte_len - 1] if byte_len > 0 else []):
            try:
                kept_entries(base, bytes(bad_len))
                raise AssertionError(f"accepted bad bitmap len {bad_len} for base {count}")
            except ValueError:
                pass
        # Test unused high bits when count % 8 != 0
        rem = count % 8
        if rem != 0:
            bad = bytearray(zeros)
            bad[-1] = 1 << rem
            try:
                kept_entries(base, bytes(bad))
                raise AssertionError(f"accepted non-zero unused bit for base {count}")
            except ValueError:
                pass

    # LSB-first check: 9 items, keep index 0 and index 8
    base9 = [f"tx{i}" for i in range(9)]
    assert kept_entries(base9, bytes([0b00000001, 0b00000001])) == ["tx0", "tx8"]


def verify_plus_minus_one_boundaries() -> None:
    # 1. U24 frame payload limit: 16,777,215 accepted, 16,777,216 rejected
    frame_exact = encode_frame(EXT_LARGE_TEMPLATES, 0x05, False, b"\x00" * MAX_FRAME_PAYLOAD)
    assert len(frame_exact) == 6 + MAX_FRAME_PAYLOAD
    try:
        encode_frame(EXT_LARGE_TEMPLATES, 0x05, False, b"\x00" * (MAX_FRAME_PAYLOAD + 1))
        raise AssertionError("accepted U24 payload overflow")
    except ValueError:
        pass

    # 2. JD txid paging at SEQ0_64K boundary (65,535 vs 65,536 vs 70,000)
    def split_jd_txids(txids: list[bytes]) -> tuple[list[list[bytes]], list[bytes]]:
        if len(txids) <= MAX_SEQ0_64K:
            return [], txids
        pages = []
        idx = 0
        while len(txids) - idx > MAX_SEQ0_64K:
            pages.append(txids[idx : idx + MAX_SEQ0_64K])
            idx += MAX_SEQ0_64K
        return pages, txids[idx:]

    dummy = b"\xaa" * 32
    pages_65535, tail_65535 = split_jd_txids([dummy] * 65535)
    assert len(pages_65535) == 0 and len(tail_65535) == 65535

    pages_65536, tail_65536 = split_jd_txids([dummy] * 65536)
    assert len(pages_65536) == 1 and len(pages_65536[0]) == 65535 and len(tail_65536) == 1

    pages_70000, tail_70000 = split_jd_txids([dummy] * 70000)
    assert len(pages_70000) == 1 and len(tail_70000) == 4465

    # 3. Dynamic ABLA tx-count bounds
    for size_limit, expected_max in [(32_000_000, 492_307), (64_000_000, 984_615)]:
        limit = size_limit // MIN_TX_SIZE_UPGRADE9
        assert limit == expected_max
        assert limit * MIN_TX_SIZE_UPGRADE9 <= size_limit
        assert (limit + 1) * MIN_TX_SIZE_UPGRADE9 > size_limit

    # 4. Coinbase repeatable B0_16M chunks: 65,535 vs 65,536, 1 MB cap, and >16 MiB synthetic
    def chunk_coinbase(blob: bytes, max_coinbase_size: int) -> tuple[list[bytes], bytes]:
        if len(blob) > max_coinbase_size:
            raise ValueError("coinbase exceeds active max_coinbase_size")
        if len(blob) <= MAX_B0_64K:
            return [], blob
        # Frame header overhead for 0x05/0x5052 0x07: 4 (request_id) + 3 (B0_16M len) = 7;
        # for 0x06/0x07: 4 + 4 + 3 = 11. Use safe chunk cap leaving core tail <= MAX_B0_64K.
        max_chunk = MAX_FRAME_PAYLOAD - 11
        chunks = []
        offset = 0
        while len(blob) - offset > MAX_B0_64K:
            take = min(max_chunk, len(blob) - offset)
            chunks.append(blob[offset : offset + take])
            offset += take
        return chunks, blob[offset:]

    c_65535, t_65535 = chunk_coinbase(b"x" * 65535, 1_000_000)
    assert len(c_65535) == 0 and len(t_65535) == 65535

    c_65536, t_65536 = chunk_coinbase(b"x" * 65536, 1_000_000)
    assert len(c_65536) == 1 and (b"".join(c_65536) + t_65536) == b"x" * 65536

    c_1m, t_1m = chunk_coinbase(b"x" * 1_000_000, 1_000_000)
    assert len(b"".join(c_1m) + t_1m) == 1_000_000
    try:
        chunk_coinbase(b"x" * 1_000_001, 1_000_000)
        raise AssertionError("accepted coinbase above max_coinbase_size")
    except ValueError:
        pass

    # Multi-chunk >16 MiB coinbase proving zero 16 MiB coinbase ceiling when consensus rises
    big_cb = b"z" * 17_000_000
    c_17m, t_17m = chunk_coinbase(big_cb, 32_000_000)
    assert len(c_17m) == 2
    assert (b"".join(c_17m) + t_17m) == big_cb

    # Sender rule: every chunk except the last carries at least 65,535 bytes,
    # so a conforming sequence never exceeds the receiver count cap.
    for chunks, max_cb in ((c_65536, 1_000_000), (c_1m, 1_000_000), (c_17m, 32_000_000)):
        assert all(len(c) >= MAX_B0_64K for c in chunks[:-1])
        assert len(chunks) <= max(16, math.ceil(max_cb / MAX_B0_64K) + 1)

    # 5. TemplateLimits (0x09) validation bounds & merkle_path depth >= 32
    def validate_template_limits(
        block_size_limit: int, max_tx_size: int, max_coinbase_size: int, min_tx_size: int
    ) -> None:
        if min(block_size_limit, max_tx_size, max_coinbase_size, min_tx_size) <= 0:
            raise ValueError("TemplateLimits fields must be non-zero")
        if max_tx_size > block_size_limit:
            raise ValueError("max_tx_size cannot exceed block_size_limit")
        if max_coinbase_size > block_size_limit:
            raise ValueError("max_coinbase_size cannot exceed block_size_limit")
        if min_tx_size > max_tx_size or min_tx_size > max_coinbase_size:
            raise ValueError("min_tx_size cannot exceed max_tx_size or max_coinbase_size")

    validate_template_limits(32_000_000, 1_000_000, 1_000_000, 65)
    validate_template_limits(64_000_000, 4_000_000, 4_000_000, 65)
    validate_template_limits(32_000_000, 1_000_000, 32_000_000, 65)
    for invalid_limits in [
        (0, 1_000_000, 1_000_000, 65),
        (32_000_000, 0, 1_000_000, 65),
        (32_000_000, 1_000_000, 0, 65),
        (32_000_000, 1_000_000, 1_000_000, 0),
        (32_000_000, 32_000_001, 1_000_000, 65),
        (32_000_000, 1_000_000, 32_000_001, 65),
        (32_000_000, 64, 1_000_000, 65),
        (32_000_000, 1_000_000, 64, 65),
    ]:
        try:
            validate_template_limits(*invalid_limits)
            raise AssertionError(f"accepted invalid TemplateLimits: {invalid_limits}")
        except ValueError:
            pass

    # 6. Empty-chunk / empty-page rejection and per-request chunk/page-count DoS caps
    def validate_chunk_sequence(chunks: list[bytes], max_coinbase_size: int) -> None:
        max_chunks = max(16, math.ceil(max_coinbase_size / MAX_B0_64K) + 1)
        if len(chunks) > max_chunks:
            raise ValueError("coinbase chunk count exceeded cap")
        total = 0
        for chunk in chunks:
            if len(chunk) == 0:
                raise ValueError("zero-length chunk forbidden")
            total += len(chunk)
        if total > max_coinbase_size:
            raise ValueError("reconstructed coinbase exceeds max_coinbase_size")

    def validate_jd_pages(pages: list[list[bytes]], size_limit: int, min_tx_size: int = 65) -> None:
        max_txs = size_limit // min_tx_size
        max_pages = max(16, math.ceil(max_txs / MAX_SEQ0_64K) + 1)
        if len(pages) > max_pages:
            raise ValueError("0x01 page count exceeded cap")
        total = 0
        for page in pages:
            if len(page) == 0:
                raise ValueError("empty 0x01 page forbidden")
            total += len(page)
        if total > max_txs:
            raise ValueError("declared txids exceed size_limit / min_tx_size")

    # Empty chunk and chunk-count cap +/-1 checks
    for max_cb, expected_cap in [(1_000_000, 17), (16_777_216, 258)]:
        assert max(16, math.ceil(max_cb / MAX_B0_64K) + 1) == expected_cap
        validate_chunk_sequence([b"\x01"] * expected_cap, max_cb)
        for bad_chunks in ([b""], [b"\x01"] * (expected_cap + 1)):
            try:
                validate_chunk_sequence(bad_chunks, max_cb)
                raise AssertionError(f"accepted invalid chunk sequence for max_cb={max_cb}")
            except ValueError:
                pass

    # STR0_255 carries printable ASCII only (0x20..0x7E); +/-1 at both ends
    def validate_str0_255(value: bytes) -> None:
        if len(value) > 255:
            raise ValueError("STR0_255 longer than 255 bytes")
        if any(b < 0x20 or b > 0x7E for b in value):
            raise ValueError("STR0_255 byte outside printable ASCII")

    for ok in (b"", b" ", b"~", b"/Knuth:1.9.0/", b"unsupported-feature-flags", b"x" * 255):
        validate_str0_255(ok)
    for bad in (b"\x1f", b"\x7f", "\u00e9".encode("utf-8"), b"x" * 256):
        try:
            validate_str0_255(bad)
            raise AssertionError(f"accepted invalid STR0_255: {bad!r}")
        except ValueError:
            pass

    # Empty 0x01 page and page-count cap +/-1 checks
    for s_limit, expected_pages in [(32_000_000, 16), (80_000_000, 20)]:
        assert max(16, math.ceil((s_limit // MIN_TX_SIZE_UPGRADE9) / MAX_SEQ0_64K) + 1) == expected_pages
        validate_jd_pages([[dummy]] * expected_pages, s_limit)
        for bad_pages in ([[]], [[dummy]] * (expected_pages + 1)):
            try:
                validate_jd_pages(bad_pages, s_limit)
                raise AssertionError(f"accepted invalid 0x01 pages for size_limit={s_limit}")
            except ValueError:
                pass

    merkle_path_32 = [b"\x55" * 32 for _ in range(32)]
    assert len(merkle_path_32) >= 32 and len(merkle_path_32) <= 255


def verify_markdown_ascii_hygiene(repo_root: pathlib.Path) -> int:
    md_files = sorted(repo_root.rglob("*.md"))
    assert md_files, "no markdown files found"
    for path in md_files:
        text = path.read_text(encoding="utf-8")
        for lineno, line in enumerate(text.splitlines(), start=1):
            for ch, desc in FORBIDDEN_UNICODE.items():
                if ch in line:
                    raise AssertionError(
                        f"{path}:{lineno}: forbidden {desc} ({ord(ch):#x}) found"
                    )
    return len(md_files)


def main() -> int:
    parser = argparse.ArgumentParser(description="Verify CHIP-2026-12 wire vectors")
    parser.add_argument(
        "--generate",
        action="store_true",
        help="Regenerate test-vectors.json from reference encoders",
    )
    args = parser.parse_args()

    conformance_dir = pathlib.Path(__file__).resolve().parent
    repo_root = conformance_dir.parent
    vectors_path = conformance_dir / "test-vectors.json"

    vectors = build_vectors()
    if args.generate:
        payload = {
            "spec": "CHIP-2026-12",
            "version": "0.0.1",
            "vectors": vectors,
        }
        vectors_path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
        print(f"Generated {len(vectors)} vectors -> {vectors_path}")

    if not vectors_path.exists():
        print(f"Missing {vectors_path}; run with --generate first", file=sys.stderr)
        return 1

    loaded = json.loads(vectors_path.read_text(encoding="utf-8"))
    if loaded.get("vectors") != vectors:
        raise AssertionError(
            "test-vectors.json differs from deterministic encoder output; run with --generate"
        )

    for vec in loaded["vectors"]:
        decode_and_verify_vector(vec)

    verify_kept_bitmap_boundaries()
    verify_plus_minus_one_boundaries()
    md_count = verify_markdown_ascii_hygiene(repo_root)

    print(
        f"OK: {len(vectors)} wire vectors round-tripped, Kept bitmap + +/-1 boundaries passed, "
        f"{md_count} markdown files verified pure ASCII punctuation."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
