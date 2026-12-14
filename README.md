# CHIP-2026-12: Stratum V2 Specification for Bitcoin Cash

| Field | Value |
|---|---|
| Title | CHIP-2026-12: Stratum V2 Specification for Bitcoin Cash |
| Owner | CyberAshven |
| Type | Technical (Standards Track) |
| Layer | Applications / Mining (Non-Consensus) |
| Status | Draft |
| Initial Publication Date | 2026-12-14 |
| Latest Revision Date | 2026-12-14 |
| Version | 0.0.1 |
| License | CC0-1.0 |
| Repository | https://github.com/CyberAshven/CHIP-BitcoinCash-StratumV2 |

## Contents

1. [Summary](#1-summary)
2. [Deployment](#2-deployment)
3. [Motivation](#3-motivation)
4. [Why This Needs a CHIP: Multi-Stakeholder Coordination](#4-why-this-needs-a-chip-multi-stakeholder-coordination)
5. [Benefits](#5-benefits)
6. [Technical Description](#6-technical-description)
7. [Specification](#7-specification)
   - [7.1 Core Bitcoin Cash Stratum V2](#71-core-bitcoin-cash-stratum-v2)
     - [7.1.4 Coinbase-Only Job Declaration (Recommended Default Mode)](#714-coinbase-only-job-declaration-recommended-default-mode)
     - [7.1.5 Stratum V1 Translator Proxies](#715-stratum-v1-translator-proxies)
   - [7.2 Non-Custodial and P2Pool Job Declaration Payouts (0x5052) and Standard Covenant Payout Tree](#72-non-custodial-and-p2pool-job-declaration-payouts-0x5052-and-standard-covenant-payout-tree)
   - [7.3 CashTokens Merge-Mining Disclosure (0x4D4D and CTMD v2)](#73-cashtokens-merge-mining-disclosure-0x4d4d-and-ctmd-v2)
   - [7.4 Scaling Envelopes and Future Upgrade Triggers](#74-scaling-envelopes-and-future-upgrade-triggers)
8. [Security Analysis](#8-security-analysis)
9. [Evaluation of Alternatives](#9-evaluation-of-alternatives)
10. [Bitcoin and Multi-Coin Interoperability](#10-bitcoin-and-multi-coin-interoperability)
11. [Test Vectors and Conformance](#11-test-vectors-and-conformance)
12. [Implementations](#12-implementations)
13. [Activation Costs, Ongoing Costs, and Risks](#13-activation-costs-ongoing-costs-and-risks)
14. [Discussions](#14-discussions)
15. [Statements](#15-statements)
16. [Acknowledgements](#16-acknowledgements)
17. [Changelog](#17-changelog)
18. [Copyright](#18-copyright)

---

## 1. Summary

This proposal specifies a single, interoperable Stratum V2 (SV2) standard for Bitcoin Cash (BCH). Rather than forking Stratum V2 into an incompatible wire framing or maintaining separate native and compatibility protocols, it keeps the standard 6-byte Stratum V2 frame header and Noise transport intact and standardizes Bitcoin Cash requirements through explicit base-protocol rules and negotiated extensions (`0x0001` Extensions Negotiation, `0x4C54` Large Templates and Large Coinbases, `0x5052` Requested Payout Outputs, and `0x4D4D` CashTokens Merge-Mining Disclosure).

The specification is organized into three clear capability areas by role within one document:

- **Core Bitcoin Cash Stratum V2 (`0x0001` and `0x4C54`):** Mandatory for Bitcoin Cash full-node Template Providers, Full-Template Job Declaration servers and clients, and Bitcoin Cash pools. Defines Bitcoin Cash consensus adaptation (no SegWit witness commitment, transaction identifiers in place of witness transaction identifiers, Canonical Transaction Ordering refreshes, bounded `ntime` rolling, and fast-block template switching), fail-fast `0x0001` extension negotiation, and `0x4C54` (`"LT"`) so blocks of any size the Adaptive Blocksize Limit Algorithm (ABLA) allows, live template consensus bounds (`TemplateLimits`), and coinbases up to the active consensus maximum transaction size (`max_coinbase_size`) travel cleanly across all Stratum V2 roles without hitting Bitcoin-sized field ceilings. Centralized pools retain full freedom to issue standard single-output custodial payouts or adopt direct payouts without any change in `0x4C54`.
- **Non-Custodial and P2Pool Job Declaration Payouts (`0x5052`) and Standard Covenant Payout Tree:** Mandatory for non-custodial direct-payout pools such as Bitcoin Cash P2Poolv2; not required for centralized pools using custodial payouts. Allows standard Job Declaration clients to obtain exact per-job Pay-Per-Last-N-Shares (PPLNS) coinbase outputs and share commitments over the encrypted Job Declaration connection without per-pool HTTP sidecars, and documents the standard keyless covenant payout tree for scaling past `max_coinbase_size` (or token-share coinbase caps) to 250,000+ payees.
- **CashTokens Merge-Mining Disclosure (`0x4D4D` and `CTMD` v2):** Mandatory whenever a pool or declarator merge-mines CashTokens covenants in coinbase output 0. Defines standard verifiable job-leaf disclosure and winning-proof delivery across Stratum V2 mining channels and Job Declaration.

All protocol bounds in this specification are parameterized dynamically against the active chain consensus limits at the target block (`size_limit`, `max_tx_size`, `max_coinbase_size`, `min_tx_size`). Fixed constants from a particular upgrade era (such as the 32 MB Adaptive Blocksize Limit Algorithm floor or the 1,000,000-byte `MAX_TX_SIZE` ceiling) MUST NOT be hardcoded as permanent wire limits.

For Job Declaration, **Coinbase-Only Job Declaration (`DECLARE_TX_DATA` clear)** is the **RECOMMENDED default mode on Bitcoin Cash** whenever the pool's payout rules neutralize block withholding (such as non-custodial share-chain pools with on-chain winning-block verification, or trusted and solo declarators) and the declared job does not merge-mine CashTokens. Coinbase-Only scales to arbitrary Adaptive Blocksize Limit Algorithm blocks with `O(log N)` bandwidth (`<= 32` merkle hashes, at most `1,024` bytes for up to `2^32` transactions), requires zero transaction-list transfers on Job Declaration, and works directly alongside merkle-path-only Template Distribution Providers (such as Knuth's default mode). **Full-Template Job Declaration (`DECLARE_TX_DATA` set + `0x4C54` `0x01`..`0x05`)** remains standardized for centralized Pay-Per-Share (PPS/FPPS) pools that must inspect block contents against withholding, miners wanting pool-side redundant block broadcast (`PushSolution`), and CashTokens merge-mining declarators (`CTMD` v2 in `DeclareMiningJob.excess_data`).

## 2. Deployment

This proposal does not require a Bitcoin Cash consensus upgrade or coordinated network activation.

All Stratum V2 messages specified here operate between mining nodes, Template Providers, Job Declaration clients, pools, proxies, and mining firmware off-chain. Full nodes on the Bitcoin Cash peer-to-peer network never observe Stratum V2 framing or extension messages. Implementations may adopt each capability independently according to their role:

1. **Coinbase-Only Job Declaration (RECOMMENDED default mode on Bitcoin Cash):** Clients and non-withholding-vulnerable pools clear `DECLARE_TX_DATA` in Job Declaration `SetupConnection` and install blocks using only coinbase outputs plus `merkle_path` (`>= 32` supported), scaling seamlessly to any Adaptive Blocksize Limit Algorithm block size without sending transaction lists or calling `RequestTransactionData` on merkle-path-only Template Providers. When direct-payout coinbases can exceed `65,535` bytes, peers negotiate `0x4C54` for coinbase chunks (`0x0A`/`0x5052 0x07` on Job Declaration, `0x06` on Mining, and `0x08`/`0x09` on Template Distribution).
2. **Strict Bitcoin Cash Mode (RECOMMENDED default for transaction-serving Template Providers and Full-Template Job Declaration servers):** Template Distribution Providers serving block transactions (`RequestTransactionData`) and Full-Template Job Declaration servers (`DECLARE_TX_DATA` set) require `0x4C54` during `0x0001` handshake negotiation. If a connecting client fails to request `0x4C54`, the server responds with `RequestExtensions.Error` naming `0x4C54` in `required_extensions` and refuses to issue templates or tokens, preventing silent failures when blocks exceed 65,535 transactions, 16 MiB, or 65,535-byte coinbases.
3. **Compatibility Mode (opt-in, and merkle-path-only Template Providers):** Multi-coin or transitioning implementations MAY allow connections without `0x4C54` when intentionally constrained below legacy Bitcoin wire ceilings (at most 65,535 transactions, less than 16 MiB per reply, and coinbase payloads at most 65,535 bytes), emitting an explicit startup or connect-time warning so the ceiling is never silent. Merkle-path-only Template Distribution Providers (such as Knuth's default mode) serving Coinbase-Only clients MAY also operate without `0x03`/`0x04` transaction pushes across arbitrary Adaptive Blocksize Limit Algorithm block sizes while coinbases remain `<= 65,535` bytes, returning `template-too-large` only if a client explicitly requests `RequestTransactionData` above legacy wire limits.

## 3. Motivation

Stock Stratum V2 (`stratum-mining/sv2-spec`) assumes Bitcoin (BTC) consensus parameters and custodial pool layouts. On Bitcoin Cash, those assumptions cause deterministic failures:

1. **Adaptive Blocksize Limit Algorithm Block Size Exceeds Core Stratum V2 Field Limits:** Under CHIP-2023-04 (Adaptive Blocksize Limit Algorithm, ABLA), Bitcoin Cash blocks have a 32,000,000-byte floor (`size_limit >= 32,000,000`) and grow dynamically with transaction demand. Standard Stratum V2 imposes three hard limits:
   - `DeclareMiningJob.wtxid_list` is a `SEQ0_64K`, capping a declared block at `65,535` transactions. At Bitcoin Cash's minimum transaction size of 65 bytes (`MIN_TX_SIZE_UPGRADE9`), `65,535` transactions occupy ~4.26 MB (and ~16 to 22 MB for typical Bitcoin Cash transaction mixes), failing well below the 32 MB Adaptive Blocksize Limit Algorithm floor.
   - `ProvideMissingTransactions.unknown_tx_position_list` is `SEQ0_64K[U16]`, making any transaction past index `65,535` unaddressable.
   - Every Stratum V2 frame has a `U24` payload length (`max 16,777,215` bytes, ~16 MiB). `RequestTransactionData.Success` and `ProvideMissingTransactions.Success` require an entire block's transactions to fit inside a single frame. Even at 32 MB, a full block cannot fit in one 16 MiB message.
2. **Coinbase Output and Suffix Caps (`B0_64K`) Across Six Stratum V2 Messages:** Core Stratum V2 uses `B0_64K` (`max 65,535` bytes) for `NewExtendedMiningJob.coinbase_tx_suffix`, `DeclareMiningJob.coinbase_tx_suffix`, `SetCustomMiningJob.coinbase_tx_outputs`, `RequestPayoutOutputs.Success.coinbase_tx_outputs`, `SubmitSolution.coinbase_tx`, and `AllocateMiningJobToken.Success.coinbase_outputs`. In a direct-payout or high-fanout pool, 65,535 bytes caps coinbases around ~1,900 P2PKH outputs (and prevents `SubmitSolution` from delivering winning large-coinbase blocks back to a Template Provider), even though Bitcoin Cash consensus permits coinbases up to `MAX_TX_SIZE` (currently `1,000,000` bytes, ~29,400 P2PKH payees, and subject to future consensus increases such as 4 MB, 8 MB, or higher).
3. **Canonical Transaction Ordering (CTOR) and No SegWit:** Bitcoin Cash transactions are ordered lexicographically by `txid` (not topological order), so inserting or removing a single transaction can shift internal merkle branches. Bitcoin Cash has no SegWit, no witness transaction identifiers (`wtxid`), and no BIP141 witness commitment; naive Bitcoin template generators inject witness commitments or incremental merkle updates that produce invalid Bitcoin Cash blocks.
4. **Silent `0x0001` Extension Drops Cause Handshake Stalls:** Stratum V2 section 3.4 permits servers to discard unknown `extension_type` frames. When a client sends `RequestExtensions` (`0x0001`) immediately after `SetupConnection.Success` to discover Bitcoin Cash capabilities (`0x4C54`, `0x5052`, `0x4D4D`), a server that drops `0x0001` forces every connecting client to stall through a multi-second timeout on every reconnect.
5. **Non-Custodial Direct-Payout Pools (`0x5052`) Need Exact Coinbase Coordination:** Upstream extension `0x0003` (sv2-spec PR #203) relies on pool-controlled custody (`pool_payout`), 64-bit cumulative weights, and fixed output scripts. Non-custodial pools such as Bitcoin Cash P2Poolv2 pay every payee directly (with 128-bit window work, 10-second share updates, per-job share commitments, and dynamic covenant payout-tree outputs), which was proposed as `0x0004` (sv2-spec PR #249) and closed unmerged upstream. Without a standard Job Declaration wire extension (`0x5052`), every client must implement pool-specific HTTP sidecars.
6. **CashTokens Merge-Mining Needs Verifiable Miner Disclosure (`0x4D4D`):** Bitcoin Cash covenants can merge-mine CashTokens via an `OP_RETURN` commitment in coinbase output 0. Miners need cryptographic proof before hashing (on Extended Channels and Job Declaration) and upon winning (for token claims) that output 0 commits to their leaves and agreed fee splits rather than trusting an operator blindly.
7. **Dormant Codepaths Hide Big-Block Bugs:** If `0x4C54` only triggers above `65,535` transactions or `65,535`-byte coinbases, implementations run for months on small blocks with big-block codepaths untested until a traffic surge causes pool-wide declaration failures. Fail-fast negotiation and mandatory conformance tests eliminate that cliff.
8. **Missing Consensus-Limit Signaling and Hidden Implementation Caps:** Standard `NewTemplate` does not carry the block's live `block_size_limit`, `max_tx_size`, `max_coinbase_size`, or `min_tx_size`, leaving pure Stratum V2 pools without JSON-RPC unable to track Adaptive Blocksize Limit Algorithm growth dynamically. At the same time, some implementations impose private caps below `U24` (such as 1 MiB or 8 MiB payloads, 25,000-transaction caps, or 15-hash `merkle_path` caps) that disconnect compliant peers on large Bitcoin Cash blocks.

## 4. Why This Needs a CHIP: Multi-Stakeholder Coordination

Implementing Bitcoin Cash Stratum V2 inside a single pool repository or node fork invites protocol drift and ecosystem fragmentation. Four distinct stakeholder groups must agree on one shared specification, each with clearly bounded responsibilities:

1. **Full Nodes and Template Providers (Knuth, Bitcoin Cash Node, Flowee, bchd, and node-API bridges):**
   - Full node teams are **not required** to build Stratum V2 natively into the node binary: a pool or Job Declaration Client MAY read work over the node API (JSON-RPC `getblocktemplate`, gRPC, or Cap'n Proto), directly or through a bridge that serves Template Distribution (Section 6.1, Node Setups).
   - However, nodes remain essential stakeholders: native Template Distribution implementations (such as Knuth's C++ `sv2` endpoint) and external bridges MUST use the exact same `0x0001` and `0x4C54` wire framing whenever pushing transactions (`0x03`/`0x04`), large winning coinbases (`0x08`), or `TemplateLimits` (`0x09`), while merkle-path-only Template Distribution (Knuth's default mode) pairs naturally with Coinbase-Only Job Declaration across any Adaptive Blocksize Limit Algorithm block size; all nodes MUST provide accurate Adaptive Blocksize Limit Algorithm `sizelimit` values, non-witness templates, Canonical Transaction Ordering transaction lists, and responsive block-template refreshes (especially under faster block intervals).
2. **Miners (Sovereign Job Declaration Clients, Farm Proxies, and Translator Proxies):**
   - Miners running their own nodes (Knuth Job Declaration Client, Pickaxe, SRI Job Declaration Client) benefit directly from making Coinbase-Only Job Declaration (`DECLARE_TX_DATA` clear) the default mode for `O(log N)` block installation (including over Tor and I2P) alongside portable Full-Template failover across centralized Bitcoin Cash pools and CashTokens merge-mining. Without one CHIP, every pool and every Template Provider invents different framing workarounds, JSON-RPC sidecars, or silently fails above 16 MiB or 65,535 transactions.
   - Farms running Stratum V1 hardware reach Bitcoin Cash Stratum V2 pools through an SV1-to-SV2 Translator Proxy (Section 7.1.5). The translator follows the Bitcoin Cash rules for merkle depth and large coinbases, and the hardware needs no firmware change wherever the pool coinbase fits its Stratum V1 line limit.
3. **Mining Pools (Centralized Bitcoin Cash Pools, Multi-Coin SHA256 Pools, and Decentralized or P2Pool Networks):**
   - Centralized Bitcoin Cash-only pools only need Core Bitcoin Cash Stratum V2 (`0x0001` + `0x4C54`) plus standard Stratum V2; they do not need `0x5052` or `0x4D4D`, and remain completely free to use standard single-output custodial payouts.
   - Multi-coin SHA256 pools share Rust, C, and C++ Stratum V2 codec infrastructure with Bitcoin and need confidence that Bitcoin Cash fits inside standard Stratum V2 framing (`0x0001` + private extension identifiers `0x4000` to `0x7FFF`) without forking core parsers.
   - Decentralized and token-mining pools (such as P2Poolv2 and Pickaxe) need canonical interoperability on Requested Payout Outputs (`0x5052` plus the standard covenant payout tree) and CashTokens Merge-Mining Disclosure (`0x4D4D`).
4. **ASIC Firmware (Bitaxe / ESP-Miner, NerdQAxe, Mujina, Braiins, Commercial Firmware):**
   - Impact on ASIC firmware is minimal and MUST stay minimal so stock Stratum V2 hardware works on Bitcoin Cash from day one.
   - Hardware on Standard Channels (`NewMiningJob`) receives only the 32-byte `merkle_root` and an 80-byte header template; Standard-Channel firmware requires **zero** Bitcoin Cash-specific extension bytes to mine Adaptive Blocksize Limit Algorithm blocks or multi-megabyte coinbases.
   - Firmware maintainers are stakeholders primarily to: (a) avoid Bitcoin-only assumptions (such as hardcoding 10-minute target expectations, rejecting Bitcoin Cash network parameters, or buffering poorly on faster block times), (b) handle `0x0001` `RequestExtensions` cleanly when requesting optional features, and (c) optionally support `0x0002` (worker tracking) and `0x4D4D` (token disclosure). Extended-Channel coinbase chunking (`0x4C54` `0x07`) only affects Extended-Channel proxies and Extended-Channel firmware when direct coinbase sizes exceed 65,535 bytes.
   - Stratum V1 firmware (such as Mujina today) is outside the wire scope of this CHIP. It reaches Stratum V2 pools through a Translator Proxy and receives the whole coinbase in every `mining.notify`, so its line-length limit matters on direct-payout pools (Section 7.1.5).

## 5. Benefits

- **Full Nodes and Bridges:** Clean separation between consensus/template generation and pool payout accounting; one shared Template Distribution wire extension (`0x4C54`) scales seamlessly with the Adaptive Blocksize Limit Algorithm without modifying node RPC semantics or `U24` frame parsers.
- **Miners and Job Declaration Operators:** Compliant Job Declaration Clients gain `O(log N)` Coinbase-Only block declaration by default (including over Tor and I2P against merkle-path-only local Template Providers), seamless Full-Template scaling across Adaptive Blocksize Limit Algorithm blocks, portable switching between centralized and non-custodial P2Pool pools over one encrypted Stratum V2 connection, and cryptographic auditability for payouts and merge-mined leaves without external REST APIs.
- **Centralized and Multi-Coin Pools:** Reuse upstream Stratum V2 Noise framing, Mining Protocol, and core Job Declaration structs (`framing_sv2`, `roles_logic_sv2`, or C/C++ Stratum V2 codecs) with additive extension handlers and zero wire incompatibility on Bitcoin channels.
- **Decentralized and Direct-Payout Pools:** Standardized `0x5052` + `0x4C54` chunking removes the 65,535-byte (~1,900 payee) Job Declaration bottleneck while the standard covenant payout tree scales trustlessly to 250,000+ payees with 44 bytes of coinbase overhead.
- **ASIC Firmware:** Existing Standard-Channel Stratum V2 firmware mines Adaptive Blocksize Limit Algorithm blocks immediately with zero `0x4C54` code required, and Stratum V1 hardware joins through a Translator Proxy without firmware changes wherever the pool coinbase fits its Stratum V1 line limit.

## 6. Technical Description

### 6.1 Architecture and Connection Roles

```text
+-----------------------+ Template Dist. (Protocol 2) +------------------------+
|  BCH Full Node / TP   |<--------------------------->|   Pool / JD Client     |
| (Knuth native TP or   |  Base BCH + 0x0001 + 0x4C54 |  (P2Poolv2, Pool JDC,  |
|  node-API bridge)     |  (0x03/0x04/0x08/0x09)      |   Knuth JDC, Pickaxe)  |
+-----------------------+                             +-----------+------------+
                                                                  |
                      Job Declaration (Protocol 1: Full / CB-Only)|
                         Base BCH + 0x0001 + 0x4C54               |
                         (0x01/0x02/0x05/0x0A,                    |
                          + 0x5052 if non-custodial,              |
                          + CTMD in excess_data if merge-mining)  |
                                                                  v
+-----------------------+  Mining (Protocol 0: Std / Ext)  +-----+----------------+
|     ASIC Firmware     |<-------------------------------->|     Mining Pool      |
| (Bitaxe, NerdQAxe),   |  Std: core NewMiningJob (32B MR) |  (Centralized BCH,   |
| Farm Proxy, or SV1    |  Ext: + 0x0002, 0x4C54 (0x07),   |   Multi-Coin, or     |
| Translator Proxy      |       0x4D4D (0xCD4D), 0x4C54 06 |   P2Poolv2 Node)     |
+-----------------------+----------------------------------+----------------------+
```

**Node Setups:** The diagram shows logical roles, not required separate processes. A Bitcoin Cash node feeds Stratum V2 mining in one of three setups, and this specification governs only the Stratum V2 connections in each:

| Setup | Definition | Speed | Benefits |
|---|---|---|---|
| **Integrated Stratum V2 Full Node** (node-as-miner, for example Knuth) | One full node binary that builds templates and also runs the Job Declaration Client and the Mining Server for local devices | Lowest latency: templates and solved blocks move in memory, with no Template Distribution hop, no encoding, and no second process | One program to run; the node itself is the sovereign miner; solo fallback on its own template whenever the pool is unreachable or refuses work |
| **Native Template Provider** | A full node that serves Template Distribution (`SetupConnection` protocol `2`) itself | One binary Stratum V2 hop; the node pushes `NewTemplate` and `SetNewPrevHash` on each event instead of being polled | Any Stratum V2 pool or Job Declaration Client connects with no node-specific code; `TemplateLimits` (`0x09`) carries live consensus bounds; merkle-path-only mode serves Coinbase-Only clients at any block size |
| **Node API** (direct or bridged) | The pool or Job Declaration Client reads work over the API of the node: JSON-RPC (`getblocktemplate`, `submitblock`), gRPC, or Cap'n Proto. A bridge MAY turn that API into Template Distribution | Depends on the API: JSON-RPC sends every transaction in hex (more than twice the block size) and needs polling or long polling; gRPC and Cap'n Proto are binary and can stream new work; a bridge adds one hop | Works with any node that offers `getblocktemplate`, with no change to the node, so a node team does not have to ship Stratum V2 |

Push-based providers can make the tip switch very short. Measured on regtest with the empty-template-first order of Section 7.1.1 item 7, Knuth sends `SetNewPrevHash` 1.7 to 6.2 ms after connecting a block with 5,000 transactions left in the mempool (87 to 115 ms before the change) and 7.6 to 13.9 ms with 20,000 left (421 to 453 ms before), median of three blocks ([`k-nuth/kth#1184`](https://github.com/k-nuth/kth/pull/1184)).

An Integrated Stratum V2 Full Node connects upstream to pools through Coinbase-Only or Full-Template Job Declaration and Mining, and MAY also expose a Template Distribution listener for other pools or proxies. Every external connection it opens or accepts obeys the role rules in Section 6.2 (`0x0001`, `0x4C54`, `0x5052`, and `0x4D4D` as applicable to that sub-protocol).

A bridge on the Node API route is the Template Distribution Provider for the software behind it and follows the same row as a Native Template Provider. Bitcoin Core uses this split: Stratum V2 software reads the Cap'n Proto IPC interface of the node through [`bitcoin_core_sv2`](https://github.com/stratum-mining/sv2-apps/tree/main/bitcoin-core-sv2). One node can fill more than one setup: Knuth is an Integrated Stratum V2 Full Node and a Native Template Provider, and also answers JSON-RPC `getblocktemplate`, with mining calls over gRPC and Cap'n Proto under review in [`k-nuth/kth#1181`](https://github.com/k-nuth/kth/pull/1181) and [`k-nuth/kth#1183`](https://github.com/k-nuth/kth/pull/1183).

On the Node API route, the Template Distribution messages of `0x4C54` (`0x03`, `0x04`, `0x08`, `0x09`) do not apply to the node, but the software that builds the job MUST still apply the base rules of Section 7.1.1 and the dynamic bounds of Section 6.3, taking `size_limit` and the other bounds from the node API (such as the `sizelimit` field of `getblocktemplate`) instead of from `TemplateLimits`. A Node API client MUST NOT keep a reply size cap below a full template at the active `size_limit`, which rules out leaving library defaults such as the 4 MiB receive limit common in gRPC libraries or a default Cap'n Proto traversal limit in place. A JSON-RPC `getblocktemplate` reply carries every transaction in hex, so it is more than twice the block size (over 64 MB for a 32 MB template). Node API clients SHOULD follow new tips through events (ZeroMQ `hashblock`, long polling, gRPC server streams, or Cap'n Proto wait calls) rather than periodic polling, as Section 7.1.1 item 7 asks of Template Providers.

### 6.2 Role and Capability Matrix

| Role | Base Bitcoin Cash Rules | `0x0001` Negotiation | `0x4C54` ("LT") | `0x0002` Worker Tracking | `0x5052` Payout Outputs | `0x4D4D` Merge Disclosure |
|---|---|---|---|---|---|---|
| Template Distribution Provider (native or bridge) | MUST | MUST answer | MUST support (`0x03`, `0x04`, `0x08`, `0x09`); merkle-path-only mode MAY serve Coinbase-Only <= 64 KiB coinbases without `0x03`/`0x04` | N/A | N/A | N/A |
| Coinbase-Only Job Declaration Client / Server (RECOMMENDED default) | MUST | MUST answer | RECOMMENDED (MUST if coinbase > 65,535 B: enables `0x0A`, `0x5052 0x07`, and paired Mining `0x06`; `0x01`/`0x02`/`0x05` forbidden) | N/A | MUST if non-custodial direct payout | Forbidden (empty `CTMM` output 0 only) |
| Full-Template Job Declaration Client | MUST | MUST | MUST support (`0x01`, `0x02`, `0x05`, `0x0A`) | N/A | MUST if mining non-custodial Job Declaration | MUST send `CTMD` in `excess_data` if token root |
| Full-Template Job Declaration Server (Pool / P2Pool) | MUST | MUST answer | MUST support (`0x01`, `0x02`, `0x05`, `0x0A`) | N/A | MUST if non-custodial direct payout | MUST validate `CTMD` if token root |
| Mining Pool Server (Standard + Extended) | MUST | MUST answer | MUST (`0x06`, `0x07`) on Extended/Custom channels if >64 KiB coinbase | SHOULD grant on Extended | N/A | MUST grant and emit if merge-mining tokens |
| Extended-Channel Proxy / Job Declaration Client (Mining) | MUST | SHOULD | MUST (`0x06`, `0x07`) if handling >64 KiB coinbase | SHOULD | N/A | SHOULD if mining tokens |
| SV1-to-SV2 Translator Proxy (Section 7.1.5) | MUST | SHOULD | MUST (`0x07`) if the upstream coinbase can exceed 64 KiB | SHOULD (one worker name per Stratum V1 device on aggregated channels) | N/A | OPTIONAL (verifies `0xCD4D` on behalf of Stratum V1 devices) |
| Standard-Channel ASIC Firmware | MUST (no Bitcoin assumptions) | OPTIONAL | NOT REQUIRED (`NewMiningJob` carries 32B merkle root only) | N/A (single device) | N/A | OPTIONAL (`0xCD4D`) |

*Note on Integrated Stratum V2 Full Nodes:* A single full node binary that combines multiple roles satisfies the matching row above for each external connection it opens or accepts (upstream Job Declaration and Mining toward a pool, downstream Mining toward local ASICs, and optional external Template Distribution), while its internal node-to-miner template generation requires no Template Distribution wire hop.

*Note on the Node API route:* A node read over JSON-RPC, gRPC, or Cap'n Proto holds no row in this matrix. The pool or Job Declaration Client reading it holds its own rows, plus the Node API rules in Section 6.1.

### 6.3 Dynamic Consensus Bounds Rule

Bitcoin Cash parameters evolve via network upgrades (such as CHIP-2023-04 Adaptive Blocksize Limit Algorithm, potential future `MAX_TX_SIZE` increases to 4 MB, 8 MB, or higher up to block size, and future monetary precision upgrades). Therefore, every Bitcoin Cash Stratum V2 implementation MUST parameterize its bounds from the active consensus parameters, monetary precision (`base_unit`), and network relay fee policy (`min_relay_fee_per_kb`) at the target block height and Median Time Past (MTP) rather than hardcoding single-era constants:

- `size_limit`: Active Adaptive Blocksize Limit Algorithm block size limit of the template or parent block (at least `32,000,000` bytes on Bitcoin Cash mainnet today, growing dynamically with Adaptive Blocksize Limit Algorithm state).
- `max_tx_size`: Active consensus maximum transaction size (`1,000,000` bytes today; automatically tracks future increases).
- `max_coinbase_size`: Active consensus maximum coinbase transaction size (`max_tx_size` today; if a future consensus upgrade sets the coinbase limit equal to `size_limit` or another bound, implementations MUST track `max_coinbase_size`).
- `min_tx_size`: Consensus minimum transaction size (`65` bytes on Bitcoin Cash since Upgrade 9).
- `base_unit`: Active consensus smallest accounting unit (`10^-8` BCH = 1 satoshi today; automatically tracks future fractional-satoshi upgrades up to `10^-11` BCH inside `U64` wire fields).
- `min_relay_fee_per_kb`: Active network minimum relay fee rate expressed in `base_unit` per 1,000 bytes (`1,000 sat/kB` = `1 sat/byte` today, scaling downward to sub-satoshi per-byte rates without consensus changes).

Long-term economic rationale makes this parameterization essential. Bitcoin Cash's security model transitions over successive halvings from block subsidy to transaction fee volume under a fixed 21,000,000 BCH supply cap. As purchasing power per coin rises over decades, a legacy `1 sat/byte` relay rate or integer-satoshi fee floor can become thousands of times too expensive for ordinary commerce and automated pool unroll transactions. Protocols therefore MUST NOT bake `1 sat/byte` or single-era satoshi assumptions permanently into wire semantics; fee rates scale downward naturally through per-kilobyte rational rates (`100`, `10`, or `1 sat/kB`) today and through consensus fractional satoshis in the future.

## 7. Specification

All integers in Stratum V2 frame headers and extension payloads are **little-endian** unless explicitly specified otherwise (matching core Stratum V2). Standard Stratum V2 primitive types (`U8`, `U16`, `U24`, `U32`, `U64`, `U256`, `B0_255`, `STR0_255`, `B0_64K`, `B0_16M`, `SEQ0_255[T]`, `SEQ0_64K[T]`, `BOOL`) retain their exact `stratum-mining/sv2-spec` binary encodings:

- `U24`: 3-byte unsigned little-endian integer (max `16,777,215`).
- `B0_255` / `STR0_255`: 1-byte `U8` length prefix + raw bytes / UTF-8 string.
- `B0_64K`: 2-byte `U16` length prefix + raw bytes.
- `B0_16M`: 3-byte `U24` length prefix + raw bytes (max `16,777,215` bytes).
- `SEQ0_64K[T]`: 2-byte `U16` element count (max `65,535`) followed by `count` serialized elements of type `T`.
- Stratum V2 6-byte Frame Header: `extension_type: U16 | msg_type: U8 | msg_length: U24`.
- Channel Bit (`0x8000`): Bit 15 of `extension_type`. When set on extension `0x4C54`, wire `extension_type` is `0xCC54` (`54 cc` in little-endian bytes). When set on extension `0x4D4D`, wire `extension_type` is `0xCD4D` (`4d cd` in little-endian bytes).

### 7.1 Core Bitcoin Cash Stratum V2

#### 7.1.1 Base Bitcoin Cash Rules on Stratum V2

1. **No SegWit Witness Commitment:** Bitcoin Cash has no SegWit and no witness transaction identifier (`wtxid`). A Bitcoin Cash Template Provider MUST NOT include a BIP141 witness commitment output in `NewTemplate.coinbase_tx_outputs` (unless explicitly opted into unrelated non-witness metadata by consensus, which Bitcoin Cash does not define). A Bitcoin Cash pool or Job Declaration validator MUST reject any declared coinbase carrying a BIP141 witness commitment (`6a 24 aa 21 a9 ed ...`) and MUST treat every non-coinbase transaction as having no witness serialization.
2. **Transaction Identifier Semantics Everywhere:** Wherever core Stratum V2 names `wtxid` (notably `DeclareMiningJob.wtxid_list`), Bitcoin Cash implementations MUST populate and interpret those 32-byte hashes as standard Bitcoin Cash transaction identifiers (`txid`) in internal byte order (as hashed, matching `AllocateMiningJobToken` and `DeclareMiningJob`).
3. **Canonical Transaction Ordering (CTOR):** Because Bitcoin Cash transactions in a block (after the coinbase at index 0) MUST be sorted strictly ascending by big-endian transaction identifier (`SHA256d(tx)` interpreted in standard RPC display order, i.e., ascending when comparing reversed internal byte arrays):
   - A Bitcoin Cash Template Provider MUST emit a complete `NewTemplate` on every transaction-set change and MUST NOT rely on append-only incremental merkle updates where intermediate branches shift under Canonical Transaction Ordering.
   - `DeclareMiningJob` transaction lists (`0x01` pages followed by `DeclareMiningJob.wtxid_list`) MUST be ordered in Canonical Transaction Ordering sequence and MUST NOT contain duplicate transaction identifiers or the coinbase transaction.
4. **SigChecks Reservation:** In `CoinbaseOutputConstraints`, `coinbase_output_max_additional_sigops` MUST be treated as reserving Bitcoin Cash SigChecks budget for the pool's added coinbase outputs (typically `0` for standard P2PKH and P2SH payout outputs; reserved accurately if custom outputs contain signature opcodes).
5. **`ntime` Rolling Bounds:** Pools and Job Declaration Clients MUST clamp `ntime` rolling so shares accepted from miners satisfy Bitcoin Cash's Median Time Past (`MTP + 1 <= ntime`) and future-time consensus limit (`ntime <= node_time + 7200`), or tighter share-chain bounds where applicable.
6. **Transport Security:** Encrypted Noise (`NX` / authority-key authenticated) MUST be supported on public-facing Stratum V2 endpoints (Mining, Job Declaration, and non-localhost Template Distribution) for interoperability with SRI-based clients and pools. Plaintext local Template Distribution (e.g., localhost loopback behind a firewall) MAY be offered as an explicit non-default or localhost-only option.
7. **Faster Block Intervals (1-Minute Blocks and Rapid Tip Turnover):** With faster target block intervals such as 1-minute blocks (CHIP-2025-03), new chain tips and job refreshes arrive ten times more frequently than under 10-minute intervals. Template Providers SHOULD push new templates via event-driven node tip hooks or ZeroMQ (`hashblock`) notifications rather than multi-second RPC polling, and SHOULD emit `NewTemplate` with `future_template = true` paired immediately with `SetNewPrevHash` so pools and miners can switch onto a new chain tip at once without stalling behind multi-megabyte transaction pushes or competing tip races. On a new chain tip (especially under 1-minute blocks or large Adaptive Blocksize Limit Algorithm mempools where assembling and Canonical Transaction Ordering-sorting a full block takes measurable time), Template Providers and Integrated Stratum V2 Full Nodes SHOULD immediately emit a coinbase-only (empty) template for the new tip so hashing hardware switches onto the new chain tip with minimal stale work, followed immediately by the full fee-bearing template on that same tip (and subsequent higher-fee refresh templates as mempool fees rise). Template Providers SHOULD retain recent tip-competing templates briefly across tip changes so in-flight `SubmitSolution` shares arriving just after a reorg or tip advance can still be evaluated, while pools, Job Declaration Clients, and ASIC firmware MUST handle rapid `SetNewPrevHash` and `PayoutOutputsStale` updates gracefully without treating ordinary block-tip races as pool failures or dropping connections.

#### 7.1.2 Extensions Negotiation (`0x0001`), Fail-Fast Handshake, and Worker Tracking (`0x0002`)

Extension `0x0001` uses `extension_type = 0x0001` (channel bit clear) with three messages:

| `msg_type` | Name | Direction | Payload Layout |
|---|---|---|---|
| `0x00` | `RequestExtensions` | Client -> Server | `request_id: U16 \| requested_extensions: SEQ0_64K[U16]` |
| `0x01` | `RequestExtensions.Success` | Server -> Client | `request_id: U16 \| supported_extensions: SEQ0_64K[U16]` |
| `0x02` | `RequestExtensions.Error` | Server -> Client | `request_id: U16 \| unsupported_extensions: SEQ0_64K[U16] \| required_extensions: SEQ0_64K[U16]` |

Normative handshake rules:

1. **Immediate Reply Required (No Silent Drops):** Every Bitcoin Cash Stratum V2 server (Template Distribution, Job Declaration, and Mining) MUST implement `0x0001` and MUST reply immediately to `RequestExtensions` sent after `SetupConnection.Success` (with `RequestExtensions.Success` listing the subset granted, or `RequestExtensions.Error` if none of the requested extensions are granted or required extensions are missing). Silently discarding `0x0001` frames violates this specification.
2. **Pre-Setup Refusal:** Sending `RequestExtensions` before `SetupConnection.Success` completes MUST close the connection.
3. **Strict Bitcoin Cash Mode (RECOMMENDED Default for Transaction-Serving Template Providers and Full-Template Job Declaration):**
   - A Bitcoin Cash Template Provider serving block transaction payloads or a Full-Template Job Declaration server (`DECLARE_TX_DATA` set) in Strict Bitcoin Cash Mode requires `0x4C54`.
   - On Template Distribution: when serving full-block transaction payloads, if the client sends `RequestExtensions` without `0x4C54`, or sends `CoinbaseOutputConstraints` before negotiating `0x4C54`, the server MUST respond with `RequestExtensions.Error` (setting `required_extensions = [0x4C54]`, echoing any unsupported requested IDs, or using `request_id = 0` when closing prior to constraints if needed) and MUST NOT serve templates or tokens on that connection; closing after emitting the error or `SetupConnection.Error` / refusal prevents silent stalls. Merkle-path-only Template Providers serving Coinbase-Only clients without `RequestTransactionData` (such as Knuth's default mode) MAY omit `0x03`/`0x04` and negotiate `0x4C54` solely when supporting `> 65,535`-byte winning coinbases (`0x08`) or `TemplateLimits` (`0x09`).
   - On Full-Template Job Declaration (`DECLARE_TX_DATA` flag set in `SetupConnection`): if the client does not negotiate `0x4C54`, the server MUST reply with `RequestExtensions.Error` listing `required_extensions = [0x4C54]` and refuse `AllocateMiningJobToken` until `0x4C54` is negotiated.
   - On Coinbase-Only Job Declaration (`DECLARE_TX_DATA` clear in `SetupConnection`): the server SHOULD grant `0x4C54` when requested and MUST require `0x4C54` across both the Job Declaration connection (`0x0A`, `0x5052 0x07`) and the paired Mining connection (`0x06` `SetCustomMiningJob.CoinbaseOutputs`) whenever direct-payout coinbases can exceed `65,535` bytes.
   - A Strict Bitcoin Cash client connecting to a Bitcoin Cash transaction-serving Template Provider or Full-Template Job Declaration Server MUST request `0x4C54` immediately after `SetupConnection.Success` (and a Coinbase-Only client SHOULD request `0x4C54` whenever direct-payout coinbases may exceed `65,535` bytes). On Strict Mode Template Distribution or Full-Template Job Declaration connections, if the server omits `0x4C54` from `RequestExtensions.Success`, returns `RequestExtensions.Error`, or times out (recommended client wait: `clamp(2 * setup_rtt, 250 ms, 10 s)`), the client MUST fail over or abort with an explicit error naming missing `0x4C54` rather than silently continuing in degraded mode.
4. **Compatibility Mode (Explicit Opt-In):**
   - When configured in Compatibility Mode, a server or client MAY continue without `0x4C54` (returning `RequestExtensions.Error` with empty `required_extensions` when no extension is supported).
   - Both sides MUST log an explicit warning at connect time noting that templates exceeding 65,535 transactions, 16 MiB frame limits, or 65,535-byte coinbase fields will fail (`template-too-large` on Template Distribution, declaration error on Job Declaration).
5. **Worker Tracking (`0x0002`):** On Mining connections supporting Extended Channels, servers SHOULD accept `0x0002` (standard Stratum V2 worker-specific hashrate tracking TLV trailing `SubmitSharesExtended`) when requested after `SetupConnection.Success` and before the first channel message.

#### 7.1.3 Extension `0x4C54` ("LT"): Large Templates and Large Coinbases

Extension type `0x4C54` defines ten messages across Template Distribution (`0x03`, `0x04`, `0x08`, `0x09`), Job Declaration (`0x01`, `0x02`, `0x05`, `0x0A`), and Mining (`0x06`, `0x07`), plus partial-reply semantics for standard replies.

Receiving any `0x4C54` (or `0xCC54`) frame on a connection where `0x4C54` was not granted in `RequestExtensions.Success` MUST immediately close the connection.

##### Summary Table of `0x4C54` Messages

| `msg_type` | Wire `extension_type` | Channel Bit | Protocol | Direction | Name |
|---|---|---|---|---|---|
| `0x01` | `0x4C54` | Clear | Job Declaration (Full-Template) | Client -> Server | `DeclareMiningJob.Transactions` |
| `0x02` | `0x4C54` | Clear | Job Declaration (Full-Template) | Server -> Client | `ProvideMissingTransactions.Positions` |
| `0x03` | `0x4C54` | Clear | Template Distribution | Provider -> Client | `RequestTransactionData.Transactions` |
| `0x04` | `0x4C54` | Clear | Template Distribution | Provider -> Client | `RequestTransactionData.Kept` |
| `0x05` | `0x4C54` | Clear | Job Declaration (Full-Template) | Client -> Server | `DeclareMiningJob.CoinbaseSuffix` |
| `0x06` | `0xCC54` | Set (`0x8000`) | Mining (Extended/Custom) | Client -> Server | `SetCustomMiningJob.CoinbaseOutputs` |
| `0x07` | `0xCC54` | Set (`0x8000`) | Mining (Extended) | Server -> Client | `NewExtendedMiningJob.CoinbaseSuffix` |
| `0x08` | `0x4C54` | Clear | Template Distribution | Client -> Provider | `SubmitSolution.CoinbaseTx` |
| `0x09` | `0x4C54` | Clear | Template Distribution | Provider -> Client | `TemplateLimits` |
| `0x0A` | `0x4C54` | Clear | Job Declaration | Server -> Client | `AllocateMiningJobToken.CoinbaseOutputs` |

##### Job Declaration Mode Granting Rules

- On **Full-Template Job Declaration** (`DECLARE_TX_DATA` set in `SetupConnection`): `0x4C54` enables `0x01`, `0x02`, `0x05`, `0x0A`, and multi-chunk `0x5052` `0x07` replies (when `0x5052` is also negotiated).
- On **Coinbase-Only Job Declaration** (`DECLARE_TX_DATA` clear): a server MAY grant `0x4C54` solely to authorize `0x0A` token output chunks and multi-chunk `0x5052` `0x07` coinbase output streams (when `0x5052` is also negotiated); sending `0x01`, `0x02`, or `0x05` on a Coinbase-Only Job Declaration connection MUST close the connection.

##### Message `0x01`: `DeclareMiningJob.Transactions` (Job Declaration Full-Template, Client -> Server, `0x4C54`)

```text
request_id: U32 | txid_list: SEQ0_64K[U256]
```

- Sends zero or more pages of non-coinbase transaction identifiers (`txid` in internal byte order, Canonical Transaction Ordering sequence) **before** the core `DeclareMiningJob` carrying the same `request_id`.
- The complete declared transaction list for `request_id` is the concatenation of every `0x01` page for `request_id` in arrival order, followed by `DeclareMiningJob.wtxid_list`. Core `DeclareMiningJob` terminates the declaration list.
- When a template contains at most `65,535` non-coinbase transactions, the client sends zero `0x01` pages so the declaration is wire-identical to standard Stratum V2.
- **Bounds:**
  - Total declared transactions across pages plus `DeclareMiningJob.wtxid_list` MUST NOT exceed `floor(size_limit / min_tx_size)` (for example, `32,000,000 / 65 = 492,307` at the 32 MB Adaptive Blocksize Limit Algorithm floor, scaling automatically with `size_limit`). Exceeding this bound MUST close the connection.
  - Every `0x01` page MUST be non-empty (`len(txid_list) > 0`; receiving an empty `0x01` page MUST close the connection), and non-final pages SHOULD be filled to `65,535` entries. Total `0x01` pages for a single `request_id` MUST NOT exceed `max(16, ceil(floor(size_limit / min_tx_size) / 65535) + 1)`; exceeding this cap MUST close the connection.
  - Receiving a `0x01` page for a `request_id` whose `DeclareMiningJob` has already arrived MUST close the connection.
  - A server MUST cap buffered pending `request_id`s at **8** per connection; receiving a 9th open `request_id` MUST close the connection.

##### Message `0x02`: `ProvideMissingTransactions.Positions` (Job Declaration Full-Template, Server -> Client, `0x4C54`)

```text
request_id: U32 | unknown_tx_position_list: SEQ0_64K[U32]
```

- Requests missing non-coinbase transactions using 0-based `U32` indices across the full concatenated declared list (`0x01` pages first, then `DeclareMiningJob.wtxid_list`; coinbase excluded).
- `unknown_tx_position_list` MUST be non-empty (`len > 0`; receiving an empty `0x02` batch MUST close the connection) and contains at most `65,535` positions (`SEQ0_64K`).
- **Fail-Fast Requirement (Eliminating Dormant Paths):** Once `0x4C54` is negotiated on a Bitcoin Cash Full-Template Job Declaration server, the server SHOULD use `0x02` unconditionally for missing-transaction requests even when all requested positions fit in `U16` (`< 65,536`), ensuring the `U32` path is exercised on every single declared job. Clients that negotiate `0x4C54` MUST accept both `0x02` (`U32`) and core `ProvideMissingTransactions` (`U16`) so multi-coin servers remain interoperable.
- **Partial Replies on Core `ProvideMissingTransactions.Success`:** When the requested transactions do not all fit inside one `U24`-bounded Stratum V2 frame (`<= 16,777,215` bytes payload, or the server's configured frame limit up to `U24`):
  - The client MUST respond with core `ProvideMissingTransactions.Success` containing the **longest non-empty prefix** of the requested positions whose serialized transactions fit in one frame.
  - Because `max_tx_size <= 16,777,215` minus framing overhead (1,000,000 bytes today), every reply holds at least one transaction and the exchange strictly progresses.
  - The server MUST keep at most **one outstanding** missing-transactions request (`0x02` or core) per `request_id` at a time, verify each returned transaction's `txid` against the declared list, and send a follow-up request for any remaining missing positions until all transactions are received.
  - Sending an empty `ProvideMissingTransactions.Success` when positions were requested, or a `txid` mismatch, MUST reject the declaration or close the connection.

##### Message `0x03`: `RequestTransactionData.Transactions` (Template Distribution, Provider -> Client, `0x4C54`)

```text
template_id: U64 | transaction_list: SEQ0_64K[B0_16M]
```

- Pushes one page of serialized transactions for `template_id` in order, bounded by both `65,535` items (`SEQ0_64K`) and one `U24` frame (`<= 16,777,215` bytes payload).
- Every `0x03` page MUST contain at least one transaction (`len(transaction_list) > 0`; receiving an empty `0x03` page MUST close the connection, because core `RequestTransactionData.Success` terminates the push and already accommodates an empty or trailing list).
- In `0x4C54` Template Distribution Push Mode (activated automatically when `0x4C54` is granted in `RequestExtensions.Success`), the provider pushes every template's transaction list immediately after its `NewTemplate` (and its activating `SetNewPrevHash` if emitted together) and before the next `NewTemplate`:
  - **Full Push:** zero or more `0x03` pages, terminated by core `RequestTransactionData.Success` (`excess_data` empty, `transaction_list` carrying the remaining transactions, possibly empty).
  - The first template after negotiation and any template following an aborted push MUST be sent as a Full Push.

##### Message `0x04`: `RequestTransactionData.Kept` (Template Distribution, Provider -> Client, `0x4C54`)

```text
template_id: U64 | base_template_id: U64 | kept: B0_16M
```

- Starts a **Delta Push** for `template_id` against `base_template_id` (which MUST equal the most recent template whose complete transaction list was pushed and verified on this connection).
- `kept` is a dense bitmap over the base template's non-coinbase transactions in Canonical Transaction Ordering block order:
  - Bit `i` is `(kept[i // 8] >> (i % 8)) & 1` (least-significant bit first within each byte). Bit `1` indicates base transaction `i` is kept in `template_id`.
  - `len(kept)` MUST equal `ceil(base_count / 8)` bytes (empty `0` bytes when `base_count == 0`).
  - Unused high bits in the final byte (bits `base_count % 8` through `7` when `base_count % 8 != 0`) MUST be `0`.
  - A bitmap of any other length or with any non-zero unused high bit MUST immediately close the connection.
- Following `0x04`, the provider sends zero or more `0x03` pages of **added** transactions (those in `template_id` that were not in `base_template_id`), terminated by core `RequestTransactionData.Success` carrying the remaining added transactions.
- **Reconstruction and Mandatory Merkle Verification:**
  - The client selects the kept transactions from `base_template_id`, appends the added transactions from `0x03` + `Success`, and sorts the combined transaction set in **Canonical Transaction Ordering** sequence (ascending by big-endian transaction identifier).
  - Before accepting `template_id` as the new `base_template_id`, the client MUST compute the coinbase merkle path (index `0` placeholder `0x00 * 32` followed by the sorted transaction identifiers) and verify exact equality with `NewTemplate.merkle_path`.
  - Any merkle path mismatch, malformed frame, out-of-order `Kept` (after `0x03` pages already started for `template_id`), unknown `base_template_id`, or `template_id` not matching the latest announced template MUST close the connection.
- **Non-Blocking Backpressure and Push Cancellation:**
  - A provider MUST NOT block other connected clients on one slow receiver; pages should be produced as each connection's bounded outbound queue drains.
  - If a newer `NewTemplate` becomes ready before the previous template's `RequestTransactionData.Success` has been emitted, the provider aborts the unfinished push and emits the new `NewTemplate`.
  - A client receiving a new `NewTemplate` before `RequestTransactionData.Success` completes for the prior template MUST discard the partial transaction list **and** clear its `base_template_id` state (so the next push MUST be a Full Push; a `0x04` delta before the next completed Full Push MUST close the connection).
- If a `0x4C54` client explicitly sends core `RequestTransactionData`, the provider MAY respond with `0x03` pages followed by core `RequestTransactionData.Success` (or standard error codes `stale-template-id` / `template-id-not-found`) without mutating the push `base_template_id`. `SubmitSolution` stays wire-identical when the winning coinbase fits inside `65,535` bytes, and uses `0x08` `SubmitSolution.CoinbaseTx` chunks whenever it exceeds `65,535` bytes.

##### Message `0x05`: `DeclareMiningJob.CoinbaseSuffix` (Job Declaration Full-Template, Client -> Server, `0x4C54`)

```text
request_id: U32 | coinbase_tx_suffix_chunk: B0_16M
```

- Carries zero or more repeatable prefix chunks of the declared coinbase suffix (outputs + locktime, or outputs tail) **before** the core `DeclareMiningJob` with matching `request_id`.
- The server reconstructs `coinbase_tx_suffix` by concatenating all `0x05` chunks for `request_id` in arrival order followed by `DeclareMiningJob.coinbase_tx_suffix` (which MAY be empty if chunks delivered all bytes, or carry the tail up to `65,535` bytes).
- When the suffix fits within `65,535` bytes, the client sends zero `0x05` chunks so `DeclareMiningJob` remains byte-for-byte standard Stratum V2.
- **Bounds:** Total reconstructed coinbase size (`fixed header + coinbase_tx_prefix + extranonce + reconstructed coinbase_tx_suffix`) MUST NOT exceed active consensus `max_coinbase_size`, and buffered pending `request_id`s MUST remain within the 8-request connection cap. Every `0x05` chunk MUST be non-empty (`len(coinbase_tx_suffix_chunk) > 0`; receiving a zero-length chunk MUST close the connection), senders SHOULD fill non-final chunks close to the `U24` frame payload limit, and the chunk count for a single `request_id` MUST NOT exceed `max(16, ceil(max_coinbase_size / 65536) + 1)`. Receiving `0x05` after `DeclareMiningJob` for `request_id` or exceeding these bounds MUST close the connection.

##### Message `0x06`: `SetCustomMiningJob.CoinbaseOutputs` (Mining, Client -> Server, `0xCC54`)

```text
channel_id: U32 | request_id: U32 | coinbase_tx_outputs_chunk: B0_16M
```

- Sent on a Mining connection that negotiated `0x4C54`, with the Stratum V2 channel bit set (`extension_type = 0xCC54`).
- Carries zero or more repeatable prefix chunks of serialized coinbase outputs **before** the core `SetCustomMiningJob` with matching `(channel_id, request_id)`.
- The server concatenates all `0x06` chunks for `(channel_id, request_id)` in arrival order followed by `SetCustomMiningJob.coinbase_tx_outputs` (which carries the `CompactSize` output count at byte 0 of the combined buffer when chunked, or the trailing outputs). Note that the `CompactSize` count precedes the first output byte of the reconstructed output blob, identical to `SetCustomMiningJob.coinbase_tx_outputs` when unchunked.
- When serialized `coinbase_tx_outputs` fits within `65,535` bytes, the client sends zero `0x06` chunks.
- **Bounds:** Total resulting coinbase MUST NOT exceed active consensus `max_coinbase_size`. Every `0x06` chunk MUST be non-empty (`len(coinbase_tx_outputs_chunk) > 0`; receiving a zero-length chunk MUST close the connection), senders SHOULD fill non-final chunks close to the `U24` frame payload limit, and the chunk count for a single `(channel_id, request_id)` MUST NOT exceed `max(16, ceil(max_coinbase_size / 65536) + 1)`. At most 8 open `(channel_id, request_id)` chunk buffers per connection are allowed; exceeding these bounds or sending `0x06` for a standard channel closes the connection.

##### Message `0x07`: `NewExtendedMiningJob.CoinbaseSuffix` (Mining, Server -> Client, `0xCC54`)

```text
channel_id: U32 | job_id: U32 | coinbase_tx_suffix_chunk: B0_16M
```

- Sent on a Mining connection that negotiated `0x4C54` to an Extended Channel, with the Stratum V2 channel bit set (`extension_type = 0xCC54`).
- Standard Channels (`NewMiningJob`) never receive `0x07` because they only receive a 32-byte `merkle_root`.
- Carries zero or more repeatable prefix chunks of `coinbase_tx_suffix` **before** the core `NewExtendedMiningJob` with matching `(channel_id, job_id)`.
- The client concatenates all `0x07` chunks for `(channel_id, job_id)` in arrival order followed by `NewExtendedMiningJob.coinbase_tx_suffix`. When the suffix fits within `65,535` bytes, the pool sends zero `0x07` chunks.
- **Bounds and Tip Changes:** Total reconstructed coinbase MUST NOT exceed active consensus `max_coinbase_size`. Every `0x07` chunk MUST be non-empty (`len(coinbase_tx_suffix_chunk) > 0`; receiving a zero-length chunk MUST close the connection), senders SHOULD fill non-final chunks close to the `U24` frame payload limit, and the chunk count for a single `(channel_id, job_id)` MUST NOT exceed `max(16, ceil(max_coinbase_size / 65536) + 1)` (exceeding these bounds closes the connection). If a `SetNewPrevHash` or a different `job_id` arrives before a partial `0x07` sequence completes with its `NewExtendedMiningJob`, the client drops stale partial `0x07` chunks for unfinished prior jobs.

##### Message `0x08`: `SubmitSolution.CoinbaseTx` (Template Distribution, Client -> Provider, `0x4C54`)

```text
template_id: U64 | coinbase_tx_chunk: B0_16M
```

- Carries zero or more repeatable prefix chunks of the full serialized winning coinbase transaction **before** core `SubmitSolution` (`0x76`) carrying the same `template_id`.
- The provider reconstructs `coinbase_tx` by concatenating all `0x08` chunks for `template_id` in arrival order followed by `SubmitSolution.coinbase_tx` (which MAY be empty if `0x08` carried the entire transaction, or carry the tail up to `65,535` bytes).
- When the winning coinbase fits within `65,535` bytes, the client sends zero `0x08` chunks so `SubmitSolution` remains byte-for-byte standard Stratum V2.
- **Bounds:** Total reconstructed coinbase size MUST NOT exceed the `max_coinbase_size` reported for `template_id` (or active consensus `max_coinbase_size`). Every `0x08` chunk MUST be non-empty (`len(coinbase_tx_chunk) > 0`; receiving a zero-length chunk MUST close the connection), senders SHOULD fill non-final chunks close to the `U24` frame payload limit, and the chunk count for a single `template_id` MUST NOT exceed `max(16, ceil(max_coinbase_size / 65536) + 1)`. A provider MUST buffer at most **4** open `template_id` chunk sequences per connection (covering active and tip-competing templates); exceeding 4 open buffers, exceeding the per-request chunk cap, or receiving an empty, oversized, or malformed chunk MUST close the connection.

##### Message `0x09`: `TemplateLimits` (Template Distribution, Provider -> Client, `0x4C54`)

```text
template_id: U64 | block_size_limit: U64 | max_tx_size: U64 | max_coinbase_size: U64 | min_tx_size: U32
```

- Fixed 36-byte payload emitted by a `0x4C54` Template Provider immediately after `NewTemplate` (and its activating `SetNewPrevHash`, if emitted together) and before any `0x03` or `0x04` transaction push frames for `template_id`.
- Announces the exact active consensus bounds governing `template_id`: `block_size_limit` (active Adaptive Blocksize Limit Algorithm block size limit), `max_tx_size`, `max_coinbase_size`, and `min_tx_size`.
- **Bounds and Compatibility:** A client MUST close the connection if any limit in `0x09` is zero, if `max_tx_size > block_size_limit`, if `max_coinbase_size > block_size_limit`, if `min_tx_size > max_tx_size`, if `min_tx_size > max_coinbase_size`, if `template_id` does not match the latest announced `NewTemplate`, or if `0x09` arrives after `0x03` or `0x04` push frames have already started for `template_id`. Compliant CHIP-2026-12 Template Providers MUST emit `0x09` for every announced template. For smooth transition with earlier `0x4C54` Template Provider builds that omit `0x09`, a client MAY fall back to its last-known RPC or chain-floor consensus bounds if `0x03`/`0x04` arrives directly after `NewTemplate`, while treating `0x09` as authoritative whenever received.

##### Message `0x0A`: `AllocateMiningJobToken.CoinbaseOutputs` (Job Declaration, Server -> Client, `0x4C54`)

```text
request_id: U32 | coinbase_tx_outputs_chunk: B0_16M
```

- Carries zero or more repeatable prefix chunks of serialized coinbase outputs **before** core `AllocateMiningJobToken.Success` (`0x51`) carrying the same `request_id`.
- The client reconstructs `coinbase_outputs` by concatenating all `0x0A` chunks for `request_id` in arrival order followed by `AllocateMiningJobToken.Success.coinbase_outputs` (which MAY be empty if chunks delivered all bytes, or carry the tail up to `65,535` bytes).
- When a pool's required or placeholder payout outputs fit within `65,535` bytes (the normal case for standard custodial pools and small payout sets), the server sends zero `0x0A` chunks so `AllocateMiningJobToken.Success` remains byte-for-byte standard Stratum V2.
- **Bounds:** Total reconstructed `coinbase_outputs` MUST NOT exceed active consensus `max_coinbase_size`. Every `0x0A` chunk MUST be non-empty (`len(coinbase_tx_outputs_chunk) > 0`; receiving a zero-length chunk MUST close the connection), senders SHOULD fill non-final chunks close to the `U24` frame payload limit, and the chunk count for a single `request_id` MUST NOT exceed `max(16, ceil(max_coinbase_size / 65536) + 1)`. A client MUST buffer at most **8** open `request_id` chunk sequences per Job Declaration connection; receiving a `0x0A` chunk after `AllocateMiningJobToken.Success` for `request_id`, overflowing `max_coinbase_size`, or exceeding the per-request chunk cap or 8 pending buffers MUST close the connection.

##### Frame Ceiling and Merkle Path Depth Rules

- **Full `U24` Frame Acceptance:** On any connection where `0x4C54` is granted, both client and server MUST accept valid frames up to the full `U24` wire payload limit (`16,777,215` bytes, plus Noise AEAD overhead on encrypted links) for chunked messages (`0x03`, `0x05`, `0x06`, `0x07`, `0x08`, `0x0A`, and `0x5052` `0x07`), `ProvideMissingTransactions.Success`, and `RequestTransactionData.Success`. Implementations MUST NOT enforce lower private frame caps (such as 1 MiB or 8 MiB) or static transaction-count caps (such as 25,000) below `floor(block_size_limit / min_tx_size)` on `0x4C54`-negotiated links.
- **Merkle Path Depth (`merkle_path >= 32`):** Every Bitcoin Cash Stratum V2 implementation (Template Distribution, Job Declaration, and Extended Mining Channels) MUST accept `merkle_path` lists of depth at least `32` (covering `2^32 = 4.29` billion transactions, matching `0x02` `U32` positions, rather than Bitcoin-sized 15- or 16-branch caps) and MAY accept the full `SEQ0_255` wire bound of `255`.

#### 7.1.4 Coinbase-Only Job Declaration (Recommended Default Mode)

**Coinbase-Only Job Declaration** (Job Declaration `SetupConnection` with the `DECLARE_TX_DATA` flag bit `0x01` clear) is the **RECOMMENDED default Job Declaration mode on Bitcoin Cash** whenever the pool's payout rules neutralize block withholding (such as non-custodial share-chain pools with on-chain winning-block verification, or trusted and solo declarators) and the job does not merge-mine CashTokens. Under the Adaptive Blocksize Limit Algorithm, uploading full 32 MB, 256 MB, or multi-gigabyte mempools over Job Declaration or polling `RequestTransactionData` every 1-minute or 10-minute block introduces latency and bandwidth penalties that are completely unnecessary when the declarator's own full node already holds and validates the block. In Coinbase-Only mode, a miner builds blocks of any size the Adaptive Blocksize Limit Algorithm permits and proves its coinbase in `O(log N)` space (`<= 32` sibling hashes, at most `1,024` bytes for up to `2^32` transactions), making custom transaction selection practical over residential links, slow relays, Tor, and I2P, and pairing directly with merkle-path-only Template Distribution Providers (such as Knuth's default Stratum V2 mode in [`docs/sv2.md`](https://github.com/k-nuth/kth/blob/master/docs/sv2.md)). Full-Template Job Declaration (`DECLARE_TX_DATA` set + `0x4C54` `0x01`..`0x05`) remains the required choice only when a centralized Pay-Per-Share pool requires transaction inspection against withholding, when a declarator wants pool-side redundant block propagation (`PushSolution`), or when declaring CashTokens merge-mining leaves (`CTMD` v2 in `DeclareMiningJob.excess_data`).

##### Wire Flow and Extension Coordination

1. **Setup Flags:** The Job Declaration client sends `SetupConnection` with protocol `1` (`JobDeclaration`) and `DECLARE_TX_DATA` (`0x00000001`) **clear**; the paired Mining connection opens an Extended Channel negotiating `REQUIRES_WORK_SELECTION` (bit 1).
2. **Token Allocation and Payout Retrieval:** The client calls `AllocateMiningJobToken` (and queries `0x5052` `RequestPayoutOutputs` on non-custodial pools), skips `DeclareMiningJob` and `0x4C54` `0x01`/`0x02`/`0x05` completely, and installs jobs on its Mining connection via `SetCustomMiningJob` carrying the assembled coinbase outputs and private `merkle_path` (which Mining servers MUST accept up to depth `>= 32`).
3. **Large-Coinbase Coordination (`0x4C54`):** Sending `0x4C54` `0x01`, `0x02`, or `0x05` on a Coinbase-Only Job Declaration connection MUST close the connection immediately. However, negotiating `0x4C54` on the Coinbase-Only Job Declaration connection authorizes `0x0A` (`AllocateMiningJobToken.CoinbaseOutputs`) and `0x5052` `0x07` (`PayoutOutputs.Chunk`), and negotiating `0x4C54` on the paired Mining connection authorizes `0x06` (`SetCustomMiningJob.CoinbaseOutputs`) whenever direct-payout coinbases exceed `65,535` bytes.
4. **Merkle-Path-Only Template Provider Pairing:** A Coinbase-Only Job Declaration client connected locally to a merkle-path-only Template Provider (such as Knuth's default `sv2` configuration) reads `NewTemplate` (including `NewTemplate.merkle_path`) and `SetNewPrevHash` directly without ever invoking `RequestTransactionData`, and delivers any solved block back to its node via `SubmitSolution` (preceded by `0x4C54` `0x08` chunks whenever the winning coinbase exceeds `65,535` bytes).

##### Standard Refusal and Fallback Handshake

A pool configured to disallow Coinbase-Only (for example, a centralized Pay-Per-Share pool protecting against hidden-block withholding) MUST reject a `SetupConnection` whose `DECLARE_TX_DATA` bit is clear by replying with `SetupConnection.Error` carrying `error_code = "unsupported-feature-flags"` and `flags = 0x00000001` (`DECLARE_TX_DATA`). That explicit flag bit signals cleanly to a compliant Job Declaration client that it may retry `SetupConnection` in Full-Template mode (`DECLARE_TX_DATA` set, paired with `0x4C54`) on the same connection instead of guessing blindly or disconnecting without fallback.

##### Validation Boundary, Block Broadcast, `PushSolution`, and Merge-Mining

- **Pool Validation Scope:** On a Coinbase-Only `SetCustomMiningJob`, the pool validates the block header fields (`prev_hash`, `nbits`, version mask, `ntime` bounds), `merkle_path` length (`>= 32` supported), coinbase structure (`coinbase_tx_version`, `coinbase_tx_input_nSequence`, `coinbase_tx_locktime`, `coinbase_prefix`, exact payout outputs, active `max_coinbase_size`), and share proof of work. Because the pool never receives the non-coinbase transactions, it cannot verify hidden transactions, Canonical Transaction Ordering, transaction fees, or hidden block size.
- **Declarator Broadcast Responsibility:** Only the declarator holds the full block (`block_available = false` on the pool). The declarator MUST validate and broadcast the complete winning block immediately upon finding a block-target solution; the pool MUST NOT broadcast an incomplete substitute.
- **`PushSolution` Semantics:** If a client sends core `PushSolution` on a Coinbase-Only Job Declaration connection, it matches no pool-held Full-Template declaration and MUST be ignored silently (neither answered nor treated as a protocol error closing the connection).
- **CashTokens Merge-Mining:** Because Coinbase-Only sends no `DeclareMiningJob.excess_data` carrying `CTMD` v2 leaf disclosures, Coinbase-Only jobs MUST NOT merge-mine CashTokens and MUST carry the exact empty `CTMM` commitment in coinbase output 0 whenever output 0 carries `CTMM`.

##### Reference Implementations for Compatibility

Implementers targeting full compatibility with deployed Bitcoin Cash Coinbase-Only Job Declaration and merkle-path-only Template Distribution can click directly into the reference documentation in [`CyberAshven/BitcoinCash-p2poolv2`](https://github.com/CyberAshven/BitcoinCash-p2poolv2) ([`docs/bch-job-declaration.md`](https://github.com/CyberAshven/BitcoinCash-p2poolv2/blob/main/docs/bch-job-declaration.md)) and [`k-nuth/kth`](https://github.com/k-nuth/kth) ([`docs/sv2.md#template-flow`](https://github.com/k-nuth/kth/blob/master/docs/sv2.md#template-flow)). In particular, P2Poolv2's policy and deployment details remain linked directly in `BitcoinCash-p2poolv2` for implementers who want exact compatibility without overloading the universal wire specification: [Coinbase-Only rules and open-access rationale](https://github.com/CyberAshven/BitcoinCash-p2poolv2/blob/main/docs/bch-job-declaration.md#coinbase-only), [configuration keys such as `sv2_coinbase_only`](https://github.com/CyberAshven/BitcoinCash-p2poolv2/blob/main/docs/bch-job-declaration.md#running-it), [binary version-5 token layout, `donation=` and `min-payout=` mining-identity options, and 120-second / 64-token eviction lifecycle](https://github.com/CyberAshven/BitcoinCash-p2poolv2/blob/main/docs/bch-job-declaration.md#job-tokens), [declared coinbase validation rules](https://github.com/CyberAshven/BitcoinCash-p2poolv2/blob/main/docs/bch-job-declaration.md#rules-a-declared-job-must-meet), [the optional `POST /jd_prepare` HTTP endpoint](https://github.com/CyberAshven/BitcoinCash-p2poolv2/blob/main/docs/bch-job-declaration.md#read-only-preparation-for-an-external-declarator), and [encrypted Noise and two-node Bitcoin Cash Node regtest harnesses](https://github.com/CyberAshven/BitcoinCash-p2poolv2/blob/main/docs/bch-job-declaration.md#tests).

#### 7.1.5 Stratum V1 Translator Proxies

A Translator Proxy, such as the SRI Translator ([`stratum-mining/sv2-apps`, `miner-apps/translator`](https://github.com/stratum-mining/sv2-apps/tree/main/miner-apps/translator)), accepts Stratum V1 connections from mining devices and opens Stratum V2 Extended Channels upstream, one per device or one aggregated channel for many devices. Upstream is a pool, or the Mining Server of a Job Declaration Client; Coinbase-Only and Full-Template Job Declaration are invisible to the Stratum V1 devices. Stratum V1 itself is outside this specification. These rules cover the Stratum V2 side and the translation boundary. On Bitcoin Cash, a Translator Proxy:

1. **Merkle Depth:** MUST accept `NewExtendedMiningJob.merkle_path` of depth at least `32` (Section 7.1.3) and forward every entry in the `merkle_branch` list of `mining.notify`, with no Bitcoin-sized 15- or 16-branch cap.
2. **Large Coinbases:** MUST negotiate `0x4C54` on its upstream Mining connection whenever the upstream coinbase can exceed `65,535` bytes (such as on a direct-payout pool), reassemble the `0x07` `NewExtendedMiningJob.CoinbaseSuffix` chunks with the core suffix, and send the whole suffix as `coinb2`.
3. **Stratum V1 Line Length:** `mining.notify` carries `coinb1` and `coinb2` in hex, so a coinbase of `max_coinbase_size` bytes needs a JSON line of about `2 * max_coinbase_size` bytes plus about 67 bytes per merkle branch (just over `2,000,000` bytes at the `1,000,000`-byte limit of today). A Translator Proxy MUST NOT cap outgoing lines below that, and Stratum V1 firmware that mines direct-payout pools SHOULD accept lines of that length (an open change for Mujina, [`256foundation/mujina#155`](https://github.com/256foundation/mujina/pull/155), raises its pool message cap from 64 KiB to 2 MiB for this reason). Standard-Channel Stratum V2 firmware receives only the 32-byte `merkle_root`, but a Stratum V1 device receives the whole coinbase on every job, so pools with very large payee sets SHOULD weigh that cost when choosing between direct coinbase outputs and the standard covenant payout tree (Section 7.2.3).
4. **Worker Identity:** On an aggregated channel, a Translator Proxy SHOULD negotiate `0x0002` and send the name of each Stratum V1 worker with its shares, so the pool still sees hashrate per worker. The SRI Translator already does this when the upstream grants `0x0002`.
5. **Tip Changes and Refreshes:** Stratum V1 has no future jobs. A Translator Proxy holds a `future_job` until the matching `SetNewPrevHash` arrives and then sends `mining.notify` with `clean_jobs = true`. A later job on the same tip (the full template after an empty-template-first job from Section 7.1.1 item 7, or a fee refresh) SHOULD go out with `clean_jobs = false`, so shares on the earlier job of that tip stay valid.
6. **Coinbase Integrity:** The pool or Job Declaration Client owns the coinbase. A Translator Proxy MUST NOT add a witness commitment or change any coinbase byte other than the extranonce it assigns to each Stratum V1 device.
7. **Merge-Mining Disclosure:** Stratum V1 has no counterpart to `0x4D4D`. A Translator Proxy MAY negotiate `0x4D4D` upstream and verify or log `JobLeaves` (`0xCD4D`) on behalf of its Stratum V1 devices.

### 7.2 Non-Custodial and P2Pool Job Declaration Payouts (`0x5052`) and Standard Covenant Payout Tree

Support for `0x5052` is OPTIONAL for centralized pools (which remain free to use custodial payouts) and MANDATORY for non-custodial direct-payout pools (such as Bitcoin Cash P2Poolv2) serving Stratum V2 Job Declaration.

#### 7.2.1 Why Standard `0x0003` Fails Non-Custodial Direct-Payout Pools

| Property | Upstream `0x0003` (sv2-spec PR #203) | Bitcoin Cash Non-Custodial P2Pool (`0x5052`) |
|---|---|---|
| Custody model | Remainder goes to operator-controlled `pool_payout` | Zero operator custody; every payee paid directly |
| Output ordering | `pool_payout`, payouts, fixed, client outputs | Output 0 = `CTMM` commitment, Pay-Per-Last-N-Shares outputs, padding, share commitment last |
| Weight arithmetic | 64-bit weights (`max ~1.84e19`) | 128-bit window work (`~10^21` on mainnet) |
| Share commitment | No provision | Per-miner, per-share `OP_RETURN` binding `coinbase_prefix` and share header |
| Update cadence | Periodic weight tables | Every share (~10 seconds), changing anchor and split |
| Covenant overflow | Fixed payee scripts + scalar weights only | Tree root script embeds exact base-unit sum `V` and output hash `H`; cannot be derived from static weights |

#### 7.2.2 Negotiation and Messages (`0x5052`)

`0x5052` is negotiated via `RequestExtensions` (`0x0001`) immediately after `SetupConnection.Success` on a Job Declaration connection (either Full-Template or Coinbase-Only), together with `0x4C54` when supported. A pool serving mining plus Job Declaration grants `0x5052` to Job Declaration connections; a Mining connection or Template Distribution Provider MUST NOT grant `0x5052`. Receiving a `0x5052` frame on a connection that did not negotiate `0x5052` MUST close the connection.

Every frame carries `extension_type = 0x5052` with the channel bit clear. Integers are little-endian and `prev_hash` uses the exact byte order of `SetCustomMiningJob.prev_hash`.

| `msg_type` | Name | Direction | Summary |
|---|---|---|---|
| `0x00` | `RequestPayoutOutputs` | Client -> Pool | Request exact coinbase outputs and scriptSig prefix for a job token |
| `0x01` | `RequestPayoutOutputs.Success` | Pool -> Client | Returns outputs (tail if `0x07` chunks preceded), version/sequence/locktime, `coinbase_prefix` |
| `0x02` | `RequestPayoutOutputs.Error` | Pool -> Client | Refusal or staleness error code |
| `0x03` | `PayoutOutputsStale` | Pool -> Client | Push notification when share-chain anchor or Bitcoin Cash tip moves |
| `0x04` | `VerifyPayoutOutputs` | Client -> Pool | Independent verification against a second peer node |
| `0x05` | `VerifyPayoutOutputs.Success` | Pool -> Client | Deterministic recomputed output set for byte-for-byte comparison |
| `0x06` | `VerifyPayoutOutputs.Error` | Pool -> Client | Verification error or rate-limit code |
| `0x07` | `PayoutOutputs.Chunk` | Pool -> Client | Repeatable `B0_16M` output chunks when outputs exceed `65,535` bytes (requires `0x4C54`) |

##### Message `0x00`: `RequestPayoutOutputs` (Client -> Pool)

| Field | Type | Meaning |
|---|---|---|
| `request_id` | `U32` | Correlation identifier echoed in reply |
| `mining_job_token` | `B0_255` | Token from `AllocateMiningJobToken.Success` |
| `available_payout_value` | `U64` | Total active consensus base units distributed (satoshis today; must equal template `coinbase_tx_value_remaining`) |
| `height` | `U32` | Template block height (must be `>= 1`) |
| `prev_hash` | `U256` | Template previous block hash |
| `nbits` | `U32` | Template compact difficulty target |
| `coinbase_script_head` | `B0_255` | ScriptSig prefix before coinbase tag (BIP34 height push + optional client node push, at most `23` bytes) |
| `operator_name` | `STR0_255` | Configured operator/pool tag string, or empty |
| `node_subversion` | `STR0_255` | BIP14 subversion of template-building node (e.g., `/Knuth:1.9.0/`), or empty |

##### Message `0x01`: `RequestPayoutOutputs.Success` (Pool -> Client)

| Field | Type | Meaning |
|---|---|---|
| `request_id` | `U32` | Echoed from `RequestPayoutOutputs` |
| `flags` | `U32` | Bit 0 = `EXACT_OUTPUTS` (`0x00000001`); all other bits zero |
| `coinbase_tx_version` | `U32` | Required coinbase version (on P2Poolv2: `2`) |
| `coinbase_tx_input_nSequence` | `U32` | Required input sequence (on P2Poolv2: `0xfffffffe`) |
| `coinbase_tx_locktime` | `U32` | Required lock time (on P2Poolv2: `height - 1`) |
| `coinbase_tx_outputs` | `B0_64K` | `CompactSize` output count + serialized outputs (or trailing bytes after any `0x07` `PayoutOutputs.Chunk` frames; may be empty if `0x07` carried the entire payload) |
| `coinbase_prefix` | `B0_255` | `coinbase_script_head` followed by push of deterministic coinbase tag |

##### Messages `0x02`, `0x03`, `0x04`, `0x05`, `0x06`, `0x07`

- **`0x02` `RequestPayoutOutputs.Error`:** `request_id: U32 | error_code: STR0_255`.
- **`0x03` `PayoutOutputsStale`:** empty payload (0 bytes). Sent whenever the token-anchoring share or active Bitcoin Cash block tip changes. Client keeps mining its last valid installed job, allocates a fresh token, and re-requests outputs without failing over on staleness alone.
- **`0x04` `VerifyPayoutOutputs`:** identical to `0x00` `RequestPayoutOutputs` with `user_identifier: STR0_255` inserted immediately after `mining_job_token` (using the exact `AllocateMiningJobToken.user_identifier` identity). Asks a second node that did NOT issue the token to deterministically recompute the outputs without storing state or allocating tokens.
- **`0x05` `VerifyPayoutOutputs.Success`:** identical layout to `0x01` `RequestPayoutOutputs.Success` (preceded by `0x07` chunks if `> 65,535` bytes and `0x4C54` is negotiated).
- **`0x06` `VerifyPayoutOutputs.Error`:** identical layout to `0x02` `RequestPayoutOutputs.Error`.
- **`0x07` `PayoutOutputs.Chunk`:** `request_id: U32 | coinbase_tx_outputs_chunk: B0_16M` (Pool -> Client, `extension_type = 0x5052`, channel bit clear).
  - MUST NOT be sent unless **both** `0x5052` and `0x4C54` were granted on the Job Declaration connection.
  - Every `0x07` chunk MUST be non-empty (`len(coinbase_tx_outputs_chunk) > 0`; receiving a zero-length chunk MUST close the connection), non-final chunks SHOULD be filled close to the `U24` frame payload limit, the chunk count for a single `request_id` MUST NOT exceed `max(16, ceil(max_coinbase_size / 65536) + 1)`, and clients MUST buffer at most **8** open `request_id` chunk sequences per Job Declaration connection (exceeding these bounds closes the connection).
  - When serialized `coinbase_tx_outputs` exceeds `65,535` bytes (up to active consensus `max_coinbase_size`), the pool emits one or more `0x07` `PayoutOutputs.Chunk` frames in order followed by `0x01` (or `0x05`) with matching `request_id`.
  - The client concatenates all `0x07` chunks for `request_id` followed by `0x01`/`0x05.coinbase_tx_outputs`. The reconstructed buffer starts with the `CompactSize` output count followed by all serialized outputs.
  - If `0x4C54` was NOT negotiated on the Job Declaration connection and serialized outputs exceed `65,535` bytes, the pool MUST return `0x02`/`0x06` Error with `payout-outputs-too-large` (preserving strict backwards compatibility with `0x5052`-only clients).
  - Clients then pass the resulting large outputs over Mining (`0x4C54` `0x06` + `SetCustomMiningJob`) and Full-Template Job Declaration (`0x4C54` `0x05` + `DeclareMiningJob`).

##### Rules, Limits, and Error Codes (`0x5052`)

- **Open Token Sets:** A Job Declaration connection MAY hold sets for at most **8** open tokens; requesting a 9th closes the connection.
- **Verify Rate and Anchor Depth Limits:** A node limits `VerifyPayoutOutputs` to **1 in-flight request** and at most **4 requests per second** per connection (`verify-rate-limited` without closing the connection), and rejects anchors more than `MAX_VERIFY_ANCHOR_DEPTH = 100` shares below its confirmed tip (`unknown-anchor`).
- **Error Codes (non-fatal; connection stays open unless malformed):**

| Error Code | Condition |
|---|---|
| `invalid-mining-job-token` | Token unknown, expired, used, or fails decode in verify |
| `stale-payout-outputs` | Token's share-chain anchor or Bitcoin Cash template tip/bits moved |
| `invalid-request` | Unresolved identity, height 0, missing height push or >23B `coinbase_script_head`, invalid value |
| `payout-outputs-too-large` | Outputs exceed active `max_coinbase_size`, or exceed `65,535` bytes when `0x4C54` is not negotiated |
| `payout-outputs-unavailable` | No Pay-Per-Last-N-Shares weights available for window / node not in share-chain payout mode |
| `unknown-anchor` | Verify anchor missing, uncached, missing Bitcoin Cash header, or >100 shares deep |
| `verify-rate-limited` | Verify concurrency (>1) or rate (>4/s) exceeded |

#### 7.2.3 Standard Covenant Payout Tree (Overflow Past `max_coinbase_size` or Token Cap `T`)

When a pool's payee count exceeds what fits in its coinbase budget `C` (either active consensus `max_coinbase_size` on no-token shares, or `T = 3,072` bytes on token shares whose single-input claim must hash the coinbase in virtual machine script), the standard overflow mechanism is a **keyless Bitcoin Cash covenant payout tree**:

1. **Canonical Smallest-First Ordering:** Aggregate payees by locking bytecode (allowed payee types: `P2PKH`, `P2SH20`, `P2SH32`), sort ascending by credited weight `w_i` (tie-break lexicographically by locking bytecode). Payees `1..j` whose cumulative output sizes fit inside budget `P = C - S` (where `S` covers fixed coinbase overhead + `CTMM` output 0 + 44-byte P2SH32 tree root + worst-case padding + share commitment) are paid directly in the coinbase with **zero fee and no dust floor**.
2. **Straddle Rule:** If all payees fit inside `P + 44`, omit the tree output and pay everyone directly. Otherwise, the first payee that does not fit and every larger payee after it move into the payout tree. Payees are never split across direct and tree outputs.
3. **Tree Shape and Fan-Out:** Group tree leaves in canonical order with fan-out `F = 500` outputs per node transaction (`1` transaction up to `500` tree payees; `2` levels up to `250,000` tree payees). Each internal or leaf-parent node is a `P2SH32` output whose redeem script commits to exact child outputs, zero tokens on all outputs, exact input value `V`, `nVersion = 2`, `nLockTime = 0`, `nSequence = 0xffffffff`, single input, and deterministic zero filler `Z = 8 * k` bytes for virtual machine operation and hash budget using Bitcoin Cash 2022 introspection and 2026 loop opcodes (`OP_BEGIN` / `OP_UNTIL`).
4. **Deterministic Output Commitment (`H`):** For `k` serialized outputs `out_0..out_{k-1}`: `acc_0 = empty`, `acc_{i+1} = SHA256(acc_i || out_i)`, `H = acc_k`.
5. **Fee Variants and Dust:** Rather than hardcoding integer satoshi-per-byte fees forever, the root covenant commits to three pre-computed fee-rate variants defined as rational rates in active consensus base units per 1,000 bytes (`ceil(size * rate_per_kb / 1000)` per node transaction, distributed proportionally across tree payees so each payee `i` funds `phi_i = ceil(s_i * rate_per_kb / 1000) + ceil(O * rate_per_kb / (1000 * n))`). Bitcoin Cash P2Poolv2's initial baseline uses `[1000, 2000, 3000]` satoshis per kilobyte (`1`, `2`, and `3` satoshis per byte, costing approximately `42 satoshis` per payee at `1,000 sat/kB` for 500 P2PKH outputs). Because Bitcoin Cash nodes already account relay fees per kilobyte, future share-version upgrades can lower these variants seamlessly to sub-satoshi per-byte rates (such as `100`, `10`, or `1 sat/kB`, and fractional-satoshi equivalents once activated) as network relay policies and dust limits fall. Filling the zero-fee, dust-exempt direct coinbase up to `max_coinbase_size` first and keeping tree fee variants rational and upgradeable guarantees that neither small miners nor tree payees are trapped by high per-byte fee floors as the network appreciates. Any tree leaf falling below the active relay dust threshold at the highest permitted variant merges into the largest payee until all tree outputs satisfy relay dust rules.
6. **Trustless Execution:** Tree unroll transactions have no signatures, known transaction identifiers as soon as the block is found, and are broadcast by every node once the coinbase reaches `100` confirmations (`COINBASE_MATURITY`).

### 7.3 CashTokens Merge-Mining Disclosure (`0x4D4D` and `CTMD` v2)

CashTokens Merge-Mining Disclosure (`0x4D4D`) is OPTIONAL for pools that do not merge-mine CashTokens and MANDATORY whenever a pool or Full-Template Job Declaration declarator commits a non-empty CashTokens merge-mining root in coinbase output 0.

All integers are little-endian. `SHA256` is single SHA-256; `HASH256` is double SHA-256. Hashes are written in internal byte order (never reversed).

#### 7.3.1 Output 0 (`CTMM` v2, 53 bytes) and `CTMD` v2

Coinbase output 0 is the 53-byte `CTMM` v2 record:

```text
Offset  Len  Value
0       8    00 00 00 00 00 00 00 00   value 0 satoshis
8       1    2c                        scriptPubKey length (44 bytes)
9       1    6a                        OP_RETURN
10      1    2a                        push 42 bytes
11      4    43 54 4d 4d               "CTMM"
15      1    02                        format version 2
16      32   root                      32-byte auxiliary merkle root (all zero when empty)
48      1    h                         tree height (0..16)
49      4    salt                      u32 LE
```

The exact empty commitment is `root = 0x00 * 32`, `h = 0`, `salt = 0`.

A `CTMD` v2 disclosure blob serializes the exact leaves behind a non-empty `CTMM` root:

```text
Offset  Len   Field
0       4     "CTMD" (43 54 4d 44)
4       1     02 (version)
5       1     n (leaf count, 0..16)
Repeated n times:
        169   TokenLeaf preimage:
                "CTML" (4) | 02 (1) | category (32) | lock_hash (32) |
                state_hash (32) | payout_hash (32) | target_bits (u32, 4) | ext (32)
        1     split_flag (0x00 if ext == 0x00*32; 0x01 if split preimage follows)
        [69]  TokenSplit preimage (present only when split_flag == 0x01):
                0x03 (1) | d_bps (u16, 2) | d_hash (32) | f_bps (u16, 2) | f_hash (32)
```

Specifically, the 69-byte `TokenSplit` preimage encodes `(0x03 || d_bps u16le || d_hash 32 || f_bps u16le || f_hash 32)` where `ext = SHA256(split_preimage)`, `d_bps, f_bps <= 10,000`, rate `0` pairs with an all-zero 32-byte hash, rate `> 0` pairs with a non-zero `HASH256(locking_bytecode)`, and two zero rates MUST use `ext = 0x00 * 32` (`split_flag = 0x00`).

Tree folding rules: `slot = u32le(SHA256(0x02 || salt_le4 || category32)[0..4]) mod 2^h`; `leaf_hash = SHA256(0x00 || leaf_preimage_169)`; `node = SHA256(0x01 || left || right)`; empty slots hash as `0x00 * 32`.

#### 7.3.2 Stratum V2 Mining Channel Messages (`0x4D4D`, Channel Bit Set -> `0xCD4D`)

Negotiated via `0x0001` (`RequestExtensions`) on Mining connections (Standard or Extended). Servers supporting `0x4D4D` grant it on any connection with mining channels; if a server merge-mines tokens, it MUST emit `JobLeaves` and `WinProof` with Stratum V2 channel bit set (`extension_type = 0xCD4D`, `4d cd` little-endian):

- **`0x00` `JobLeaves` (Server -> Client, `0xCD4D`):** Emitted immediately after each job (`NewMiningJob` or `NewExtendedMiningJob`) whose coinbase commits to a non-empty `CTMM` root.

```text
channel_id: U32 | job_id: U32 | output0: 53B | n: U16 | ctmd: B[n] | aux_branches: (leaf_count * h * 32B)
```

  Where `aux_branches` holds each disclosed leaf's auxiliary merkle sibling hashes (`h * 32` bytes per leaf, ordered leaf-to-root, in `CTMD` leaf order).

- **`0x01` `WinProof` (Server -> Client, `0xCD4D`):** Emitted immediately after `SubmitShares.Success` for each token category whose `target_bits` was met by the submitted share.

```text
channel_id: U32 | job_id: U32 | category: U256 | n: U16 | aux_proof_v2: B[n] | m: U8 | split_preimage: B[m]
```

  Where `m` is `0` (no split) or `69` (`TokenSplit` preimage), and `aux_proof_v2` is the canonical `AuxProof` v2 serialization (`"CTMP" | 0x02 | header (80) | h (1) | salt (4) | aux_branch (32*h) | head_len (u16) | coinbase_head (head_len) | tail_len (u16) | coinbase_tail (tail_len) | d (1) | coinbase_branch (32*d)` with `h <= 16` and `d <= 25`).

#### 7.3.3 Full-Template Job Declaration and Standard-Channel Audit Logs

- **Full-Template Job Declaration:** A declarator whose coinbase output 0 carries a non-empty `CTMM` root MUST place the serialized `CTMD` v2 disclosure bytes in `DeclareMiningJob.excess_data`. Coinbase-Only Job Declaration carries no merge-mined tokens and MUST use the exact empty `CTMM` commitment.
- **Standard-Channel Audit Logs:** Because a Standard-Channel ASIC (`NewMiningJob`) never receives the full coinbase, merge-mining pools SHOULD write owner-readable JSON Lines logs recording each standard-channel job's `(time, channel, job, output0, leaves)` and each win's `(time, channel, job, payout_hash, category, proof, split)` for independent audit.

### 7.4 Scaling Envelopes and Future Upgrade Triggers

Every `0x4C54` and `0x5052` wire bound is summarized below alongside the exact chain parameter at which a future upgrade via `0x0001` would be needed:

| Protocol Surface | Wire Capacity | Tracks Active Consensus Limit? | Upgrade Trigger / Mitigation |
|---|---|---|---|
| Total block transactions in Job Declaration (`0x01`) | Unlimited (`SEQ0_64K` pages) | Yes (`size_limit / min_tx_size`) | Scales indefinitely with Adaptive Blocksize Limit Algorithm |
| Total block bytes in Template Distribution (`0x03`) | Unlimited (`B0_16M` transaction pages) | Yes (`size_limit`) | Scales indefinitely with Adaptive Blocksize Limit Algorithm |
| Coinbase size (`0x4C54` `0x05`/`0x06`/`0x07`/`0x08`/`0x0A`, `0x5052` `0x07`) | Unlimited (repeatable `B0_16M` chunks) | Yes (`max_coinbase_size`) | Scales from `65,536` B through `1 MB`, `4 MB`, `8 MB`, or `max_coinbase_size = size_limit`; payout tree triggers past `max_coinbase_size` |
| Single non-coinbase transaction (`0x03`, `ProvideMissingTransactions.Success`) | `16,777,215` B minus header (`~16 MiB`, `B0_16M`) | Up to `16 MiB` (`1 MB`, `4 MB`, `8 MB` work with zero wire changes) | Only if Bitcoin Cash raises `MAX_TX_SIZE` above `~16 MiB`: negotiate a transaction-chunking successor extension via `0x0001` before consensus activation |
| Template Distribution delta bitmap (`0x04 Kept`, `B0_16M`) | `16,777,215 * 8 = 134,217,720` transactions (~8.7 GB min / ~33 GB typical) | Up to ~134M transactions/block | Above ~134M transactions, provider falls back to `0x03` Full Push or negotiates paged `Kept` / set-reconciliation (Graphene/IBLT) via `0x0001` |
| Job Declaration missing-tx indices (`0x02`, `U32`) | `4,294,967,295` transactions (~279 GB min / ~1+ TB typical) | Up to 4.29B transactions/block | Negotiate `U64` indices or Graphene/IBLT/subtree reconciliation via `0x0001` |
| CashTokens `AuxProof` v2 coinbase depth `d` | `2^25 = 33,554,432` transactions | No (`d <= 25` is an AuxProof v2 cap) | Valid Bitcoin Cash shares >`2^25` transactions remain valid on P2Pool, but token claims past `2^25` transactions require `AuxProof` v3 |
| Value precision and fractional satoshis (`NewTemplate.coinbase_tx_value_remaining`, `0x5052` `available_payout_value`, `U64`) | `2^64 - 1` (`~1.84 x 10^19` base units); serialized coinbase output blobs are opaque consensus bytes | Up to `10^11` base units/BCH (`1/1,000` satoshi; 21M BCH = `2.1 x 10^18 < 2^63`) with zero wire change | If Bitcoin Cash activates consensus fractional satoshis finer than `10^11` base units/BCH (e.g., `10^12` to `10^16`), negotiate a successor extension via `0x0001` carrying `U128` or split `(satoshis: U64, sub_satoshis: U64)` value fields |

Tracking fractional satoshis and sub-satoshi fee rates ahead of time ensures that Stratum V2 mining infrastructure never becomes a monetary bottleneck. Serialized coinbase outputs passed through `0x4C54` and `0x5052` are already opaque consensus byte streams, so they automatically carry whatever future output value representation Bitcoin Cash activates on-chain. Meanwhile, interpreting `coinbase_tx_value_remaining` and `available_payout_value` as active consensus base units gives the current `U64` wire layout a 1,000x headroom factor (`10^11` base units per BCH, or millisatoshis) across the full 21,000,000 BCH money supply before any `0x0001` extension revision is required.

## 8. Security Analysis

1. **Dynamic Memory and CPU DoS Bounds:**
   - Declared transaction counts per job MUST be capped at `floor(size_limit / min_tx_size)` (`size_limit / 65`), preventing an attacker from streaming unbounded `0x01` pages of fake transaction identifiers.
   - Total declared-transaction RAM buffered across all Job Declaration connections on a node MUST be bounded dynamically at `max(2 * size_limit, 64 MiB)` so protection grows automatically with the Adaptive Blocksize Limit Algorithm without capping legitimate big blocks.
   - Pending open chunked requests (`0x01`, `0x05`, `0x06`, `0x0A`, `0x5052` outputs) MUST be bounded at `8` per connection, and pending `0x08` `SubmitSolution.CoinbaseTx` buffers MUST be bounded at `4` per Template Distribution connection.
   - Empty `0x4C54` pages or chunks (`0x01`, `0x02`, `0x03`, `0x05`, `0x06`, `0x07`, `0x08`, `0x0A`) and empty `0x5052` `0x07` chunks MUST close the connection immediately, and per-request page/chunk counts MUST be capped at `max(16, ceil(floor(size_limit / min_tx_size) / 65535) + 1)` for `0x01` and `max(16, ceil(max_coinbase_size / 65536) + 1)` for coinbase chunk sequences so tiny-chunk floods cannot stall a peer.
   - Reconstructed coinbase sizes MUST be bounded strictly by active consensus `max_coinbase_size` before allocating or validating scripts.
   - `0x09` `TemplateLimits` MUST reject zero bounds, `max_tx_size > block_size_limit`, `max_coinbase_size > block_size_limit`, `min_tx_size > max_tx_size`, `min_tx_size > max_coinbase_size`, mismatched `template_id`, or `0x09` arriving after `0x03`/`0x04` push frames have started for `template_id`.
   - Negotiated `0x4C54` endpoints MUST support full `U24` (`16,777,215` B) payloads and `merkle_path` depths of at least `32` so no compliant block triggers a private buffer-cap disconnect.
2. **State Isolation and Connection Termination:**
   - Unnegotiated `0x4C54`, `0x5052`, or `0x4D4D` frames MUST terminate the connection immediately.
   - `RequestExtensions` prior to `SetupConnection.Success`, chunks arriving after the terminating core message (`DeclareMiningJob`, `SetCustomMiningJob`, `SubmitSolution`, `AllocateMiningJobToken.Success`), `Kept` bitmaps of wrong byte length or non-zero unused high bits, and `Kept` frames arriving mid-Full-Push MUST terminate the connection.
3. **Template Integrity Under Delta Compression:**
   - Requiring the Template Distribution client to re-sort `base_kept U added` by Canonical Transaction Ordering and verify the full coinbase merkle path against `NewTemplate.merkle_path` before accepting the template or advancing `base_template_id` guarantees zero silent mempool/template divergence. Any mismatch immediately closes the connection and resets state.
4. **Slow-Reader Isolation on Template Distribution:**
   - Pushing pages asynchronously per client with bounded outbound queues and aborting stale pushes whenever a new `NewTemplate` arrives prevents a slow or malicious client from delaying block templates to healthy miners.
5. **Verification DoS Bounds (`0x5052`):**
   - `VerifyPayoutOutputs` limits (`MAX_VERIFY_ANCHOR_DEPTH = 100`, 1 in-flight per connection, 4 requests/second) prevent CPU exhaustion via deep share-chain walks while allowing trustless cross-checking across independent nodes.
6. **Merge-Mining Leaf Authenticity (`0x4D4D`):**
   - Checking that decoded `CTMD` v2 leaves fold strictly with the supplied auxiliary branches and `h, salt` into `output 0`'s root prevents operators from hiding extra leaves or skimming payouts without detection.
7. **Coinbase-Only Job Declaration and Block-Withholding Model:**
   - Centralized custodial pools (Pay-Per-Share / Full-Pay-Per-Share) credit shares immediately regardless of whether a hidden block would have been valid or broadcast, creating a direct block-withholding attack vector if untrusted declarators omit transaction data; therefore centralized custodial pools SHOULD refuse Coinbase-Only (`SetupConnection.Error` with `"unsupported-feature-flags"` and `flags = DECLARE_TX_DATA`) unless restricting access to trusted declarators. Conversely, non-custodial share-chain pools that require on-chain winning-block verification before crediting block-finding shares eliminate any financial gain from withholding or invalid blocks, allowing Coinbase-Only to be enabled permissionlessly for every miner, including over Tor and I2P.
8. **Raised Size Caps Stay Bounded:**
   - Raising a cap for big blocks or big coinbases MUST NOT remove the cap. A Node API client bounds each reply at a full template at the active `size_limit` in its wire encoding (more than twice `size_limit` for hex JSON), and Stratum V1 firmware reading `mining.notify` keeps a length-limited read, so an unterminated or oversized line still ends the connection once it passes about `2 * max_coinbase_size` plus the merkle branch.

## 9. Evaluation of Alternatives

### 9.1 Modifying Upstream `stratum-mining/sv2-spec` Core Messages Directly

Rejected. Changing `U24` frame length headers, `DeclareMiningJob.wtxid_list`, `ProvideMissingTransactions` (`U16`), or `B0_64K` coinbase fields in core Stratum V2 would be a breaking wire protocol change (`v3`) affecting every Bitcoin ASIC, proxy, and pool implementation for limits Bitcoin blocks do not reach. Upstream already rejected `RequestPayoutOutputs` (PR #249) in favor of custodial `0x0003`.

### 9.2 Creating a Second Incompatible "Bitcoin Cash Native" Wire Protocol Alongside Extensions

Rejected. Defining a separate Bitcoin Cash-only framing and codec stack in parallel with extensions doubles implementation, fuzzing, and testing costs across only a handful of Bitcoin Cash codebases, creates intra-Bitcoin Cash incompatibility risks, and saves almost nothing on the wire. The Adaptive Blocksize Limit Algorithm requires chunked and paged transfers plus delta bitmaps regardless of header format because stuffing unbounded multi-hundred-megabyte blocks into one Noise frame causes head-of-line blocking, large single-frame buffers, and non-abortable tip-change stalls. Using standard 6-byte Stratum V2 extension framing + `0x0001` keeps upstream Rust, C, and C++ Stratum V2 codecs intact while allowing Bitcoin Cash-only nodes and pools to enforce Strict Bitcoin Cash Mode (`required_extensions = [0x4C54]`).

### 9.3 Widening Stratum V2 `U24` Frame Lengths to `U64` Instead of Chunking

Rejected. Even protocols built from scratch (TLS 16 KiB records, HTTP/2 frames, Noise 64 KiB AEAD chunks) bound individual frames below ~16 MiB so receivers can enforce per-frame memory caps, interleave control messages, and cancel stale transfers on block changes without dropping the TCP/Noise session. Keeping `U24` frames (`<= 16 MiB`) and repeating `B0_16M` and `SEQ0_64K` chunks scales cleanly to any Adaptive Blocksize Limit Algorithm block size or coinbase size.

### 9.4 Using `U64` Instead of `U32` for `0x02` Missing-Transaction Positions Today

Rejected. A `U32` position addresses up to `4,294,967,295` transactions in a single block (`~279 GB` at 65 bytes/transaction, `~1+ TB` typical). Doubling position indices to `U64` today wastes 100% of position-list bandwidth for zero benefit until blocks approach hundreds of gigabytes - at which point flat transaction lists would be replaced by set-reconciliation (Graphene/IBLT/subtree sync) negotiated cleanly via `0x0001`.

### 9.5 Lowering Coinbase Output Caps to `B0_64K` (~1,870 Payees) Instead of Repeatable `B0_16M` Coinbase Chunks

Rejected. Capping direct coinbase outputs at `65,535` bytes to avoid Stratum V2 coinbase paging lets a Bitcoin wire field dictate Bitcoin Cash payout policy, cuts dust-exempt zero-fee direct coinbases by ~15x (from ~29,400 down to ~1,870 payees at 1 MB `MAX_TX_SIZE`), fails to handle future `MAX_TX_SIZE` upgrades (4 MB / 8 MB) for non-tree pools, and gains nothing for Standard-Channel ASICs (`NewMiningJob` carries only the 32-byte `merkle_root`). Repeatable `B0_16M` chunks (`0x4C54` `0x05`/`0x06`/`0x07`/`0x08`/`0x0A` and `0x5052` `0x07`) preserve Bitcoin Cash consensus limits up to `max_coinbase_size` while keeping the standard covenant payout tree for overflow past `max_coinbase_size` (and past token-share cap `T`).

### 9.6 Adopting Upstream `0x0003` Weight-Based Payouts for P2Pool

Rejected. As tabulated in Section 7.2.1, adopting `0x0003` would require four incompatible share-chain rule changes (custodial `pool_payout`, output reordering, 64-bit weight truncation, dropping `coinbase_prefix` commitment binding) and still cannot represent deterministic covenant payout-tree roots.

### 9.7 Widening Value Fields from `U64` to `U128` Immediately

Rejected. Core Stratum V2 (`NewTemplate.coinbase_tx_value_remaining`) already encodes block reward totals in a `U64` field, and rewriting core Template Distribution messages to `U128` today would break wire compatibility across existing Template Providers and mining stacks for precision that Bitcoin Cash has not yet specified on consensus. Because `21,000,000 * 10^11 = 2.1 x 10^18` remains safely below both `2^63` and `2^64 - 1`, defining `U64` wire totals as active consensus base units supports sub-satoshi precision down to millisatoshis (`1/1,000` satoshi) with zero protocol changes, while serialized coinbase output blobs remain opaque to any future on-chain encoding. If a future Bitcoin Cash upgrade introduces fractional satoshis finer than `10^11` base units per BCH, `0x0001` extension negotiation provides a clean, non-breaking upgrade path to `U128` or split `(satoshis: U64, sub_satoshis: U64)` fields.

### 9.8 Splitting Large Coinbases into a Separate Optional Extension Instead of Keeping `0x01` through `0x0A` Unified in `0x4C54`

Rejected. Splitting large-coinbase chunking (`0x05`, `0x06`, `0x07`, `0x08`, `0x0A`) out of `0x4C54` into a second optional extension rests on the unsafe assumption that centralized pools will never exceed `65,535`-byte coinbases. History shows that hardcoding wire assumptions around current practices (much like Bitcoin's early 1 MB block-size cap) creates painful retrofits once direct-payout models grow past ~1,900 outputs, and making large coinbases optional invites Template Providers and Job Declaration Clients to skip them, causing silent winning-block drops on `SubmitSolution`.

Keeping `0x01` through `0x0A` unified inside `0x4C54` avoids fragmentation while remaining light to implement per role because no single program implements all ten messages: a Template Provider implements `0x03`, `0x04`, `0x08`, and `0x09`; a centralized Job Declaration pool implements `0x01`, `0x02`, and receiving `0x05`/`0x06` using one small shared chunk-accumulator helper; an Extended-Channel proxy adds `0x07`; and Standard-Channel ASICs require zero `0x4C54` code. Crucially, centralized pools remain completely free to use standard single-output custodial payouts, omit `0x5052`, enforce strict single-recipient pool payout validation on Job Declaration, and send zero `0x07`, `0x08`, or `0x0A` chunk frames whenever their coinbases stay within `65,535` bytes.

### 9.9 Removing Full-Template Job Declaration Entirely in Favor of Coinbase-Only Alone

Rejected. Making Coinbase-Only the recommended default Job Declaration mode eliminates `99%+` of transaction-transfer problems for P2Pool miners, Tor/I2P operators, and merkle-path-only full nodes, while keeping Full-Template (`DECLARE_TX_DATA` set plus `0x4C54` `0x01`..`0x05`) standardized remains essential for three real use cases that Coinbase-Only cannot serve: centralized Pay-Per-Share pools that must validate declared transactions to prevent block-withholding losses, miners relying on pool nodes to hold and rebroadcast winning blocks via `PushSolution`, and declarators merge-mining CashTokens who must disclose `CTMD` v2 leaves inside `DeclareMiningJob.excess_data`. Keeping both modes clearly scoped under one specification covers every mining model without forcing transaction bloat onto ordinary Coinbase-Only traffic.

## 10. Bitcoin and Multi-Coin Interoperability

Multi-coin mining pools and upstream Stratum Research Implementation (SRI) crates (`framing_sv2`, `template_distribution_sv2`, `job_declaration_sv2`, `mining_sv2`) operate on Bitcoin Cash without forking core Stratum V2 codecs:

- **Wire Compatibility:** Standard 6-byte frame headers, Noise AEAD chunks, Mining Protocol channels (`OpenStandardMiningChannel`, `NewMiningJob`, `SubmitSharesStandard`), and core Job Declaration and Template Distribution message numbers remain completely unchanged.
- **Role Scoping:** Multi-coin pools already running Bitcoin Stratum V2 enable `0x0001` + `0x4C54` on Bitcoin Cash endpoints (in Strict Bitcoin Cash Mode, or Compatibility Mode if explicitly transitioning). Pools that never merge-mine CashTokens omit `0x4D4D`; centralized pools omit `0x5052`.
- **Fallback for Small Blocks (Compatibility Mode only):** Because `0x4C54` sends zero `0x01` / `0x05` / `0x06` / `0x07` / `0x08` / `0x0A` prefix frames when transaction counts are `<= 65,535` and coinbase payloads are `<= 65,535` bytes, standard non-`0x4C54` clients remain wire-identical on small blocks if Compatibility Mode is enabled. Under Strict Bitcoin Cash Mode (recommended default for production Bitcoin Cash infrastructure), `0x4C54` is enforced at connect time so big-block and big-coinbase paths are always guaranteed ready.

## 11. Test Vectors and Conformance

Machine-verifiable wire vectors, boundary tests, and ASCII compliance checks live in [`conformance/`](conformance/README.md):

- [`conformance/README.md`](conformance/README.md): Complete mandatory conformance test matrix across Template Distribution Providers, Coinbase-Only and Full-Template Job Declaration Servers and Clients (`CO-01`..`CO-05` and `JD-01`..`JD-09`), Extended Mining Pools and Proxies, SV1-to-SV2 Translator Proxies (`TR-01`..`TR-05`), Node API template sources (`SRC-01`, `SRC-02`), `0x5052` servers and clients, and `0x4D4D` merge-mining endpoints, including +/-1 boundary checks (`65,535` vs `65,536` transactions, `size_limit / 65` vs `+1`, `U24` max frame `16,777,215` B vs `+1`, `0x04 Kept` bitmap length and unused high bits, `0x09 TemplateLimits`, `merkle_path >= 32`, empty-chunk rejection and chunk-count bounds, and `max_coinbase_size` chunk reassembly past 16 MiB).
- [`conformance/test-vectors.json`](conformance/test-vectors.json): Hex-encoded full Stratum V2 frames (header + payload) for `0x0001`, `0x4C54` (`0x01`..`0x0A`), `0x5052` (`0x00`..`0x07`), and `0x4D4D` (`0x00`, `0x01`), plus `Kept` bitmap vectors and end-to-end `CTMD` v2 / `output0` root-folding and `AuxProof` v2 fixtures.
- [`conformance/verify_vectors.py`](conformance/verify_vectors.py): Standalone Python 3 stdlib verifier validating byte-for-byte frame encode/decode round-trips, channel-bit headers (`0x4C54` vs `0xCC54`, `0xCD4D`), `CTMD` v2 to `output0` root folding, structural `AuxProof` v2 parsing, bitmap edge cases, and boundary invariants.

## 12. Implementations

| Project | Role | Status as of 2026-12-14 |
|---|---|---|
| [`BitcoinCash-p2poolv2`](https://github.com/CyberAshven/BitcoinCash-p2poolv2) ([`docs/bch-job-declaration.md`](https://github.com/CyberAshven/BitcoinCash-p2poolv2/blob/main/docs/bch-job-declaration.md)) | P2Poolv2 Pool / Job Declaration Server (Coinbase-Only default + Full-Template) / Template Distribution Client | Implements Coinbase-Only by default, `0x0001`, `0x0002`, `0x4C54` (`0x01`..`0x04`), `0x5052` (`0x00`..`0x06`), `0x4D4D`, and the standard covenant payout tree (`F = 500`); `0x4C54` `0x05`..`0x0A` and `0x5052` `0x07` specified here as next alignment step |
| [`Knuth`](https://github.com/k-nuth/kth) ([`docs/sv2.md`](https://github.com/k-nuth/kth/blob/master/docs/sv2.md)) | Integrated Stratum V2 Full Node (Template Distribution Provider, Local Mining Server, Built-in Job Declaration Client) | Merged merkle-path-only Template Distribution baseline (`#804`, supporting arbitrary Adaptive Blocksize Limit Algorithm blocks for Coinbase-Only clients); open PR stack adds Noise (`#807`), local Mining Server (`#817`), built-in Job Declaration Client in both Coinbase-Only default and Full-Template with solo fallback (`#832`, `#833`, `#993`, `#1005`), `0x5052` `0x00`..`0x03` (`#834`), `0x4C54` `0x01`..`0x04` (`#835`, `#879`), `0x0002` (`#881`), empty-template-first tip switching (`#1184`), and `0x4D4D` (`#1186`); also serves the Node API route (JSON-RPC `getblocktemplate` on `master`, mining over gRPC and Cap'n Proto in `#1181` and `#1183`); `0x4C54` `0x05`..`0x0A`, `0x5052` `0x07`, and lifting the 1 MiB receive/page cap to full `U24` targeted for CHIP alignment |
| `Pickaxe` (`pickaxe-miner`) | Miner / Job Declaration Client / Merge-Mining | Originator of `CTMM` / `CTMD` v2 and `0x4D4D` disclosure format (`PR #70`); reads node work over the Node API route (JSON-RPC, bchd gRPC, Knuth gRPC or Cap'n Proto); `0x4C54` alignment targeted by this CHIP |
| [SRI Translator](https://github.com/stratum-mining/sv2-apps/tree/main/miner-apps/translator) (`stratum-mining/sv2-apps`) | SV1-to-SV2 Translator Proxy | Bitcoin reference translator; already sends per-worker names over `0x0002`; `0x4C54` `0x07` reassembly and 32-deep `merkle_path` forwarding not yet tested on Bitcoin Cash |
| [`ESP-Miner`](https://github.com/bitaxeorg/ESP-Miner) (Bitaxe) | ASIC Mining Firmware (Stratum V1, Stratum V2 Standard and Extended Channels) | Standard Channels work with zero `0x4C54` changes; Extended Channels accept `merkle_path` depth `32` and the core `B0_64K` coinbase suffix |
| [`Mujina`](https://github.com/256foundation/mujina) | ASIC Mining Firmware (Stratum V1) | Reaches Stratum V2 pools through a Translator Proxy; open change `#155` raises its pool message cap to 2 MiB so `mining.notify` can carry a `1,000,000`-byte coinbase |

## 13. Activation Costs, Ongoing Costs, and Risks

- **Implementation Cost:** Additive. Teams using SRI crates or C Stratum V2 codecs add `0x0001` + `0x4C54` framing handlers (with each role implementing only its own connection messages and one small shared prefix-chunk accumulator) without touching core Stratum V2 parsers. Centralized custodial pools omit `0x5052` and `0x4D4D`. Translator Proxies add only `0x07` reassembly, full-depth merkle forwarding, and a long enough Stratum V1 line. Firmware on Standard Channels requires zero wire-format changes.
- **Ongoing Bandwidth and Memory Cost:**
  - `0x04 Kept` reduces steady-state Template Distribution bandwidth to newly arriving mempool transactions plus `ceil(N / 8)` bitmap bytes per refresh.
  - Repeatable `B0_16M` coinbase chunks incur zero overhead for coinbases `<= 65,535` bytes (zero extra frames).
  - Under the `0x5052` covenant payout tree (`F = 500`), tree payees self-fund their proportion of the active per-kilobyte fee variant (approximately `42 satoshis` per payee at today's `1,000 sat/kB` baseline, scaling downward as sub-satoshi fee rates and fractional satoshis are adopted) only when a block is found and matures, while the coinbase carries only `44` bytes for the root output.
- **Risks and Mitigations:**
  - *Dormant big-block bugs:* Mitigated by Strict Bitcoin Cash Mode (`required_extensions = [0x4C54]`), unconditional `0x02` `U32` usage on Job Declaration, and mandatory conformance vectors past `65,535` transactions and `32 MB`.
  - *Future `MAX_TX_SIZE > 16 MiB` consensus upgrade:* Explicitly documented in Section 7.4 as the trigger for a single-transaction chunking extension via `0x0001` prior to activation.
  - *Future consensus fractional satoshis finer than `10^11` base units/BCH:* Explicitly documented in Section 7.4 and Section 9.7 as the trigger for a `U128` or split-value `0x0001` extension prior to consensus activation, while sub-satoshi fee rates and up to millisatoshi precision work with zero wire changes.
  - *Mixed-coin pool compatibility:* Mitigated by keeping all Bitcoin Cash deviations additive via `0x0001` and permitting explicit opt-in Compatibility Mode.

## 14. Discussions

- Bitcoin Cash Research thread: *TBD (to be linked upon initial publication on bitcoincashresearch.org)*
- Repository issues and pull requests: https://github.com/CyberAshven/CHIP-BitcoinCash-StratumV2

## 15. Statements

Stakeholder review and implementation readiness statements will be recorded here as teams review this draft:

| Stakeholder / Project | Role | Statement / Status |
|---|---|---|
| `BitcoinCash-p2poolv2` | Non-custodial Pool / Job Declaration Server / Template Distribution Client | Authoring baseline (`0x4C54` `0x01`..`0x04`, `0x5052` `0x00`..`0x06`, `0x4D4D`, payout tree); coinbase chunking and template limits (`0x05`..`0x0A`, `0x5052` `0x07`) pending alignment |
| `Knuth` (`k-nuth/kth`) | Integrated Stratum V2 Full Node | Pending formal review statement |
| `Pickaxe` (`pickaxe-miner`) | Miner / Merge-Mining | Pending formal review statement |
| `Bitcoin Cash Node` / `Flowee` / `bchd` | Full Nodes | Pending formal review statement (Native Template Provider or Node API route) |
| SRI Translator (`stratum-mining/sv2-apps`) | SV1-to-SV2 Translator Proxy | Pending formal review statement |
| `ESP-Miner` / `Mujina` | ASIC Firmware | Pending formal review statement |

## 16. Acknowledgements

This specification builds directly on the upstream Stratum V2 specification (`stratum-mining/sv2-spec`), `bitcoincashautist`'s Adaptive Blocksize Limit Algorithm (CHIP-2023-04) and keyless payout-commitment switch design, Pickaxe (`pickaxe-miner`) for the `CTMM`/`CTMD` v2 and `0x4D4D` merge-mining disclosure format, Knuth (`k-nuth/kth`) for Bitcoin Cash native Template Distribution, and `BitcoinCash-p2poolv2` for the initial `0x4C54`, `0x5052`, and covenant payout-tree implementations and test runs.

## 17. Changelog

- **0.0.1 (unpublished draft):** Initial draft.

## 18. Copyright

This document is placed in the public domain under CC0-1.0 Universal (`LICENSE`).
