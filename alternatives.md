# Evaluation of Alternatives

This document lists the alternatives to [CHIP-2026-12 Stratum V2 for Bitcoin Cash](README.md) that were considered, and why each was not adopted; terms are defined in [Terms](README.md#terms).

<details>

<summary><strong>Table of Contents</strong></summary>

- [Changing Core Stratum V2 Messages](#changing-core-stratum-v2-messages)
- [A Separate Bitcoin Cash Wire Protocol](#a-separate-bitcoin-cash-wire-protocol)
- [Wider Frame Lengths Instead of Chunking](#wider-frame-lengths-instead-of-chunking)
- [U64 Missing-Transaction Positions](#u64-missing-transaction-positions)
- [Coinbase Fields Capped at 65,535 Bytes](#coinbase-fields-capped-at-65535-bytes)
- [Upstream 0x0003 Weight-Based Payouts for P2Pool](#upstream-0x0003-weight-based-payouts-for-p2pool)
- [U128 Value Fields Now](#u128-value-fields-now)
- [A Separate Extension for Large Coinbases](#a-separate-extension-for-large-coinbases)
- [Coinbase-Only Job Declaration Alone](#coinbase-only-job-declaration-alone)

</details>

## Changing Core Stratum V2 Messages

Changing the `U24` frame length, `DeclareMiningJob.wtxid_list`, the `U16` positions of `ProvideMissingTransactions` or the `B0_64K` coinbase fields of core Stratum V2 would be a breaking wire change, in effect a new protocol version. It would affect every Bitcoin device, proxy and pool, for limits that Bitcoin blocks do not reach.

On payouts, the upstream record is as follows. The proposal to add requested payout outputs as `0x0004` ([sv2-spec PR #249](https://github.com/stratum-mining/sv2-spec/pull/249)) was closed without merge on 2026-11-04. The weight-based payout proposal `0x0003` ([sv2-spec PR #203](https://github.com/stratum-mining/sv2-spec/pull/203)) is open and not merged.

Verdict: rejected, because it would break every existing Stratum V2 implementation to serve limits that only Bitcoin Cash reaches.

## A Separate Bitcoin Cash Wire Protocol

A Bitcoin Cash-only framing and codec stack beside the extensions would double implementation, fuzzing and testing work across a small number of Bitcoin Cash codebases. It would also split Bitcoin Cash software into two incompatible groups.

It would not remove the need for chunked and paged transfers and delta bitmaps. Putting a multi-hundred-megabyte block in one Noise frame causes head-of-line blocking, large single-frame buffers, and stalls on tip changes that can not be aborted. The 6-byte extension framing and `0x0001` keep the Rust, C and C++ Stratum V2 codecs intact, while Bitcoin Cash nodes and pools can still require `0x4C54` before they serve.

Verdict: rejected, because it adds a second codec to maintain and still needs the same chunking.

## Wider Frame Lengths Instead of Chunking

Widening the `U24` frame length to `U64` would let one frame carry a whole block. Protocols bound their frames instead, so that receivers can cap memory per frame, interleave control messages, and cancel stale transfers without dropping the session. TLS records carry at most 16,384 bytes of plaintext, HTTP/2 frames default to 16,384 bytes, and Noise messages are at most 65,535 bytes.

Keeping `U24` frames, with repeated `B0_16M` and `SEQ0_64K` chunks, covers any block size ABLA allows and any coinbase up to `max_coinbase_size`.

Verdict: rejected, because unbounded frames remove the memory caps and cancellation that chunking keeps.

## U64 Missing-Transaction Positions

A `U32` position addresses 4,294,967,295 transactions in one block, which is about 279 GB at the 65-byte `min_tx_size`. `U64` positions would double the size of every position list now, for no current benefit. Before blocks approach that size, flat transaction lists can be replaced by set reconciliation (such as Graphene, IBLT or subtree sync), negotiated through `0x0001`.

Verdict: rejected, because `U32` already covers blocks far beyond current sizes at half the cost per position.

## Coinbase Fields Capped at 65,535 Bytes

Keeping direct coinbase outputs within 65,535 bytes would avoid coinbase chunking, but it would let a Bitcoin wire field set Bitcoin Cash payout policy. At the current 1,000,000-byte `max_coinbase_size`, it would cut the number of payees that a direct coinbase pays with no fee and no dust floor from about 29,400 to about 1,900 P2PKH outputs (34 bytes each). It would not adapt if a future upgrade raised `max_tx_size`. It would not help Standard-Channel devices, which receive only the merkle root.

Repeatable `B0_16M` chunks (`0x4C54` `0x05`, `0x06`, `0x07`, `0x08` and `0x0A`, and `0x5052` `0x07`) carry coinbases up to `max_coinbase_size`, and the covenant payout tree covers payees beyond that.

Verdict: rejected, because it would cap direct payouts at about one fifteenth of what consensus allows.

## Upstream 0x0003 Weight-Based Payouts for P2Pool

Adopting `0x0003` for P2Pool would need four incompatible share-chain rule changes, and it still could not express the root of the covenant payout tree. [Use of a Separate Payout Extension (0x5052)](rationale.md#use-of-a-separate-payout-extension-0x5052) compares the two.

Verdict: rejected, because it would route part of every payout to an operator-controlled output on a share chain that has no operator.

## U128 Value Fields Now

Core Stratum V2 encodes block reward totals in `U64` (`NewTemplate.coinbase_tx_value_remaining`). Moving core Template Distribution messages to `U128` now would break wire compatibility with existing Template Providers and mining software, for a precision that Bitcoin Cash consensus does not define. [Choice of U64 Value Fields Counted in base_unit](rationale.md#choice-of-u64-value-fields-counted-in-base_unit) shows how far `U64` fields reach and how a later extension would widen them.

Verdict: rejected, because it breaks compatibility now for a precision that no upgrade has defined.

## A Separate Extension for Large Coinbases

Moving large-coinbase chunking (`0x05`, `0x06`, `0x07`, `0x08` and `0x0A`) out of `0x4C54` into a second optional extension assumes that centralized pools will not need coinbases of more than 65,535 bytes. Fixing wire limits around current practice, as the early 1 MB block size cap of Bitcoin did, forces later retrofits once direct-payout pools pass about 1,900 outputs. An optional large-coinbase extension also invites Template Providers and Job Declaration Clients to skip it, which drops winning blocks whose coinbase does not fit `SubmitSolution`.

[Use of One Extension for Large Templates and Large Coinbases](rationale.md#use-of-one-extension-for-large-templates-and-large-coinbases) shows that the single extension stays light for each role.

Verdict: rejected, because an optional large-coinbase path is the one that would be missing when a large winning coinbase arrives.

## Coinbase-Only Job Declaration Alone

Coinbase-Only Job Declaration removes transaction transfers for P2Pool miners, Tor and I2P operators and merkle-path-only nodes. Three uses still need Full-Template: PPS and FPPS pools that validate declared transactions against withholding, miners that rely on the pool to hold and rebroadcast winning blocks with `PushSolution`, and declarators that merge-mine CashTokens and disclose `CTMD` in `DeclareMiningJob.excess_data`. Keeping both modes in one specification covers these without adding transaction traffic to Coinbase-Only jobs ([Mode Selection](README.md#mode-selection)).

Verdict: rejected, because three mining models depend on the pool seeing the transactions.
