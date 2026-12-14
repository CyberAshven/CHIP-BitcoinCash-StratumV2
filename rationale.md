# Rationale

This document explains the design decisions of [CHIP-2026-12 Stratum V2 for Bitcoin Cash](README.md); terms are defined in [Terms](README.md#terms).

<details>

<summary><strong>Table of Contents</strong></summary>

- [Use of Core Stratum V2 Framing and Negotiated Extensions](#use-of-core-stratum-v2-framing-and-negotiated-extensions)
- [Use of Mandatory Replies to Extension Requests](#use-of-mandatory-replies-to-extension-requests)
- [Use of Strict Bitcoin Cash Mode by Default](#use-of-strict-bitcoin-cash-mode-by-default)
- [Use of One Extension for Large Templates and Large Coinbases](#use-of-one-extension-for-large-templates-and-large-coinbases)
- [Use of Delta Pushes with Merkle Path Verification](#use-of-delta-pushes-with-merkle-path-verification)
- [Use of Empty-Template-First Tip Changes](#use-of-empty-template-first-tip-changes)
- [Use of Node API Setups](#use-of-node-api-setups)
- [Choice of Coinbase-Only Job Declaration as the Default](#choice-of-coinbase-only-job-declaration-as-the-default)
- [Use of a Separate Payout Extension (0x5052)](#use-of-a-separate-payout-extension-0x5052)
- [Use of the Covenant Payout Tree](#use-of-the-covenant-payout-tree)
- [Choice of Rational Fee Variants](#choice-of-rational-fee-variants)
- [Use of Verifiable Merge-Mining Disclosure](#use-of-verifiable-merge-mining-disclosure)
- [Use of Dynamic Consensus Bounds](#use-of-dynamic-consensus-bounds)
- [Choice of U64 Value Fields Counted in base_unit](#choice-of-u64-value-fields-counted-in-base_unit)
- [Use of Translator Proxies for Stratum V1 Hardware](#use-of-translator-proxies-for-stratum-v1-hardware)
- [Choice of Minimal Firmware Requirements](#choice-of-minimal-firmware-requirements)

</details>

## Use of Core Stratum V2 Framing and Negotiated Extensions

This proposal keeps the 6-byte frame header, the Noise transport, the Mining Protocol channels (`OpenStandardMiningChannel`, `NewMiningJob`, `SubmitSharesStandard`) and the core Job Declaration and Template Distribution message numbers unchanged. Bitcoin Cash behaviour comes from base rules and from extensions negotiated with `0x0001`. Multi-coin pools and the SRI crates (`framing_sv2`, `template_distribution_sv2`, `job_declaration_sv2`, `mining_sv2`) can then serve Bitcoin Cash without forking their codecs.

The identifiers `0x4C54`, `0x5052` and `0x4D4D` lie in the range `0x4000` to `0x7FFF`. [Core Stratum V2 section 3.4](https://github.com/stratum-mining/sv2-spec/blob/main/03-Protocol-Overview.md#34-protocol-extensions) keeps ids in that range out of production equipment unless the core project allocates them. A request to add a direct-payout extension to the core repository ([sv2-spec PR #249](https://github.com/stratum-mining/sv2-spec/pull/249)) was closed on 2026-11-04, with the statement that the repository "specifies Stratum V2 for Bitcoin" and that "an extension with no Bitcoin adopter" is out of scope. None of the three extensions has a Bitcoin adopter, so the core project does not allocate ids for them, and this proposal assigns them for Bitcoin Cash. They can not collide on Bitcoin Cash mainnet: section 3.4 keeps experimental Bitcoin extensions out of production equipment, and `0x0001` enables an extension only when both peers request it. Bitcoin Cash implementations also enable them only on Bitcoin Cash endpoints. Allocated ids are requested through the email route that section 3.4 names. If they are allocated, the current ids stay valid as aliases during a transition ([Handshake Rules](README.md#handshake-rules)).

A multi-coin pool that already runs Stratum V2 for Bitcoin enables `0x0001` and `0x4C54` on its Bitcoin Cash endpoints, in Strict Bitcoin Cash Mode or, while it moves over, in Compatibility Mode. It adds `0x5052` and `0x4D4D` only if it pays miners in the coinbase or merge-mines CashTokens.

On small blocks, `0x4C54` adds no frames. With at most 65,535 transactions and coinbase fields of at most 65,535 bytes, the traffic is byte-for-byte core Stratum V2. This is what lets Compatibility Mode serve core clients below those limits.

## Use of Mandatory Replies to Extension Requests

[Core Stratum V2 section 3.4](https://github.com/stratum-mining/sv2-spec/blob/main/03-Protocol-Overview.md#34-protocol-extensions) has a receiver discard messages of an unknown `extension_type` that it would process itself. A Bitcoin Cash client asks for `0x4C54`, `0x5052` and `0x4D4D` with `RequestExtensions` right after `SetupConnection.Success`. If a server dropped that request, the client could only wait for a timeout, on every reconnect.

Requiring every Bitcoin Cash server to answer `0x0001` turns that wait into one round trip. The client wait of `clamp(2 * setup_rtt, 250 ms, 10 s)` scales with the measured setup round trip. Slow links such as Tor are not cut off early, and a silent server is still detected within 10 seconds.

## Use of Strict Bitcoin Cash Mode by Default

If `0x4C54` code ran only above 65,535 transactions or 65,535-byte coinbases, implementations could run for months on small blocks without exercising it. A demand surge would then break declarations across a pool at once.

Three rules move that failure to the first connection. Strict Bitcoin Cash Mode refuses peers that lack `0x4C54` when they connect. A Full-Template Job Declaration Server uses the `U32` message `0x02` for every missing-transactions request, so that path runs on every declared job. The conformance suite tests both sides of 65,535 transactions and of 32,000,000 bytes.

A client that can not get `0x4C54` fails over or stops with an error that names it. It does not mine in a degraded mode that fails later, when blocks grow.

## Use of One Extension for Large Templates and Large Coinbases

`0x4C54` groups ten messages, but no program implements all of them. A Template Provider implements `0x03`, `0x04`, `0x08` and `0x09`. A centralized Job Declaration pool implements `0x01` and `0x02`, and receives `0x05` and `0x06` with one small shared chunk accumulator. An Extended-Channel proxy adds `0x07`. Standard-Channel firmware implements none.

A custodial pool whose coinbases stay within 65,535 bytes sends no `0x07`, `0x08` or `0x0A` frames, and can still validate a single pool payout output on Job Declaration. Keeping large templates and large coinbases in one extension means that a peer which negotiates `0x4C54` supports both. [A Separate Extension for Large Coinbases](alternatives.md#a-separate-extension-for-large-coinbases) covers the split alternative.

## Use of Delta Pushes with Merkle Path Verification

In Push Mode, a Template Provider sends each new template as a bitmap of kept transactions plus the added transactions. Steady-state Template Distribution traffic is then the new mempool transactions plus `ceil(N / 8)` bitmap bytes per refresh.

The client rebuilds the transaction set, sorts it in CTOR order and checks the merkle path against `NewTemplate.merkle_path` before it uses the template as the next base. CTOR makes the order a function of the set, so equal sets give equal merkle paths. A mismatch closes the connection, and the next push is a Full Push. The client therefore does not mine on a set that differs from the one the Template Provider holds.

## Use of Empty-Template-First Tip Changes

On a new tip, assembling and CTOR-sorting a full block from a large mempool takes measurable time. Sending a template with only the coinbase first lets hardware move to the new tip while the full template is built, which reduces stale work. Pushing on node events instead of polling removes the polling interval from the same path.

Measured on regtest with this order, Knuth sends `SetNewPrevHash` 1.7 to 6.2 ms after connecting a block with 5,000 transactions left in the mempool (87 to 115 ms before the change). With 20,000 left, it takes 7.6 to 13.9 ms (421 to 453 ms before). Both are medians of three blocks ([`k-nuth/kth#1184`](https://github.com/k-nuth/kth/pull/1184), under review).

Tip changes would come ten times as often if a future upgrade adopted one-minute blocks. [CHIP-2025-03 Faster Blocks](https://gitlab.com/0353F40E/fablous) proposes this ([discussion](https://bitcoincashresearch.org/t/chip-2025-03-faster-blocks-for-bitcoin-cash/1513)); it is a proposal and is not active.

## Use of Node API Setups

A node team does not have to ship Stratum V2 for its node to be used with Stratum V2 pools. A pool or Job Declaration Client can read `getblocktemplate`, gRPC or Cap'n Proto itself, or a bridge can turn that API into Template Distribution.

The cost is latency and bandwidth. JSON-RPC sends every transaction in hex, more than twice the block size, and needs polling or long polling. gRPC and Cap'n Proto are binary and can stream. A bridge adds a hop. A Native Template Provider removes the bridge and pushes work on node events, and an Integrated Stratum V2 Full Node removes the Template Distribution hop.

The Node API rules keep reply caps on this route from silently capping large templates. Common library defaults, such as a 4 MiB gRPC receive limit, are far below a 32 MB template.

## Choice of Coinbase-Only Job Declaration as the Default

Under ABLA, uploading a 32 MB template over Job Declaration, or larger ones as `size_limit` grows, and fetching transaction data on every block, costs time and bandwidth. When the payout rules of the pool already remove the gain from withholding, that transfer buys nothing, because the full node of the declarator already holds and validates the block.

In Coinbase-Only mode, a miner builds blocks of any size ABLA allows and proves its coinbase in `O(log N)` space: at most 32 sibling hashes, or 1,024 bytes, for up to 2^32 transactions. That makes custom transaction selection practical over residential links, slow relays, Tor and I2P. It also pairs with merkle-path-only Template Providers, which send no transaction data.

Full-Template stays for the cases in which the pool needs to see transactions ([Mode Selection](README.md#mode-selection)). The withholding trade-off is in [Block Withholding Under Coinbase-Only Job Declaration](risk-assessment.md#block-withholding-under-coinbase-only-job-declaration).

## Use of a Separate Payout Extension (0x5052)

The proposed upstream payout extension `0x0003` ([sv2-spec PR #203](https://github.com/stratum-mining/sv2-spec/pull/203), open) is built for custodial pools. A non-custodial pool that pays every payee in the coinbase differs on every row below.

| Property | Upstream `0x0003` (sv2-spec PR #203) | Bitcoin Cash non-custodial P2Pool (`0x5052`) |
|---|---|---|
| Custody model | Remainder goes to the operator-controlled `pool_payout` | No operator custody; every payee paid in the coinbase |
| Output order | `pool_payout`, payouts, fixed outputs, client outputs | Output 0 = `CTMM` commitment, PPLNS outputs, padding, share commitment last |
| Weight arithmetic | 64-bit weights (at most about 1.84 x 10^19) | 128-bit window work |
| Share commitment | None | Per-miner, per-share `OP_RETURN` binding `coinbase_prefix` and the share header |
| Update cadence | Periodic weight tables | Every share (about 10 seconds on BitcoinCash-p2poolv2), changing the anchor and the split |
| Overflow | Fixed payee scripts and scalar weights only | The tree root script embeds the `base_unit` sum `V` and the output hash `H`, which static weights can not express |

Adopting `0x0003` would need four incompatible share-chain rule changes: a custodial `pool_payout` output, reordered outputs, 64-bit weights, and no `coinbase_prefix` commitment. It still could not express the root of the covenant payout tree. `0x5052` instead returns the outputs that the pool computes for each job token, byte for byte, and lets a second node recompute them.

## Use of the Covenant Payout Tree

A coinbase holds a limited number of outputs ([Motivation](README.md#motivation)), and a token share caps its coinbase at `T = 3,072` bytes so that a single-input claim can hash it in VM script. Pools with more payees need another way to pay them.

The covenant payout tree adds one 44-byte P2SH32 output to the coinbase and pays up to 250,000 tree payees in two levels of 500-output transactions. Its transactions need no signatures, and their txids are known when the block is found. Any node can broadcast them after maturity, and no operator holds the funds.

Paying the smallest payees in the coinbase first keeps them out of the tree, where fees and dust limits would cost them the largest share of their payout. The largest payees, for whom a tree fee is a small fraction, go into the tree.

## Choice of Rational Fee Variants

The covenant payout tree commits to three fee rates in `base_unit` per 1,000 bytes, instead of a fixed integer number of satoshis per byte. Bitcoin Cash nodes already account relay fees per kilobyte. Future share versions can therefore lower the variants below 1 satoshi per byte (such as 100, 10 or 1 sat/kB) as relay policy and dust limits fall, and to fractional-satoshi rates if a future upgrade adds them.

Paying as many payees as possible in the coinbase, with no fee and no dust floor, protects small miners. Keeping tree fees rational and upgradeable protects tree payees. Together they keep a high per-byte fee floor from trapping either group if the value of BCH rises.

## Use of Verifiable Merge-Mining Disclosure

A covenant can merge-mine CashTokens through an `OP_RETURN` commitment in coinbase output 0. Without disclosure, a miner hashing on such a job has to trust that the root commits to its leaves and its agreed fee splits.

`JobLeaves` discloses the leaves and their branches before hashing, and `WinProof` delivers the proof a winner needs to claim its tokens. Because a valid leaf set folds into the root in output 0, an operator can not add hidden leaves or skim payouts without the miner seeing it. Standard-Channel devices do not receive the coinbase, so the audit logs give their owners the same record.

Coinbase-Only jobs carry no `DeclareMiningJob.excess_data`, so they can not disclose leaves, and they do not merge-mine.

## Use of Dynamic Consensus Bounds

Bitcoin Cash parameters change through network upgrades. ABLA ([CHIP-2023-04](https://gitlab.com/0353F40E/ebaa)) changes `size_limit` with demand. A future upgrade could also raise `max_tx_size` (for example to 4 MB or 8 MB), set a separate coinbase limit, or add finer monetary units. Wire limits tied to the constants of one era would turn each such upgrade into a Stratum V2 upgrade. Taking every bound from the active consensus parameters, through `TemplateLimits` or the Node API, lets the same messages work before and after.

The same applies to fees. Under a fixed supply of 21,000,000 BCH, the security of Bitcoin Cash moves over successive halvings from block subsidy to transaction fees. If the purchasing power of each coin rises over decades, a fixed 1 sat/byte relay rate or an integer-satoshi fee floor would make ordinary payments, and the unroll transactions of the covenant payout tree, more expensive than needed. Rates per 1,000 bytes (100, 10 or 1 sat/kB) can express lower fees today, and fractional satoshis could extend that if a future upgrade adds them.

## Choice of U64 Value Fields Counted in base_unit

Value fields (`NewTemplate.coinbase_tx_value_remaining` and `available_payout_value` of `0x5052`) stay `U64` and count `base_unit`. At 10^11 `base_unit` per BCH (1/1,000 satoshi), 21,000,000 BCH is 2.1 x 10^18, which is below both 2^63 and 2^64 - 1. `U64` fields can therefore carry a future precision of up to 1/1,000 satoshi with no wire change.

Serialized coinbase outputs passed through `0x4C54` and `0x5052` are opaque consensus bytes, so they carry whatever output value encoding a future upgrade defines. If a future upgrade added units finer than 10^-11 BCH, a successor extension negotiated through `0x0001` could carry `U128` or split `(satoshis: U64, sub_satoshis: U64)` value fields. [U128 Value Fields Now](alternatives.md#u128-value-fields-now) covers widening the fields today.

## Use of Translator Proxies for Stratum V1 Hardware

Much mining hardware speaks only Stratum V1. A Translator Proxy lets it join Bitcoin Cash Stratum V2 pools without a firmware change, as long as the coinbase of the pool fits its Stratum V1 line limit.

Stratum V1 sends the whole coinbase in hex in every `mining.notify`. A direct-payout coinbase at `max_coinbase_size` therefore needs a line of about twice that size, while a Standard-Channel Stratum V2 device receives only the merkle root. That cost is why pools with very large payee sets are asked to weigh it against the covenant payout tree.

Sending later jobs on the same tip with `clean_jobs = false` keeps shares on the empty template valid while the full template replaces it.

## Choice of Minimal Firmware Requirements

A device on a Standard Channel receives `NewMiningJob`, which carries only the 32-byte `merkle_root`, and an 80-byte header template. Large templates and large coinbases change nothing it sees. Standard-Channel firmware therefore needs no Bitcoin Cash extension to mine blocks of any size ABLA allows, or coinbases of any size up to `max_coinbase_size`, and existing Stratum V2 hardware stays usable on Bitcoin Cash.

Coinbase chunking (`0x4C54` `0x07`) affects only Extended-Channel proxies and firmware, and only when direct coinbases are more than 65,535 bytes.
