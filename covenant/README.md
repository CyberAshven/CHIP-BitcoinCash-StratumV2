# Covenant Payout Tree Template Vectors

This directory holds the normative script template and worked vectors for the [Covenant Payout Tree](../README.md#covenant-payout-tree) of [CHIP-2026-12 Stratum V2 for Bitcoin Cash](../README.md).

- [`tree_node.cashasm`](tree_node.cashasm): the readable opcode listing of the node redeem script template, with parameter slots and minimal push encoding rules. The template is normative; the bytecode it defines must match byte for byte.
- [`vectors.json`](vectors.json): worked vectors for one-output, three-output, 500-output and root nodes, output commitment chains, canonical spending transactions for a single-hash node and for each of the three fee-rate variants of a root, and rejected output sets that preserve output count and total value.
- [`verify_vectors.py`](verify_vectors.py): Python 3 standard-library reference builder and verifier. It rebuilds every vector from the template rules, including the P2SH32 script hash, locking output, unlocking script and transaction txid, and checks the fee and rounding formulas of the root variants.
- [`reference/README.md`](reference/README.md): links to the tested BitcoinCash-p2poolv2 implementation that the template is extracted from.

Run the verifier with:

```sh
python3 covenant/verify_vectors.py
```

To regenerate `vectors.json` deterministically from the reference builder:

```sh
python3 covenant/verify_vectors.py --generate
```
