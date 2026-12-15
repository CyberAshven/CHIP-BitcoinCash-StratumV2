# Reference Implementation

This directory is informative. The normative definition is the [Covenant Payout Tree](../../README.md#covenant-payout-tree) section of the CHIP and the [script template](../tree_node.cashasm).

The tested reference implementation is BitcoinCash-p2poolv2, licensed MIT OR Apache-2.0 (not the CC0 license of this CHIP repository):

- [`p2poolv2_lib/src/shares/bch_payout_covenant.rs`](https://github.com/CyberAshven/BitcoinCash-p2poolv2/blob/main/p2poolv2_lib/src/shares/bch_payout_covenant.rs): `NodeCovenant` builder for the redeem script, `outputs_hash` commitment chain, P2SH32 locking script and unlocking bytecode.
- [`p2poolv2_lib/src/shares/bch_payout_covenant/tests.rs`](https://github.com/CyberAshven/BitcoinCash-p2poolv2/blob/main/p2poolv2_lib/src/shares/bch_payout_covenant/tests.rs): script-machine tests for honest spends, theft and tampering cases, filler budget and script lengths 101, 107 and 180 bytes.
- [`p2poolv2_lib/src/accounting/payout/payout_tree.rs`](https://github.com/CyberAshven/BitcoinCash-p2poolv2/blob/main/p2poolv2_lib/src/accounting/payout/payout_tree.rs): tree shape, fee-rate variants, dust merging and node transaction construction.
- [`p2poolv2_lib/src/accounting/payout/payout_tree/tests.rs`](https://github.com/CyberAshven/BitcoinCash-p2poolv2/blob/main/p2poolv2_lib/src/accounting/payout/payout_tree/tests.rs): tree shape boundaries, fee and rounding identities, dust merging and script-machine checks at every rate.

The vectors in [`../vectors.json`](../vectors.json) freeze the bytes of that template so any implementation can match them without reading the Rust source.
