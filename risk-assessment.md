# Risk Assessment

This document lists the risks of [CHIP-2026-12 Stratum V2 for Bitcoin Cash](README.md), how the specification mitigates them, what adoption costs, and where the wire formats reach their limits; terms are defined in [Terms](README.md#terms).

<details>

<summary><strong>Table of Contents</strong></summary>

- [Risks and Security Considerations](#risks-and-security-considerations)
  - [Memory and CPU Exhaustion](#memory-and-cpu-exhaustion)
  - [Unnegotiated Frames and Connection State](#unnegotiated-frames-and-connection-state)
  - [Template Divergence Under Delta Pushes](#template-divergence-under-delta-pushes)
  - [Slow Readers on Template Distribution](#slow-readers-on-template-distribution)
  - [Verification Load on Requested Payout Outputs](#verification-load-on-requested-payout-outputs)
  - [Hidden Merge-Mining Leaves](#hidden-merge-mining-leaves)
  - [Block Withholding Under Coinbase-Only Job Declaration](#block-withholding-under-coinbase-only-job-declaration)
  - [Unbounded Buffers After Raised Caps](#unbounded-buffers-after-raised-caps)
  - [Untested Large-Template Code Paths](#untested-large-template-code-paths)
  - [Mixed-Coin Pool Compatibility](#mixed-coin-pool-compatibility)
  - [Consensus Changes Beyond the Wire Limits](#consensus-changes-beyond-the-wire-limits)
- [Upgrade Costs](#upgrade-costs)
- [Ongoing Costs](#ongoing-costs)
- [Scaling Limits and Upgrade Triggers](#scaling-limits-and-upgrade-triggers)

</details>

## Risks and Security Considerations

### Memory and CPU Exhaustion

A peer can try to exhaust another with declared transaction lists, chunks or buffers. The specification bounds each of them:

- Declared transactions per job are capped at `floor(size_limit / min_tx_size)`, and declared-transaction memory across all Job Declaration connections of a node at `max(2 * size_limit, 64 MiB)` ([0x01](README.md#0x01-declareminingjobtransactions)).
- Open chunk sequences are capped at 8 per connection for each chunk message (`0x01` and `0x05` counted together), and `0x08` sequences at 4 per Template Distribution connection. A `0x07` sequence is dropped when a new tip or job replaces it. Empty pages and chunks close the connection, page and chunk counts per sequence are capped, and rebuilt coinbases are checked against `max_coinbase_size` before allocation ([Chunking Rules](README.md#chunking-rules)).
- `TemplateLimits` values are checked for consistency before use ([0x09](README.md#0x09-templatelimits)).
- Peers with `0x4C54` accept full `U24` payloads and `merkle_path` depths of at least 32, so a compliant large block does not trip a private buffer cap ([Frame Size and Merkle Path Depth](README.md#frame-size-and-merkle-path-depth)).

These bounds follow `size_limit` and `max_coinbase_size`, so they grow with ABLA without capping legitimate large blocks.

### Unnegotiated Frames and Connection State

Frames of an extension that was not granted, `RequestExtensions` before setup completes, chunks after their ending message, malformed `Kept` bitmaps, and `Kept` frames in the middle of a Full Push all close the connection ([Handshake Rules](README.md#handshake-rules), [Chunking Rules](README.md#chunking-rules), [0x04](README.md#0x04-requesttransactiondatakept)). None of these cases leaves partial state behind.

### Template Divergence Under Delta Pushes

A Delta Push could leave the client with a transaction set that differs from the one the Template Provider holds. The client rebuilds the set in CTOR order and checks the merkle path against `NewTemplate.merkle_path` before it accepts the template as a new base, and any mismatch closes the connection ([0x04](README.md#0x04-requesttransactiondatakept)). A divergence therefore ends the session instead of producing invalid work.

### Slow Readers on Template Distribution

A slow or hostile client could delay templates for other miners. Template Providers push pages to each client through bounded queues and abort stale pushes on each new `NewTemplate` ([0x04](README.md#0x04-requesttransactiondatakept)).

### Verification Load on Requested Payout Outputs

`VerifyPayoutOutputs` makes a node walk the payout state behind the token, which on a share-chain pool is its share chain. The anchor depth limit (`MAX_VERIFY_ANCHOR_DEPTH`, `100` shares on BitcoinCash-p2poolv2), one request in flight and four requests per second per connection bound that work, while still allowing cross-checks between independent nodes ([Limits and Error Codes](README.md#limits-and-error-codes)).

### Hidden Merge-Mining Leaves

An operator could commit extra leaves or skim token payouts in output 0. A `CTMD` leaf set is valid only if its leaves fold, with the auxiliary branches, `h` and `salt`, into the root in output 0. A miner that checks `JobLeaves` and `WinProof` therefore detects hidden leaves ([CashTokens Merge-Mining Disclosure](README.md#cashtokens-merge-mining-disclosure-0x4d4d)).

### Block Withholding Under Coinbase-Only Job Declaration

PPS and FPPS pools credit shares when they arrive, whether or not a block found on that work would have been valid or broadcast. If untrusted declarators withhold transaction data, such pools are open to block withholding. This is why they refuse Coinbase-Only unless their declarators are trusted ([Mode Selection](README.md#mode-selection)).

A non-custodial share-chain pool that credits block-finding shares only after it sees the winning block on chain pays nothing for a withheld or invalid block. It can therefore offer Coinbase-Only to every miner, including over Tor and I2P.

### Unbounded Buffers After Raised Caps

Raising caps for large blocks could lead implementations to drop caps entirely. The specification keeps a bound at each raised cap. Node API replies are bounded at a full template at the active `size_limit` in the wire encoding of the API ([Node API Rules](README.md#node-api-rules)). Stratum V1 firmware still closes the connection on a line longer than about `2 * max_coinbase_size` plus the merkle branch ([Stratum V1 Translator Proxies](README.md#stratum-v1-translator-proxies)).

### Untested Large-Template Code Paths

Code that runs only on large blocks can stay broken until a demand surge. Serving Bitcoin Cash, the `0x02` rule and the conformance vectors make that code run on every connection; [Use of a Required Extension by Default](rationale.md#use-of-a-required-extension-by-default) explains how.

### Mixed-Coin Pool Compatibility

Multi-coin pools share codecs with Bitcoin. All Bitcoin Cash changes are additive through `0x0001`, and backward-compatible serving is an explicit opt-in for deployments that stay within core limits ([Backward Compatibility](README.md#backward-compatibility)).

### Consensus Changes Beyond the Wire Limits

Faster Blocks ([CHIP-2025-03](https://gitlab.com/0353F40E/fablous)) needs no wire change: it changes the per-block size limit, the future-time limit and coinbase maturity, and implementations that take these from the active rules ([Dynamic Consensus Bounds](README.md#dynamic-consensus-bounds)) follow it. If a future upgrade raised `max_tx_size` above what one `U24` frame carries, or added monetary units finer than 10^-11 BCH, the current messages would not carry the result. [Scaling Limits and Upgrade Triggers](#scaling-limits-and-upgrade-triggers) lists the trigger for each limit, and the successor extension that would be negotiated through `0x0001` before such an upgrade activates.

## Upgrade Costs

Adoption is additive. Teams that use SRI crates or C Stratum V2 codecs add `0x0001` and `0x4C54` handlers without touching core parsers. Each role implements only the messages of its own connections, plus one shared prefix-chunk accumulator ([Role Matrix](README.md#role-matrix)).

Custodial pools omit `0x5052` and `0x4D4D`. Translator Proxies add `0x07` reassembly, full-depth merkle forwarding and a long enough Stratum V1 line. Standard-Channel firmware needs no wire-format change. A full node can serve work over its existing Node API with no change.

## Ongoing Costs

- `0x04` `Kept` reduces steady-state Template Distribution traffic to newly arrived mempool transactions plus `ceil(N / 8)` bitmap bytes per refresh, where `N` is the transaction count of the base template.
- Coinbase chunks add no frames for coinbases of at most 65,535 bytes.
- With the covenant payout tree (`F = 500`), tree payees fund their share of the per-kilobyte fee variant only when a block is found and matures. By the formula in [Covenant Payout Tree](README.md#covenant-payout-tree), that is about 42 satoshis per payee at the 1,000 sat/kB baseline, and less if fee rates fall. The coinbase carries 44 bytes for the root output.

## Scaling Limits and Upgrade Triggers

Each `0x4C54` and `0x5052` wire bound is listed below, with the chain parameter at which a later extension, negotiated through `0x0001`, would be needed.

| Protocol surface | Wire capacity | Follows the active consensus limit | Upgrade trigger or mitigation |
|---|---|---|---|
| Block transactions in Job Declaration (`0x01`) | No fixed limit (repeated `SEQ0_64K` pages) | Yes (`size_limit / min_tx_size`) | Follows ABLA |
| Block bytes in Template Distribution (`0x03`) | No fixed limit (`B0_16M` transaction pages) | Yes (`size_limit`) | Follows ABLA |
| Coinbase size (`0x4C54` `0x05`, `0x06`, `0x07`, `0x08`, `0x0A`; `0x5052` `0x07`) | No fixed limit (repeatable `B0_16M` chunks) | Yes (`max_coinbase_size`) | Works from 65,536 bytes up to any `max_coinbase_size`, including `max_coinbase_size = size_limit` if a future upgrade set it; the covenant payout tree covers payees past `max_coinbase_size` |
| Single non-coinbase transaction (`0x03`, `ProvideMissingTransactions.Success`) | 16,777,215 bytes minus the header (`B0_16M`) | Up to that size; a future `max_tx_size` of 4 MB or 8 MB would need no wire change | Only if a future upgrade raised `max_tx_size` above that size: a transaction-chunking successor extension, negotiated through `0x0001` before activation |
| Template Distribution delta bitmap (`0x04` `Kept`, `B0_16M`) | 16,777,215 * 8 = 134,217,720 transactions (about 8.7 GB at the 65-byte `min_tx_size`) | Up to 134,217,720 transactions per block | Above that, the Template Provider uses a Full Push (`0x03`), or a paged `Kept` or set-reconciliation (Graphene or IBLT) extension negotiated through `0x0001` |
| Job Declaration missing-transaction positions (`0x02`, `U32`) | 4,294,967,295 transactions (about 279 GB at the 65-byte `min_tx_size`) | Up to 4,294,967,295 transactions per block | `U64` positions, or Graphene, IBLT or subtree reconciliation, negotiated through `0x0001` |
| CashTokens AuxProof v2 coinbase depth `d` | 2^25 = 33,554,432 transactions | No (`d <= 25` is an AuxProof v2 cap) | Shares from blocks of more than 2^25 transactions stay valid on P2Pool, but token claims in such blocks need AuxProof v3 |
| Value fields (`NewTemplate.coinbase_tx_value_remaining`, `0x5052` `available_payout_value`, `U64`) | 2^64 - 1 (about 1.84 x 10^19 `base_unit`); coinbase output blobs are opaque consensus bytes | Up to 10^11 `base_unit` per BCH (1/1,000 satoshi; 21,000,000 BCH = 2.1 x 10^18 < 2^63) with no wire change | Only if a future upgrade added units finer than 10^-11 BCH (10^12 to 10^16 per BCH): a successor extension negotiated through `0x0001`, with `U128` or split `(satoshis: U64, sub_satoshis: U64)` value fields |
