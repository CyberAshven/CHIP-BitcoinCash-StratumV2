# CHIP-2026-12 Stratum V2 for Bitcoin Cash: Mining Protocol Rules and Extensions

        Title: Stratum V2 for Bitcoin Cash
        Type: Standards
        Layer: Applications
        Maintainer: CyberAshven
        Status: Draft
        Initial Publication Date: 2026-12-17
        Latest Revision Date: 2026-12-17
        Version: 0.0.1

<details>

<summary><strong>Table of Contents</strong></summary>

- [Summary](#summary)
- [Why This Needs a CHIP](#why-this-needs-a-chip)
- [Deployment](#deployment)
- [Motivation](#motivation)
- [Benefits](#benefits)
  - [Full Nodes](#full-nodes)
  - [Pools](#pools)
  - [Miners and Proxies](#miners-and-proxies)
  - [Firmware](#firmware)
- [Technical Specification](#technical-specification)
  - [Terms](#terms)
  - [Roles and Node Setups](#roles-and-node-setups)
  - [Base Bitcoin Cash Rules](#base-bitcoin-cash-rules)
  - [Extension Negotiation (0x0001) and Worker Tracking (0x0002)](#extension-negotiation-0x0001-and-worker-tracking-0x0002)
  - [Large Templates and Large Coinbases (0x4C54)](#large-templates-and-large-coinbases-0x4c54)
  - [Coinbase-Only Job Declaration](#coinbase-only-job-declaration)
  - [Stratum V1 Translator Proxies](#stratum-v1-translator-proxies)
  - [Requested Payout Outputs (0x5052)](#requested-payout-outputs-0x5052)
  - [Covenant Payout Tree](#covenant-payout-tree)
  - [CashTokens Merge-Mining Disclosure (0x4D4D)](#cashtokens-merge-mining-disclosure-0x4d4d)
  - [Dynamic Consensus Bounds](#dynamic-consensus-bounds)
- [Rationale](#rationale)
- [Evaluation of Alternatives](#evaluation-of-alternatives)
- [Risk Assessment](#risk-assessment)
- [Test Vectors](#test-vectors)
- [Implementations](#implementations)
- [Stakeholders](#stakeholders)
- [Feedback & Reviews](#feedback--reviews)
- [Acknowledgements](#acknowledgements)
- [Changelog](#changelog)
- [Copyright](#copyright)

</details>

## Summary

This proposal specifies how Stratum V2 mining software works on Bitcoin Cash. It keeps the core Stratum V2 frame header and Noise transport, and adds Bitcoin Cash base rules and negotiated extensions. With them, templates, declared jobs and coinbases can reach the sizes that Bitcoin Cash consensus allows.

The proposal sets Bitcoin Cash rules for two core extensions, Extensions Negotiation (`0x0001`) and Worker-Specific Hashrate Tracking (`0x0002`), and defines three new ones: Large Templates and Large Coinbases (`0x4C54`), Requested Payout Outputs (`0x5052`) and CashTokens Merge-Mining Disclosure (`0x4D4D`). Template Providers that serve transaction data and Full-Template Job Declaration use `0x4C54` by default, and backward-compatible serving lets deployments that stay within core Stratum V2 limits run without it. The proposal also specifies Coinbase-Only Job Declaration on Bitcoin Cash, the covenant payout tree, rules for Stratum V1 Translator Proxies, and the node setups that feed Stratum V2 mining.

## Why This Needs a CHIP

Bitcoin Cash consensus sets the largest block and coinbase a miner may produce. The mining software sets the largest a miner can produce. Bitcoin Cash shares that software with Bitcoin: the same SHA256 hardware, firmware and pool software mine both chains. Core Stratum V2 builds sizes chosen for Bitcoin into its message formats, and many implementations add smaller private caps of their own ([Motivation](#motivation)). As the shared mining software moves to Stratum V2, those sizes become the practical Bitcoin Cash limits, unless Bitcoin Cash writes down its own.

One implementation can not change a message format alone. Both ends of a connection have to make the same change, or the connection fails. Firmware in the field is updated slowly, and some is never updated, so the rules have to exist before demand needs them. A fix made during a demand surge would need every node, pool, proxy and firmware to upgrade at once. Core Stratum V2 is maintained for Bitcoin. A direct-payout extension proposed there was closed without merge ([sv2-spec PR #249](https://github.com/stratum-mining/sv2-spec/pull/249), closed by plebhash, 2026-11-04), so the Bitcoin Cash rules need a reference of their own.

The limits matter for two kinds of mining: miners who choose their own transactions through Job Declaration, and pools that pay miners directly in the coinbase. Without shared rules, both stay capped at Bitcoin sizes on Bitcoin Cash. A pool that builds its own templates and pays one output can use Standard Channels at any block size with no new message format. It answers `0x0001`, a core Stratum V2 extension, and follows the [Base Bitcoin Cash Rules](#base-bitcoin-cash-rules); it needs none of the extensions defined here.

This proposal changes no consensus rule and has no activation date. What it needs from the ecosystem is agreement on one written set of rules: extension ids, message types, field sizes and defaults that every implementation uses the same way. The CHIP process gives that agreement review by the affected groups ([Stakeholders](stakeholders.md)), one versioned reference, and test vectors that independent implementations check against. [CHIP-BCMR](https://github.com/bitjson/chip-bcmr) follows the same path for an application standard with no consensus change.

## Deployment

This proposal needs no coordinated activation, such as a network upgrade date. It changes no consensus rule, and full nodes on the Bitcoin Cash peer-to-peer network do not see Stratum V2 messages.

Each implementation can adopt the parts that match its role ([Roles and Node Setups](#roles-and-node-setups)) at any time. Two peers use an extension only after both agree to it through `0x0001`.

## Motivation

Core Stratum V2 ([`stratum-mining/sv2-spec`](https://github.com/stratum-mining/sv2-spec)) assumes Bitcoin consensus parameters and custodial pool layouts. On Bitcoin Cash, several of those assumptions fail in predictable ways.

Block size is the first. Under ABLA ([CHIP-2023-04](https://gitlab.com/0353F40E/ebaa)), `size_limit` is at least 32,000,000 bytes today and grows with demand. Core Stratum V2 has three limits below that. `DeclareMiningJob.wtxid_list` is a `SEQ0_64K`, so a declared block holds at most 65,535 transactions, which is 4,259,775 bytes at the 65-byte `min_tx_size`. `ProvideMissingTransactions` uses `U16` positions, so no transaction after index 65,535 can be requested. Every frame has a `U24` payload length (at most 16,777,215 bytes), yet `RequestTransactionData.Success` and `ProvideMissingTransactions.Success` carry a whole reply in one frame.

From 2027-05-15, [CHIP-2025-03 Faster Blocks](https://gitlab.com/0353F40E/fablous) moves Bitcoin Cash to one-minute blocks and scales the per-block limit by the same factor. The floor becomes 3,200,000 bytes per block (the same 32,000,000 bytes every ten minutes), which is below all three limits, and ABLA raises the limit with demand as before. The transaction-count limit binds again once the per-block limit passes 4,259,775 bytes, about a third above that floor, so the rules have to be in place before that growth, not after it.

Coinbase size is the second. Five core fields are `B0_64K` (at most 65,535 bytes): `NewExtendedMiningJob.coinbase_tx_suffix`, `DeclareMiningJob.coinbase_tx_suffix`, `SetCustomMiningJob.coinbase_tx_outputs`, `SubmitSolution.coinbase_tx` and `AllocateMiningJobToken.Success.coinbase_tx_outputs`. In 65,535 bytes a direct-payout pool can pay about 1,900 P2PKH outputs (34 bytes each). Bitcoin Cash consensus allows coinbases up to `max_coinbase_size`, which is 1,000,000 bytes today, or about 29,400 P2PKH outputs. `SubmitSolution` also can not return a winning block with a larger coinbase to its Template Provider.

Transaction order and witness data are the third. CTOR orders transactions by txid, so adding or removing one transaction can change many merkle branches. Bitcoin Cash has no SegWit, no wtxid and no BIP141 witness commitment. Template code written for Bitcoin that adds a witness commitment, or updates the merkle tree incrementally, produces invalid Bitcoin Cash blocks.

Extension discovery is the fourth. [Core Stratum V2 section 3.4](https://github.com/stratum-mining/sv2-spec/blob/main/03-Protocol-Overview.md#34-protocol-extensions) has a receiver discard messages with an unknown `extension_type`. A client that asks for the Bitcoin Cash extensions through `0x0001`, from a server that drops `0x0001`, waits for a timeout on every reconnect.

Direct payouts are the fifth. The proposed upstream extension `0x0003` ([sv2-spec PR #203](https://github.com/stratum-mining/sv2-spec/pull/203), open) assumes a pool-controlled `pool_payout` output, 64-bit weights and fixed output scripts. A pool that pays every payee in the coinbase needs outputs computed for each job instead. A proposal for that as `0x0004` ([sv2-spec PR #249](https://github.com/stratum-mining/sv2-spec/pull/249)) was closed without merge on 2026-11-04. Without a shared Job Declaration message, each such pool needs its own HTTP sidecar.

Merge-mining is the sixth. Bitcoin Cash covenants can merge-mine CashTokens ([CHIP-2022-02](https://github.com/cashtokens/cashtokens)) through an `OP_RETURN` commitment in coinbase output 0. A miner needs proof that output 0 commits to its leaves and agreed fee splits, both before hashing and when it wins, rather than trusting the operator.

Untested code paths are the seventh. If large-template code runs only above 65,535 transactions or 65,535-byte coinbases, implementations can run for months without exercising it, and a demand surge then breaks declarations across a pool at once.

Consensus limits on the wire are the eighth. `NewTemplate` does not carry `size_limit`, `max_tx_size`, `max_coinbase_size` or `min_tx_size`, so a pool without JSON-RPC can not follow ABLA. Faster Blocks divides the per-block limit by ten at its activation block, so a bound read once and kept is wrong after it. Some implementations also set private caps below `U24`, such as 1 MiB or 8 MiB payloads, 25,000-transaction caps or 15-hash `merkle_path` caps, and disconnect compliant peers on large blocks.

Several groups of software meet on these connections: full nodes and Template Providers, pools, miners and their proxies, and mining firmware. If one pool or node defines its own framing or sidecar, every miner, pool and node that talks to it needs code for it, and the groups drift apart. One shared specification lets each group implement its part once and work with the others. [Stakeholders](stakeholders.md) lists the groups and what each one implements.

## Benefits

### Full Nodes

A node team can stay out of Stratum V2 and serve work over its Node API, or serve Template Distribution natively. Either way, one extension (`0x4C54`) carries large templates and live consensus bounds without changing node RPC semantics or the `U24` frame parser.

### Pools

Centralized and multi-coin pools reuse core Stratum V2 framing, the Mining Protocol and core Job Declaration messages, with additive handlers for the extensions they need. Custodial pools can keep single-output payouts ([Requested Payout Outputs](#requested-payout-outputs-0x5052)). Direct-payout pools get coinbases up to `max_coinbase_size` over Job Declaration, and the covenant payout tree for larger payee sets. A centralized pool that pays its miners in the coinbase is a direct-payout pool, so it follows the same rules as a share-chain pool and supports `0x5052` when it serves Job Declaration.

### Miners and Proxies

Job Declaration Clients get Coinbase-Only declaration with an `O(log N)` proof of the coinbase, which works over slow links, Tor and I2P. They keep Full-Template declaration for pools that need it, and one encrypted connection for payouts and merge-mining proofs, without external REST APIs. Translator Proxies let Stratum V1 hardware reach Bitcoin Cash Stratum V2 pools.

### Firmware

Existing Standard-Channel firmware can mine Bitcoin Cash blocks of any size with no new code ([Choice of Minimal Firmware Requirements](rationale.md#choice-of-minimal-firmware-requirements)). Stratum V1 hardware can join through a Translator Proxy.

## Technical Specification

This section is normative. The words must, must not, should, should not and may state requirement levels in the sense of [RFC 2119](https://www.rfc-editor.org/rfc/rfc2119), written in lowercase. Each "must close the connection" applies to the peer that receives the frame in question.

### Terms

- **Stratum V2**: the mining protocol specified in [`stratum-mining/sv2-spec`](https://github.com/stratum-mining/sv2-spec). **Core Stratum V2** is that specification without the extensions defined here.
- **Stratum V1**: the earlier line-based JSON mining protocol (`mining.notify`, `mining.submit`).
- **SRI**: the Stratum V2 Reference Implementation, the Rust crates and applications of [`stratum-mining`](https://github.com/stratum-mining).
- **Mining Protocol**, **Job Declaration Protocol**, **Template Distribution Protocol**: the three core Stratum V2 sub-protocols, with `SetupConnection` protocol values `0`, `1` and `2`.
- **Extension**: a set of messages or fields identified by a `U16` `extension_type` and negotiated with `0x0001` ([core Stratum V2 section 3.4](https://github.com/stratum-mining/sv2-spec/blob/main/03-Protocol-Overview.md#34-protocol-extensions)).
- **Channel bit**: bit 15 (`0x8000`) of `extension_type`, set on messages addressed to a channel.
- **Noise**: the Noise Protocol Framework handshake and encryption used by Stratum V2 ([core Stratum V2 section 4](https://github.com/stratum-mining/sv2-spec/blob/main/04-Protocol-Security.md)).
- **AEAD**: authenticated encryption with associated data; each encrypted Noise message carries an AEAD tag.
- **TLV**: type-length-value field encoding ([core Stratum V2 section 3.4.3](https://github.com/stratum-mining/sv2-spec/blob/main/03-Protocol-Overview.md#343-stratum-v2-tlv-encoding-model)).
- **Template Provider**: the role that serves block templates over the Template Distribution Protocol, natively in a node or through a bridge.
- **Native Template Provider**: a full node that serves Template Distribution itself.
- **Merkle-path-only Template Provider**: a Template Provider that sends `NewTemplate` (with `merkle_path`) and `SetNewPrevHash` but pushes no transaction lists. The released Knuth Template Provider works this way.
- **Integrated Stratum V2 Full Node**: one full node program that builds templates and also runs the Job Declaration Client and the Mining Server for local devices.
- **Node API**: the non-Stratum-V2 interface from which work is read from a node: JSON-RPC (`getblocktemplate`, `submitblock`), gRPC or Cap'n Proto.
- **Bridge**: software that reads a Node API and serves Template Distribution.
- **Mining Server**: the server side of the Mining Protocol, run by a pool or by a Job Declaration Client for local devices.
- **Job Declaration Client**: the miner-side role that declares its own jobs to a pool. **Job Declaration Server**: the pool-side role that accepts them. **Declarator**: the operator of a Job Declaration Client.
- **`DECLARE_TX_DATA`**: bit 0 (`0x00000001`) of `SetupConnection.flags` on the Job Declaration Protocol.
- **Coinbase-Only Job Declaration**: Job Declaration with `DECLARE_TX_DATA` clear. The client declares only its coinbase and merkle path (core Stratum V2 calls this Coinbase-only Mode).
- **Full-Template Job Declaration**: Job Declaration with `DECLARE_TX_DATA` set. The client also reveals its transaction list.
- **Serving Bitcoin Cash**: serving a connection that must negotiate `0x4C54` first, on Template Distribution with transaction data and on Full-Template Job Declaration ([Serving Bitcoin Cash](#serving-bitcoin-cash)).
- **Backward-compatible serving**: serving a connection without `0x4C54`, within the core Stratum V2 limits, while clients catch up ([Backward Compatibility](#backward-compatibility)).
- **Standard Channel**: a Mining Protocol channel on which the device receives only a merkle root (`NewMiningJob`). **Extended Channel**: a channel on which the client receives the coinbase prefix, suffix and merkle path (`NewExtendedMiningJob`), and on which it can set custom jobs.
- **Translator Proxy**: a proxy that accepts Stratum V1 connections from devices and opens Extended Channels upstream.
- **TemplateLimits**: message `0x09` of `0x4C54`, which carries the consensus bounds of one template.
- **Push Mode**, **Full Push**, **Delta Push**: the `0x4C54` ways of sending template transactions, defined in [0x03](#0x03-requesttransactiondatatransactions) and [0x04](#0x04-requesttransactiondatakept).
- **CTMM**: the 53-byte CashTokens merge-mining commitment in coinbase output 0. **CTMD**: the disclosure blob that lists the leaves behind a `CTMM` root. **AuxProof**: the proof that a share commits to a token leaf. This proposal uses format version 2 of all three.
- **ABLA**: the Adaptive Blocksize Limit Algorithm, [CHIP-2023-04](https://gitlab.com/0353F40E/ebaa), which sets `size_limit` for each block.
- **CTOR**: Canonical Transaction Ordering, the consensus rule that orders the transactions after the coinbase by ascending txid.
- **MTP**: Median Time Past, the median timestamp of the previous 11 blocks.
- **txid**: the double SHA-256 of a serialized transaction. **wtxid**: the Bitcoin witness transaction identifier, which Bitcoin Cash does not have.
- **BIP141 witness commitment**: the Bitcoin SegWit coinbase output that starts `6a 24 aa 21 a9 ed`.
- **SigChecks**: the Bitcoin Cash consensus count of signature checks, which replaces sigops.
- **CompactSize**: the variable-length integer that prefixes counts in transaction serialization.
- **P2PKH**, **P2SH20**, **P2SH32**: output types; a P2PKH output is 34 bytes.
- **BIP34**: the block height push at the start of the coinbase scriptSig. **BIP14**: the node subversion string format.
- **Custodial pool**: a pool that receives the block reward and pays miners later. **Direct-payout pool** (non-custodial): a pool that pays miners in the coinbase.
- **Payout anchor**: the pool-defined value that a job token commits to, from which the pool computes the coinbase outputs of that token. On a share-chain pool the anchor is a share.
- **PPS**: Pay-Per-Share, a custodial scheme that pays for each share when it arrives. **FPPS**: Full-Pay-Per-Share, PPS that also pays expected transaction fees. **PPLNS**: Pay-Per-Last-N-Shares, a scheme in which a found block pays the shares of a recent window.
- **P2Pool**: a decentralized pool whose nodes keep a **share chain**, a chain of shares from which PPLNS payouts are computed.
- **Covenant payout tree**: the keyless transaction tree that pays payees who do not fit in the coinbase ([Covenant Payout Tree](#covenant-payout-tree)).
- **Token share**: a share that can win a CashTokens merge-mining claim. Its claim transaction hashes the whole coinbase in VM script, so its coinbase is limited to `T = 3,072` bytes ([Covenant Payout Tree](#covenant-payout-tree)).
- **Faster Blocks**: [CHIP-2025-03](https://gitlab.com/0353F40E/fablous), which sets one-minute blocks on Bitcoin Cash mainnet from 2027-05-15 (on chipnet since 2026-11-15) and measures time-based rules in ticks.
- **IBLT**: invertible Bloom lookup table, a set-reconciliation structure used by Graphene block propagation.
- **RTT**: round-trip time. **`setup_rtt`** is the time from sending `SetupConnection` to receiving `SetupConnection.Success`.
- **`size_limit`**: the active block size limit in bytes for the target block. `getblocktemplate` calls it `sizelimit`, and `TemplateLimits` calls it `block_size_limit`.
- **`max_tx_size`**: the active consensus maximum transaction size in bytes.
- **`max_coinbase_size`**: the active consensus maximum coinbase transaction size in bytes.
- **`min_tx_size`**: the consensus minimum transaction size in bytes.
- **`base_unit`**, **`min_relay_fee_per_kb`**, **`future_time_limit`**, **`coinbase_maturity`**: defined in [Dynamic Consensus Bounds](#dynamic-consensus-bounds).
- **MB**, **MiB**: 1,000,000 bytes and 1,048,576 bytes.
- **Diagram abbreviations**: BCH (Bitcoin Cash), TP (Template Provider), JD (Job Declaration), JDC (Job Declaration Client), CB (coinbase, as in CB-Only), MR (merkle root), Std and Ext (Standard and Extended Channels), SV1 (Stratum V1), B (bytes).

### Roles and Node Setups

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
| (NerdQAxe, Mujina),   |  Std: core NewMiningJob (32B MR) |  (Centralized BCH,   |
| Farm Proxy, or SV1    |  Ext: + 0x0002, 0x4C54 (0x07),   |   Multi-Coin, or     |
| Translator Proxy      |       0x4D4D (0xCD4D), 0x4C54 06 |   P2Poolv2 Node)     |
+-----------------------+----------------------------------+----------------------+
```

The diagram shows logical roles, not separate processes.

#### Node Setups

A Bitcoin Cash node feeds Stratum V2 mining in one of three setups. This specification governs only the Stratum V2 connections in each.

| Setup | Definition | Speed | Benefits |
|---|---|---|---|
| Integrated Stratum V2 Full Node (node-as-miner, for example Knuth) | One full node program that builds templates and also runs the Job Declaration Client and the Mining Server for local devices | Lowest latency of the three: templates and solved blocks move in memory, with no Template Distribution hop, no encoding and no second process | One program to run; the node itself is the miner; it can fall back to solo mining on its own template when the pool is unreachable or refuses work |
| Native Template Provider | A full node that serves Template Distribution (`SetupConnection` protocol `2`) itself | One binary Stratum V2 hop; the node pushes `NewTemplate` and `SetNewPrevHash` on each event instead of being polled | Any Stratum V2 pool or Job Declaration Client connects with no node-specific code; `TemplateLimits` (`0x09`) carries live consensus bounds; a merkle-path-only Template Provider serves Coinbase-Only clients at any block size |
| Node API (direct or bridged) | The pool or Job Declaration Client reads work over the Node API: JSON-RPC (`getblocktemplate`, `submitblock`), gRPC or Cap'n Proto. A bridge may turn that API into Template Distribution | Depends on the API: JSON-RPC sends every transaction in hex (more than twice the block size) and needs polling or long polling; gRPC and Cap'n Proto are binary and can stream new work; a bridge adds one hop | Works with any node that offers `getblocktemplate`, with no change to the node, so a node team does not have to ship Stratum V2 |

1. An Integrated Stratum V2 Full Node connects upstream to pools through Coinbase-Only or Full-Template Job Declaration and Mining, and may also offer a Template Distribution listener for other pools or proxies.
2. Each external connection that an Integrated Stratum V2 Full Node opens or accepts must follow the row of the [Role Matrix](#role-matrix) for that connection: upstream Job Declaration and Mining toward a pool, downstream Mining toward local devices, and any Template Distribution listener. Its internal hand-off of templates needs no Template Distribution connection.
3. A bridge is the Template Provider for the software behind it and must follow the Template Provider row of the [Role Matrix](#role-matrix).
4. One node can fill more than one setup. [Implementations](#implementations) lists examples.

#### Role Matrix

| Role | Base Bitcoin Cash Rules | `0x0001` Negotiation | `0x4C54` Large Templates and Large Coinbases | `0x0002` Worker Tracking | `0x5052` Requested Payout Outputs | `0x4D4D` Merge-Mining Disclosure |
|---|---|---|---|---|---|---|
| Template Provider (native or bridge) | must | must answer | must support `0x03`, `0x04`, `0x08` and `0x09`; a merkle-path-only Template Provider may omit `0x03` and `0x04` ([Merkle-Path-Only Template Providers](#merkle-path-only-template-providers)) | not used | not used | not used |
| Coinbase-Only Job Declaration Client and Server (the default, [Mode Selection](#mode-selection)) | must | must answer | should; must when a coinbase can be more than 65,535 bytes (`0x0A`, `0x5052` `0x07` and the paired Mining `0x06`); `0x01`, `0x02` and `0x05` must not be sent | not used | must for a non-custodial direct-payout pool, including the [Covenant Payout Tree](#covenant-payout-tree) when payees do not fit in the coinbase budget | must not merge-mine (output 0 carries only the empty `CTMM` commitment, if any) |
| Full-Template Job Declaration Client | must | must | must support `0x01`, `0x02`, `0x05` and `0x0A` | not used | must when mining with a non-custodial Job Declaration Server | must send `CTMD` in `excess_data` when output 0 carries a non-empty `CTMM` root |
| Full-Template Job Declaration Server (pool or P2Pool) | must | must answer | must support `0x01`, `0x02`, `0x05` and `0x0A` | not used | must for a non-custodial direct-payout pool, including the [Covenant Payout Tree](#covenant-payout-tree) when payees do not fit in the coinbase budget | must validate `CTMD` when output 0 carries a non-empty `CTMM` root |
| Mining pool server (Standard and Extended Channels) | must | must answer | must support `0x06` and `0x07` on Extended Channels (including custom jobs) when a coinbase can be more than 65,535 bytes | should grant on Extended Channels | not used | must grant and send when merge-mining CashTokens |
| Extended-Channel proxy or Job Declaration Client (Mining side) | must | should | must support `0x06` and `0x07` when handling coinbases of more than 65,535 bytes | should | not used | should when mining CashTokens |
| Translator Proxy ([Stratum V1 Translator Proxies](#stratum-v1-translator-proxies)) | must | should | must support `0x07` when the upstream coinbase can be more than 65,535 bytes | should (one worker name per Stratum V1 device on aggregated channels) | not used | may (verifies `0xCD4D` for its Stratum V1 devices) |
| Standard-Channel firmware | must (no Bitcoin-only assumptions) | may | not needed (`NewMiningJob` carries only the 32-byte merkle root) | not used (single device) | not used | may (`0xCD4D`) |

A node read over its Node API holds no row in this matrix. The pool or Job Declaration Client that reads it holds its own rows and follows the [Node API Rules](#node-api-rules).

#### Full Node Requirements

1. A node does not have to implement Stratum V2. A pool or Job Declaration Client may read work over the Node API of the node, with or without a bridge.
2. A full node that supplies templates, as a Native Template Provider or over its Node API, must report the accurate `size_limit`. Its templates must carry no witness data and no BIP141 witness commitment, and must list transactions in CTOR order. It must supply a new template promptly after each tip change.

#### Node API Rules

1. On the Node API route, the Template Distribution messages of `0x4C54` (`0x03`, `0x04`, `0x08` and `0x09`) do not apply to the node. The software that builds the job must still apply the [Base Bitcoin Cash Rules](#base-bitcoin-cash-rules) and the [Dynamic Consensus Bounds](#dynamic-consensus-bounds). It takes `size_limit` and the other bounds from the Node API (such as the `sizelimit` field of `getblocktemplate`) instead of from `TemplateLimits`.
2. A Node API client must not keep a reply size cap below a full template at the active `size_limit`, in the wire encoding of the API. A JSON-RPC `getblocktemplate` reply carries every transaction in hex, so it is more than twice the block size (more than 64 MB for a 32 MB template). Library defaults below that must not stay in place, such as the 4 MiB receive limit common in gRPC libraries or the default Cap'n Proto traversal limit.
3. A Node API client must still bound each reply, at a full template at the active `size_limit` in the wire encoding of the API.
4. A Node API client should follow new tips through events (ZeroMQ `hashblock`, long polling, gRPC server streams or Cap'n Proto wait calls) rather than periodic polling, as rule 7 of [Bitcoin Cash Adaptation](#bitcoin-cash-adaptation) asks of Template Providers.

### Base Bitcoin Cash Rules

#### Wire Encoding

All integers in Stratum V2 frame headers and extension payloads are little-endian unless stated otherwise, as in core Stratum V2. The core primitive types (`U8`, `U16`, `U24`, `U32`, `U64`, `U256`, `B0_255`, `STR0_255`, `B0_64K`, `B0_16M`, `SEQ0_255[T]`, `SEQ0_64K[T]`, `BOOL`) keep their encodings from [core Stratum V2 section 3.1](https://github.com/stratum-mining/sv2-spec/blob/main/03-Protocol-Overview.md#31-data-types-mapping):

- `U24`: 3-byte unsigned little-endian integer (at most `16,777,215`).
- `B0_255`: 1-byte `U8` length prefix, then raw bytes.
- `STR0_255`: 1-byte `U8` length prefix, then printable ASCII bytes (`0x20` to `0x7E`). Core Stratum V2 treats any other byte as a protocol error ([sv2-spec PR #252](https://github.com/stratum-mining/sv2-spec/pull/252)), and so does this proposal, for every `STR0_255` field it defines.
- `B0_64K`: 2-byte `U16` length prefix, then raw bytes.
- `B0_16M`: 3-byte `U24` length prefix, then raw bytes (at most `16,777,215` bytes).
- `SEQ0_64K[T]`: 2-byte `U16` element count (at most `65,535`), then `count` serialized elements of type `T`.
- Frame header (6 bytes): `extension_type: U16 | msg_type: U8 | msg_length: U24`.
- Channel bit (`0x8000`): bit 15 of `extension_type`. With the channel bit set, extension `0x4C54` has wire `extension_type` `0xCC54` (bytes `54 cc`), and extension `0x4D4D` has wire `extension_type` `0xCD4D` (bytes `4d cd`).

#### Bitcoin Cash Adaptation

1. A Bitcoin Cash Template Provider must not include a BIP141 witness commitment output in `NewTemplate.coinbase_tx_outputs`. A Bitcoin Cash pool or Job Declaration validator must reject any declared coinbase that carries a BIP141 witness commitment (`6a 24 aa 21 a9 ed ...`), and must treat every non-coinbase transaction as having no witness serialization.
2. Wherever core Stratum V2 names `wtxid` (notably `DeclareMiningJob.wtxid_list`), Bitcoin Cash implementations must fill and read those 32-byte hashes as Bitcoin Cash txids in internal byte order (as hashed, not reversed for display).
3. CTOR requires the transactions after the coinbase (index 0) to be in strictly ascending order of txid read as a big-endian number (`SHA256d(tx)` in RPC display order, which is ascending order of the reversed internal byte arrays). Therefore:
   - A Bitcoin Cash Template Provider must send a complete `NewTemplate` on every transaction-set change, and must not rely on append-only incremental merkle updates, whose intermediate branches shift under CTOR.
   - `DeclareMiningJob` transaction lists (`0x01` pages followed by `DeclareMiningJob.wtxid_list`) must be in CTOR order and must not contain duplicate txids or the coinbase transaction.
4. In `CoinbaseOutputConstraints`, `coinbase_output_max_additional_sigops` must be read as reserving Bitcoin Cash SigChecks budget for the coinbase outputs that the pool adds. It is usually `0` for P2PKH and P2SH payout outputs, and must be an accurate count if custom outputs contain signature opcodes.
5. Pools and Job Declaration Clients must limit `ntime` rolling so that shares accepted from miners satisfy the MTP rule (`MTP + 1 <= ntime`) and the active `future_time_limit` of Bitcoin Cash consensus ([Dynamic Consensus Bounds](#dynamic-consensus-bounds)). That limit is two hours before Faster Blocks activates and twelve minutes after it, so it must not be a fixed constant. Where a share chain sets tighter bounds, those bounds apply.
6. Public-facing Stratum V2 endpoints (Mining, Job Declaration, and Template Distribution not on localhost) must support Noise encryption (`NX`, authenticated by the authority key) for interoperability with SRI-based clients and pools. An implementation may offer plaintext Template Distribution on a local link (such as localhost behind a firewall) as an explicit non-default or localhost-only option.
7. Tip changes:
   - Template Providers should learn of new tips from node events (tip hooks or ZeroMQ `hashblock` notifications) rather than multi-second RPC polling.
   - On a new tip, a Template Provider should send `NewTemplate` with `future_template = true` and its `SetNewPrevHash` back to back, so pools and miners can switch to the new tip without waiting behind a transaction push or a competing tip.
   - On a new tip, a Template Provider or Integrated Stratum V2 Full Node should first send an empty template (coinbase only) for that tip, then the full fee-bearing template for the same tip, then refresh templates as fees rise.
   - Template Providers should keep recent tip-competing templates for a short time after a tip change, so that a `SubmitSolution` that arrives just after a reorg or tip advance can still be checked.
   - Pools, Job Declaration Clients and firmware must handle frequent `SetNewPrevHash` and `PayoutOutputsStale` messages. They must not treat ordinary tip races as pool failures, and must not close the connection because of them.
   - Under Faster Blocks, tips change about once a minute instead of once every ten minutes. These rules are unchanged, and they matter ten times as often.

#### Error Codes

Core Stratum V2 uses string error codes and leaves the list to each implementation, which must document what its codes mean ([core Stratum V2 section 3.5](https://github.com/stratum-mining/sv2-spec/blob/main/03-Protocol-Overview.md#35-error-codes)). On Bitcoin Cash connections, the core error messages use the codes below. Each code is a `STR0_255`, so it is printable ASCII. A receiver must log a code it does not know and act on the protocol state, as section 3.5 requires. The codes of `0x5052` are in [Limits and Error Codes](#limits-and-error-codes).

| Error Code | Message | Condition |
|---|---|---|
| `unsupported-feature-flags` | `SetupConnection.Error` | The server does not support a flag that the client set; `flags` lists the unsupported flags ([Refusal and Fallback](#refusal-and-fallback)) |
| `stale-template-id` | `RequestTransactionData.Error` | The template is no longer current |
| `template-id-not-found` | `RequestTransactionData.Error` | The Template Provider does not know the template |
| `template-too-large` | `RequestTransactionData.Error` | The template exceeds the core limits on a connection that can not carry it ([Merkle-Path-Only Template Providers](#merkle-path-only-template-providers), [Backward Compatibility](#backward-compatibility)) |

### Extension Negotiation (0x0001) and Worker Tracking (0x0002)

Extensions `0x0001` ([Extensions Negotiation](https://github.com/stratum-mining/sv2-spec/blob/main/extensions/0x0001-extensions-negotiation.md)) and `0x0002` ([Worker-Specific Hashrate Tracking](https://github.com/stratum-mining/sv2-spec/blob/main/extensions/0x0002-worker-specific-hashrate-tracking.md)) are defined by core Stratum V2. This section sets how Bitcoin Cash implementations use them.

#### Messages of 0x0001

Extension `0x0001` uses `extension_type = 0x0001` (channel bit clear) with three messages:

| `msg_type` | Name | Direction | Payload Layout |
|---|---|---|---|
| `0x00` | `RequestExtensions` | Client -> Server | `request_id: U16 \| requested_extensions: SEQ0_64K[U16]` |
| `0x01` | `RequestExtensions.Success` | Server -> Client | `request_id: U16 \| supported_extensions: SEQ0_64K[U16]` |
| `0x02` | `RequestExtensions.Error` | Server -> Client | `request_id: U16 \| unsupported_extensions: SEQ0_64K[U16] \| required_extensions: SEQ0_64K[U16]` |

#### Extension Namespace

`extension_type` is a 16-bit field, and core Stratum V2 assigns its values for Bitcoin. [Section 3.4](https://github.com/stratum-mining/sv2-spec/blob/main/03-Protocol-Overview.md#34-protocol-extensions) keeps `0x4000` to `0x7FFF` for experimental extensions and out of production equipment unless the core project allocates an id. No id exists for Bitcoin Cash: the project closed a direct-payout extension on the ground that the premise, not the message layout, was wrong ([sv2-spec PR #249](https://github.com/stratum-mining/sv2-spec/pull/249), closed by plebhash, 2026-11-04). The project states that its repository specifies Stratum V2 for Bitcoin, and that a fork of the specification for another chain keeps its own registry, with the section 3.4 rule on experimental ids for that fork to restate or drop ([sv2-spec PR #250](https://github.com/stratum-mining/sv2-spec/pull/250#issuecomment-6637767636), plebhash, 2026-11-04). A Stratum V2 maintainer gave Bitcoin Cash the same advice (bit-aloo, Stratum V2 Discord, 2026-12-15).

This proposal defines that namespace for Bitcoin Cash. The meaning of an `extension_type` value is the pair `(chain_id, extension_type)`, not the 16-bit value alone:

1. On a connection bound to the Bitcoin Cash chain, `extension_type` values in `0x4000` to `0x7FFF` mean what this proposal or a later Bitcoin Cash CHIP assigns. The same value on another chain means what that chain assigns, or nothing.
2. A fork gives the new chain a new `chain_id`, and the chain it split from keeps its own. For a chain that split from another, `chain_id` is the hash of the first block that exists only on that chain: never a block height, and never a block that the parent also has. The genesis block hash, which Bitcoin, Bitcoin Cash, BSV and eCash share, identifies only the chain that never split off (Bitcoin). This proposal uses the hash of block `478,559`, the first Bitcoin Cash block: `000000000000000000651ef99cb9fcbe0dadde1d424bd9f15ff20136191a5eec`.
3. A Bitcoin Cash implementation must not give a value in that range a meaning other than the one this proposal or a later Bitcoin Cash CHIP assigns, and must not assume that a value assigned on another chain carries its Bitcoin Cash meaning.
4. The chain of a connection is established by its endpoint. A server that serves several chains should use a separate endpoint for each. An implementation that cannot establish the chain of a connection must not grant or request these ids on it.
5. Frames are not translated between chains. A proxy that fronts several chains forwards bytes and must not rewrite extension ids.
6. If core Stratum V2 allocates global ids for these extensions, the ids of this proposal stay valid as aliases ([Handshake Rules](#handshake-rules) rule 7).

Worked examples for other chains are in [Use of a Bitcoin Cash Extension Namespace](rationale.md#use-of-a-bitcoin-cash-extension-namespace). The recorded chain ids and extension ids are in [registry.md](registry.md).

An implementation should hardcode the chain id of Bitcoin Cash as a constant and accept a short alias in configuration, such as `bch` or `bch-mainnet`, which it resolves to the full hash before use. For logs it may print a prefix, such as `bch:0000000000651ef9`. A prefix is not an identity: where the full chain id is required, the implementation must compare all 32 bytes.

Chain ids are not compiled per network name. An implementation may ship a default for Bitcoin Cash mainnet, which does not reset. Any other chain takes its chain id from configuration, or learns it from the endpoint. A testnet reset produces a new chain with a new chain id, so a table of network names in code would turn every reset into a release of every dependency. Testnets, resets and chains without a block of their own are covered in [Testnets and resets](registry.md#testnets-and-resets).

#### Handshake Rules

1. Every Bitcoin Cash Stratum V2 server (Template Distribution, Job Declaration and Mining) must implement `0x0001`.
2. A server must reply immediately to a `RequestExtensions` sent after `SetupConnection.Success`: with `RequestExtensions.Success` listing the granted subset, or with `RequestExtensions.Error` if it grants none of the requested extensions or a required extension is missing. A server must not discard `0x0001` frames silently. An `Error` means that no requested id was granted. Whether the connection continues afterwards is decided by the mode of the server, not by the message.
3. A client should wait `clamp(2 * setup_rtt, 250 ms, 10 s)` for that reply.
4. A server that receives `RequestExtensions` before `SetupConnection.Success` completes must close the connection.
5. A peer that receives a frame of extension `0x4C54` (wire `0x4C54` or `0xCC54`), `0x5052` or `0x4D4D` (wire `0x4D4D` or `0xCD4D`) on a connection where that extension was not granted in `RequestExtensions.Success` must close the connection.
6. An implementation must enable `0x4C54`, `0x5052` and `0x4D4D` only on connections bound to the Bitcoin Cash chain ([Extension Namespace](#extension-namespace)). A multi-coin server must not grant them on a connection that serves another chain, and a multi-coin client must not request them there. An implementation that cannot establish the chain of a connection must not grant or request them on it.
7. If the core Stratum V2 project allocates ids for these extensions, the ids of this proposal stay valid as aliases during a transition. A client may request both ids of one extension in one `RequestExtensions`. The server grants at most one id of each pair, the allocated id when it supports it, and that connection uses only the granted id. Messages, payload layouts and rules are the same under either id.

#### Serving Bitcoin Cash

A Template Provider that serves transaction data and a Full-Template Job Declaration Server serve Bitcoin Cash by default: each connection must negotiate `0x4C54` before it is served. In that default:

1. On Template Distribution, when serving full-block transaction data: if the client sends `RequestExtensions` without `0x4C54`, or sends `CoinbaseOutputConstraints` before negotiating `0x4C54`, the server must reply with `RequestExtensions.Error`. The error sets `required_extensions = [0x4C54]`, echoes any unsupported requested IDs, and may use `request_id = 0` when the server closes before constraints. The server must not serve templates on that connection, and may close the connection after the error (or after `SetupConnection.Error`). The refusal is final for that connection: a client that wants the extension must reconnect and request `0x4C54` immediately after `SetupConnection.Success` (rule 3).
2. On Full-Template Job Declaration (`DECLARE_TX_DATA` set): if the client does not negotiate `0x4C54`, the server must reply with `RequestExtensions.Error` listing `required_extensions = [0x4C54]`, and must refuse `AllocateMiningJobToken` on that connection. A client that wants the extension must reconnect and negotiate it there.
3. A client that connects to a Template Provider serving transaction data, or to a Full-Template Job Declaration Server, must request `0x4C54` in a `RequestExtensions` sent right after `SetupConnection.Success`.
4. If the server omits `0x4C54` from `RequestExtensions.Success`, returns `RequestExtensions.Error`, or does not reply within the wait of [Handshake Rules](#handshake-rules) rule 3, the client must fail over or stop with an explicit error naming the missing `0x4C54`. It must not continue in a degraded mode.

#### Backward Compatibility

1. An implementation may serve backward-compatibly only by explicit configuration, and only while clients catch up. It is meant for deployments kept below the core Stratum V2 limits: at most 65,535 transactions per template, replies of at most 16,777,215 bytes, and coinbase fields of at most 65,535 bytes. Multi-coin operation is not the reason for it: a server that already answers `0x0001` grants the ids per endpoint ([Handshake Rules](#handshake-rules) rule 6). A multi-coin deployment uses the allowance on its Bitcoin Cash endpoints only, and only until the clients it serves negotiate `0x4C54`.
2. In backward-compatible serving, a server may serve a connection without `0x4C54`, and a client may continue on such a connection when the server allows it. A client cannot continue by its own choice alone: on a connection where the server requires the extension, the server refuses and the client fails over ([Serving Bitcoin Cash](#serving-bitcoin-cash) rule 4). A server that supports none of the requested extensions replies with `RequestExtensions.Error` and an empty `required_extensions`.
3. In backward-compatible serving, both sides must log a warning at connect time. It must state that templates with more than 65,535 transactions, replies larger than 16,777,215 bytes, or coinbase fields of more than 65,535 bytes will fail (`template-too-large` on Template Distribution, a declaration error on Job Declaration).
4. Backward-compatible serving ends with the transition. A server should turn it off once every client it serves negotiates `0x4C54`, and a new deployment should not enable it. Serving Bitcoin Cash is the behaviour this proposal expects; the allowance exists only so that a deployment reaches it without a flag day.

#### Worker Tracking

1. On Mining connections that support Extended Channels, a server should grant `0x0002` (the core worker-specific hashrate tracking TLV after `SubmitSharesExtended`) when it is requested after `SetupConnection.Success` and before the first channel message.

### Large Templates and Large Coinbases (0x4C54)

Extension `0x4C54` ("LT") defines ten messages across Template Distribution (`0x03`, `0x04`, `0x08`, `0x09`), Job Declaration (`0x01`, `0x02`, `0x05`, `0x0A`) and Mining (`0x06`, `0x07`), plus partial-reply rules for core replies. No single role implements all ten ([Role Matrix](#role-matrix)).

#### Message Summary

| `msg_type` | Wire `extension_type` | Channel Bit | Protocol | Direction | Name |
|---|---|---|---|---|---|
| `0x01` | `0x4C54` | Clear | Job Declaration (Full-Template) | Client -> Server | `DeclareMiningJob.Transactions` |
| `0x02` | `0x4C54` | Clear | Job Declaration (Full-Template) | Server -> Client | `ProvideMissingTransactions.Positions` |
| `0x03` | `0x4C54` | Clear | Template Distribution | Template Provider -> Client | `RequestTransactionData.Transactions` |
| `0x04` | `0x4C54` | Clear | Template Distribution | Template Provider -> Client | `RequestTransactionData.Kept` |
| `0x05` | `0x4C54` | Clear | Job Declaration (Full-Template) | Client -> Server | `DeclareMiningJob.CoinbaseSuffix` |
| `0x06` | `0xCC54` | Set (`0x8000`) | Mining (Extended, custom jobs) | Client -> Server | `SetCustomMiningJob.CoinbaseOutputs` |
| `0x07` | `0xCC54` | Set (`0x8000`) | Mining (Extended) | Server -> Client | `NewExtendedMiningJob.CoinbaseSuffix` |
| `0x08` | `0x4C54` | Clear | Template Distribution | Client -> Template Provider | `SubmitSolution.CoinbaseTx` |
| `0x09` | `0x4C54` | Clear | Template Distribution | Template Provider -> Client | `TemplateLimits` |
| `0x0A` | `0x4C54` | Clear | Job Declaration | Server -> Client | `AllocateMiningJobToken.CoinbaseOutputs` |

#### Chunking Rules

These rules apply to the pages and chunks of `0x4C54` and to message `0x07` of `0x5052`. A sequence is a run of chunk frames with one key, ended by the message named below, which carries the remaining tail of the field.

| Chunk message | Key | Ended by | Open sequences per connection | Bytes bounded by `max_coinbase_size` |
|---|---|---|---|---|
| `0x01` `DeclareMiningJob.Transactions` | `request_id` | `DeclareMiningJob` | 8 pending `request_id` values, counted together with `0x05` | none (bounded by transaction count, see [0x01](#0x01-declareminingjobtransactions)) |
| `0x05` `DeclareMiningJob.CoinbaseSuffix` | `request_id` | `DeclareMiningJob` | 8, counted together with `0x01` | the whole coinbase: fixed header, `coinbase_tx_prefix`, extranonce and the rebuilt `coinbase_tx_suffix` |
| `0x06` `SetCustomMiningJob.CoinbaseOutputs` | `(channel_id, request_id)` | `SetCustomMiningJob` | 8 | the whole coinbase |
| `0x07` `NewExtendedMiningJob.CoinbaseSuffix` | `(channel_id, job_id)` | `NewExtendedMiningJob` | no fixed cap; stale sequences are dropped (rule 9) | the whole coinbase |
| `0x08` `SubmitSolution.CoinbaseTx` | `template_id` | `SubmitSolution` | 4 (active and tip-competing templates) | the whole coinbase, against the `max_coinbase_size` reported for `template_id` (or the active `max_coinbase_size`) |
| `0x0A` `AllocateMiningJobToken.CoinbaseOutputs` | `request_id` | `AllocateMiningJobToken.Success` | 8 | the rebuilt `coinbase_tx_outputs` |
| `0x5052` `0x07` `PayoutOutputs.Chunk` | `request_id` | `0x5052` `0x01` or `0x05` | 8 | the rebuilt `coinbase_tx_outputs` |

1. Every page or chunk (`0x01`, `0x03`, `0x05`, `0x06`, `0x07`, `0x08`, `0x0A` and `0x5052` `0x07`) must be non-empty. A receiver that gets an empty one must close the connection.
2. A sender must send the chunks of a sequence in order, before the message that ends it. The receiver rebuilds the field by concatenating the chunks in arrival order, followed by the field in the ending message. That field may be empty when the chunks carried every byte, or may carry a tail of up to 65,535 bytes.
3. When the field fits its core field (at most 65,535 bytes, or at most 65,535 txids for `0x01`), the sender must send no chunks, so the exchange is byte-for-byte core Stratum V2. When it does not fit, the sender must use chunks.
4. A sender must make every chunk of a sequence except the last at least 65,535 bytes, and every `0x01` page except the last exactly 65,535 txids. It should fill each chunk close to the `U24` frame payload limit.
5. A receiver must close the connection when one sequence exceeds its count cap. The cap is `max(16, ceil(floor(size_limit / min_tx_size) / 65535) + 1)` pages for `0x01`. It is `max(16, ceil(max_coinbase_size / 65535) + 1)` chunks for a coinbase sequence (`0x05`, `0x06`, `0x07`, `0x08`, `0x0A` or `0x5052` `0x07`). A sender that follows rule 4 stays within these caps.
6. A receiver must check the rebuilt size against `max_coinbase_size` (last column above) before it allocates or validates scripts, and must close the connection when the size exceeds it.
7. A receiver that gets a chunk for a key whose ending message has already arrived must close the connection: `0x01` or `0x05` after `DeclareMiningJob`, `0x06` after `SetCustomMiningJob`, `0x08` after `SubmitSolution`, and `0x0A` after `AllocateMiningJobToken.Success`.
8. A receiver must close the connection when a new key would exceed the open-sequence cap above (for `0x01` and `0x05`, a 9th pending `request_id`).
9. If a `SetNewPrevHash` or a different `job_id` arrives before a `0x07` sequence ends with its `NewExtendedMiningJob`, the client must drop the partial `0x07` chunks of the unfinished earlier jobs.

#### Job Declaration Mode Granting Rules

1. On Full-Template Job Declaration (`DECLARE_TX_DATA` set), `0x4C54` enables `0x01`, `0x02`, `0x05` and `0x0A`, and multi-chunk `0x5052` `0x07` replies when `0x5052` is also negotiated.
2. On Coinbase-Only Job Declaration (`DECLARE_TX_DATA` clear), a server should grant `0x4C54` when requested. There, `0x4C54` authorizes only `0x0A` and multi-chunk `0x5052` `0x07` replies (when `0x5052` is also negotiated).
3. A peer that receives `0x01`, `0x02` or `0x05` on a Coinbase-Only Job Declaration connection must close the connection, even when `0x4C54` was granted.
4. When direct-payout coinbases can be more than 65,535 bytes, a Coinbase-Only Job Declaration Server must require `0x4C54` on the Job Declaration connection (for `0x0A` and `0x5052` `0x07`) and on the paired Mining connection (for `0x06`).
5. A Coinbase-Only client should request `0x4C54` whenever its coinbases can be more than 65,535 bytes.

#### Merkle-Path-Only Template Providers

1. A merkle-path-only Template Provider may omit `0x03` and `0x04` at any block size. It serves Coinbase-Only clients, which read `NewTemplate.merkle_path` and need no transaction data.
2. Such a Template Provider may run without `0x4C54` while every coinbase it handles is at most 65,535 bytes. It needs `0x4C54` only to accept `0x08` chunks or to send `0x09`, and may grant it for them. That grant does not start Push Mode.
3. When a client sends `RequestTransactionData` for a template beyond the core limits (more than 65,535 transactions, or a reply larger than 16,777,215 bytes), such a Template Provider must reply with the error code `template-too-large`.

#### 0x01 DeclareMiningJob.Transactions

Job Declaration (Full-Template), client to server, channel bit clear.

```text
request_id: U32 | txid_list: SEQ0_64K[U256]
```

1. Each page carries non-coinbase txids in internal byte order and CTOR order, and precedes the core `DeclareMiningJob` with the same `request_id`.
2. The declared list for `request_id` is the concatenation of every `0x01` page for it, in arrival order, followed by `DeclareMiningJob.wtxid_list`. `DeclareMiningJob` ends the list.
3. The total number of declared transactions, across the pages and `DeclareMiningJob.wtxid_list`, must not exceed `floor(size_limit / min_tx_size)` (for example `32,000,000 / 65 = 492,307` at the 32 MB ABLA floor). A server that receives more must close the connection.
4. A node must bound the declared-transaction data it buffers across all Job Declaration connections at `max(2 * size_limit, 64 MiB)`.

#### 0x02 ProvideMissingTransactions.Positions

Job Declaration (Full-Template), server to client, channel bit clear.

```text
request_id: U32 | unknown_tx_position_list: SEQ0_64K[U32]
```

1. Positions are 0-based `U32` indices into the full declared list (`0x01` pages first, then `DeclareMiningJob.wtxid_list`; coinbase excluded).
2. `unknown_tx_position_list` must be non-empty, and holds at most 65,535 positions (`SEQ0_64K`). A client that receives an empty `0x02` must close the connection.
3. Once `0x4C54` is negotiated on a Full-Template Job Declaration connection, the server must use `0x02` for every missing-transactions request, even when all positions fit in `U16` (below 65,536).
4. A client that negotiates `0x4C54` must accept both `0x02` (`U32`) and core `ProvideMissingTransactions` (`U16`), so that multi-coin servers stay interoperable.
5. If the requested transactions do not fit in one `U24` frame, the client must reply with core `ProvideMissingTransactions.Success` holding the longest non-empty prefix of the requested positions whose serialized transactions fit in one frame. The frame limit here is the full `U24` payload of 16,777,215 bytes ([Frame Size and Merkle Path Depth](#frame-size-and-merkle-path-depth)); a lower configured limit is not allowed on a connection that negotiated `0x4C54`. While `max_tx_size` is below 16,777,215 bytes minus framing overhead (it is 1,000,000 bytes today), every reply holds at least one transaction, so each exchange makes progress.
6. The server must keep at most one outstanding missing-transactions request (`0x02` or core) per `request_id`, must check each returned txid against the declared list, and must request the remaining positions until it has every transaction.
7. On an empty `ProvideMissingTransactions.Success` after positions were requested, or on a txid mismatch, the server must reject the declaration or close the connection.

#### 0x03 RequestTransactionData.Transactions

Template Distribution, Template Provider to client, channel bit clear.

```text
template_id: U64 | transaction_list: SEQ0_64K[B0_16M]
```

1. Each page carries serialized transactions of `template_id` in order, bounded by 65,535 items (`SEQ0_64K`) and one `U24` frame (a payload of at most 16,777,215 bytes). A page must hold at least one transaction ([Chunking Rules](#chunking-rules) rule 1), because core `RequestTransactionData.Success` ends the push and can carry an empty or trailing list.
2. A Template Provider that serves transaction data enters Push Mode on a connection when it grants `0x4C54` there. In Push Mode, the Template Provider must push the transaction list of every template after its `NewTemplate` (and its activating `SetNewPrevHash`, if sent together) and before the next `NewTemplate`.
3. A Full Push is zero or more `0x03` pages, ended by core `RequestTransactionData.Success` (`excess_data` empty, `transaction_list` carrying the remaining transactions, possibly none).
4. The first template after negotiation, and any template after an aborted push, must be sent as a Full Push.
5. If a client with `0x4C54` sends core `RequestTransactionData`, the Template Provider may answer with `0x03` pages followed by core `RequestTransactionData.Success` (or `RequestTransactionData.Error` with `stale-template-id` or `template-id-not-found`, [Error Codes](#error-codes)), without changing the push `base_template_id`.

#### 0x04 RequestTransactionData.Kept

Template Distribution, Template Provider to client, channel bit clear.

```text
template_id: U64 | base_template_id: U64 | kept: B0_16M
```

1. `0x04` starts a Delta Push for `template_id` against `base_template_id`. `base_template_id` must equal the most recent template whose complete transaction list was pushed and verified on this connection.
2. `kept` is a dense bitmap over the non-coinbase transactions of the base template, in CTOR block order. Bit `i` is `(kept[i // 8] >> (i % 8)) & 1` (least-significant bit first within each byte). Bit value `1` means base transaction `i` is kept in `template_id`.
3. `len(kept)` must equal `ceil(base_count / 8)` bytes (`0` bytes when `base_count == 0`).
4. Unused high bits of the last byte (bits `base_count % 8` through `7`, when `base_count % 8 != 0`) must be `0`.
5. A client that receives a bitmap of any other length, or with a non-zero unused high bit, must close the connection.
6. After `0x04`, the Template Provider sends zero or more `0x03` pages of added transactions (those in `template_id` that were not in `base_template_id`), ended by core `RequestTransactionData.Success` carrying the remaining added transactions.
7. When the base template has more than 134,217,720 non-coinbase transactions, its bitmap does not fit in `B0_16M`, and the Template Provider must use a Full Push.
8. The client must take the kept transactions of `base_template_id`, add the transactions from the `0x03` pages and `RequestTransactionData.Success`, and sort the result in CTOR order.
9. Before it accepts `template_id` as the new `base_template_id`, the client must compute the coinbase merkle path (index `0` holds the placeholder `0x00 * 32`, followed by the sorted txids) and check that it equals `NewTemplate.merkle_path` byte for byte.
10. The client must close the connection on a merkle path mismatch, a malformed frame, a `0x04` that arrives after `0x03` pages for `template_id` have started, an unknown `base_template_id`, or a `template_id` that is not the latest announced template.
11. A Template Provider must not block other clients on one slow receiver. It should produce pages as the bounded outbound queue of each connection drains.
12. If a newer `NewTemplate` is ready before the `RequestTransactionData.Success` of the previous template has been sent, the Template Provider must abort the unfinished push and send the new `NewTemplate`.
13. A client that receives a new `NewTemplate` before `RequestTransactionData.Success` completes for the previous template must discard the partial transaction list and clear its `base_template_id`. The next push must then be a Full Push, and a `0x04` before the next completed Full Push must close the connection.

#### 0x05 DeclareMiningJob.CoinbaseSuffix

Job Declaration (Full-Template), client to server, channel bit clear.

```text
request_id: U32 | coinbase_tx_suffix_chunk: B0_16M
```

1. Each chunk carries part of the declared coinbase suffix (outputs and lock time, or the outputs tail) and precedes the core `DeclareMiningJob` with the same `request_id`.
2. The server rebuilds `coinbase_tx_suffix` from the chunks followed by `DeclareMiningJob.coinbase_tx_suffix` ([Chunking Rules](#chunking-rules)).

#### 0x06 SetCustomMiningJob.CoinbaseOutputs

Mining, client to server, channel bit set (wire `extension_type` `0xCC54`).

```text
channel_id: U32 | request_id: U32 | coinbase_tx_outputs_chunk: B0_16M
```

1. Sent on a Mining connection that negotiated `0x4C54`. Each chunk carries part of the serialized coinbase outputs and precedes the core `SetCustomMiningJob` with the same `(channel_id, request_id)`.
2. The rebuilt buffer starts with the `CompactSize` output count, as `SetCustomMiningJob.coinbase_tx_outputs` does when unchunked.
3. A server that receives `0x06` for a Standard Channel must close the connection.

#### 0x07 NewExtendedMiningJob.CoinbaseSuffix

Mining, server to client, channel bit set (wire `extension_type` `0xCC54`).

```text
channel_id: U32 | job_id: U32 | coinbase_tx_suffix_chunk: B0_16M
```

1. Sent to an Extended Channel on a Mining connection that negotiated `0x4C54`. Each chunk carries part of `coinbase_tx_suffix` and precedes the core `NewExtendedMiningJob` with the same `(channel_id, job_id)`.
2. Standard Channels do not receive `0x07`, as `NewMiningJob` carries only the 32-byte `merkle_root`.

#### 0x08 SubmitSolution.CoinbaseTx

Template Distribution, client to Template Provider, channel bit clear.

```text
template_id: U64 | coinbase_tx_chunk: B0_16M
```

1. Each chunk carries part of the full serialized winning coinbase transaction and precedes core `SubmitSolution` (`0x76`) with the same `template_id`.
2. The Template Provider rebuilds `coinbase_tx` from the chunks followed by `SubmitSolution.coinbase_tx` ([Chunking Rules](#chunking-rules)).

#### 0x09 TemplateLimits

Template Distribution, Template Provider to client, channel bit clear. Fixed 36-byte payload.

```text
template_id: U64 | block_size_limit: U64 | max_tx_size: U64 | max_coinbase_size: U64 | min_tx_size: U32
```

1. A Template Provider that granted `0x4C54` on a connection must send `0x09` for every template on that connection. It must send it after `NewTemplate` (and its activating `SetNewPrevHash`, if sent together) and before any `0x03` or `0x04` frame for that `template_id`.
2. The fields carry the active consensus bounds of `template_id`: `block_size_limit` (the `size_limit` of the template), `max_tx_size`, `max_coinbase_size` and `min_tx_size`. A Template Provider must cap the two transaction maxima at `block_size_limit`: send `max_tx_size = min(active max_tx_size, block_size_limit)` and `max_coinbase_size = min(active max_coinbase_size, block_size_limit)`. This applies where the block limit is below the transaction limit, such as chipnet when `size_limit` is 200,000 bytes while both consensus maxima are 1,000,000 bytes.
3. A client must close the connection when any of these holds:
   - any limit in `0x09` is zero;
   - `max_tx_size > block_size_limit`;
   - `max_coinbase_size > block_size_limit`;
   - `min_tx_size > max_tx_size`;
   - `min_tx_size > max_coinbase_size`;
   - `template_id` does not match the latest announced `NewTemplate`;
   - `0x09` arrives after `0x03` or `0x04` frames for `template_id` have started.
4. When `0x03` or `0x04` follows `NewTemplate` with no `0x09` (as earlier `0x4C54` Template Provider builds do), a client may fall back to its last known Node API or chain-floor bounds. A client must use the bounds of a `0x09` whenever it receives one.

#### 0x0A AllocateMiningJobToken.CoinbaseOutputs

Job Declaration (either mode), server to client, channel bit clear.

```text
request_id: U32 | coinbase_tx_outputs_chunk: B0_16M
```

1. Each chunk carries part of the serialized coinbase outputs and precedes core `AllocateMiningJobToken.Success` (`0x51`) with the same `request_id`.
2. The client rebuilds `coinbase_tx_outputs` from the chunks followed by `AllocateMiningJobToken.Success.coinbase_tx_outputs` ([Chunking Rules](#chunking-rules)). The required or placeholder payout outputs of custodial pools and small payout sets fit in 65,535 bytes, so those pools send no `0x0A`.

#### Frame Size and Merkle Path Depth

1. On a connection where `0x4C54` is granted, both peers must accept valid frames up to the full `U24` payload limit of 16,777,215 bytes, plus Noise AEAD overhead on encrypted links. This applies to the chunked messages (`0x03`, `0x05`, `0x06`, `0x07`, `0x08`, `0x0A` and `0x5052` `0x07`), `ProvideMissingTransactions.Success` and `RequestTransactionData.Success`.
2. On such a connection, implementations must not enforce lower private frame caps (such as 1 MiB or 8 MiB) or fixed transaction-count caps (such as 25,000) below `floor(block_size_limit / min_tx_size)`.
3. Every Bitcoin Cash Stratum V2 implementation (Template Distribution, Job Declaration and Extended Channels) must accept `merkle_path` lists of depth at least 32, not a Bitcoin-sized cap of 15 or 16 branches. Depth 32 covers 2^32 = 4,294,967,296 transactions, matching the `U32` positions of `0x02`. Implementations may accept the full `SEQ0_255` bound of 255.

### Coinbase-Only Job Declaration

Coinbase-Only Job Declaration is Job Declaration with the `DECLARE_TX_DATA` flag (bit 0, `0x00000001`) clear in `SetupConnection`, as in [core Stratum V2 Coinbase-only Mode](https://github.com/stratum-mining/sv2-spec/blob/main/06-Job-Declaration-Protocol.md#631-coinbase-only-mode). The declarator builds the block on its own full node, and the pool sees only the coinbase and its merkle path.

#### Mode Selection

1. Coinbase-Only should be the default Job Declaration mode on Bitcoin Cash when two conditions hold. First, the payout rules of the pool remove the gain from block withholding: a non-custodial share-chain pool that verifies winning blocks on chain before crediting them, or trusted and solo declarators. Second, the job does not merge-mine CashTokens.
2. Full-Template Job Declaration (`DECLARE_TX_DATA` set, with `0x4C54` `0x01` to `0x05`) is the mode for these cases:
   - a PPS or FPPS pool that inspects transactions against withholding;
   - a declarator that wants the pool to propagate the found block as well (`PushSolution`);
   - a declarator that merge-mines CashTokens (`CTMD` in `DeclareMiningJob.excess_data`).
3. A PPS or FPPS pool should refuse Coinbase-Only unless it limits Coinbase-Only access to trusted declarators.
4. A non-custodial share-chain pool that verifies winning blocks on chain before it credits block-finding shares may offer Coinbase-Only to every miner, including over Tor and I2P.

#### Wire Flow

1. The Job Declaration Client sends `SetupConnection` with protocol `1` (Job Declaration) and `DECLARE_TX_DATA` clear. Its paired Mining connection must open an Extended Channel with the `REQUIRES_WORK_SELECTION` flag (bit 1) set.
2. The client calls `AllocateMiningJobToken`, and `RequestPayoutOutputs` of `0x5052` on non-custodial pools. It does not send `DeclareMiningJob`. It must install each job on its Mining connection with `SetCustomMiningJob`, carrying the assembled coinbase outputs and its own `merkle_path`.
3. Mining servers must accept that `merkle_path` at a depth of 32 or more ([Frame Size and Merkle Path Depth](#frame-size-and-merkle-path-depth)).
4. [Job Declaration Mode Granting Rules](#job-declaration-mode-granting-rules) set which `0x4C54` messages a Coinbase-Only connection allows.
5. With a merkle-path-only Template Provider on its own node, the client reads `NewTemplate` (including `NewTemplate.merkle_path`) and `SetNewPrevHash`, and does not send `RequestTransactionData`. It delivers a solved block to its node with `SubmitSolution`, preceded by `0x08` chunks when the winning coinbase is more than 65,535 bytes.

#### Refusal and Fallback

1. A pool configured to refuse Coinbase-Only must reject a `SetupConnection` with `DECLARE_TX_DATA` clear by replying with `SetupConnection.Error`, carrying `error_code = "unsupported-feature-flags"` and `flags = 0x00000001` (`DECLARE_TX_DATA`), and then close the connection, as core Stratum V2 does after every `SetupConnection.Error`.
2. A Job Declaration Client that receives this error may open a new connection and set it up in Full-Template mode (`DECLARE_TX_DATA` set, with `0x4C54`), instead of guessing or giving up with no fallback. It must not send a second `SetupConnection` on the refused connection.

#### Validation, Broadcast and Merge-Mining

1. On a Coinbase-Only `SetCustomMiningJob`, the pool must validate:
   - the header fields (`prev_hash`, `nbits`, version mask, `ntime` bounds);
   - the `merkle_path` length (depth 32 or more supported);
   - the coinbase structure (`coinbase_tx_version`, `coinbase_tx_input_nSequence`, `coinbase_tx_locktime`, `coinbase_prefix`, the payout outputs and `max_coinbase_size`);
   - the share proof of work.

   The pool receives no non-coinbase transactions, so it can not check them, their CTOR order, their fees or the block size.
2. Only the declarator holds the full block (`block_available = false` on the pool). The declarator must validate and broadcast the complete winning block as soon as it finds a block-target solution. The pool must not broadcast an incomplete substitute.
3. A `PushSolution` on a Coinbase-Only Job Declaration connection matches no Full-Template declaration held by the pool. The pool must ignore it without replying, and must not treat it as a protocol error or close the connection.
4. A Coinbase-Only job carries no `DeclareMiningJob.excess_data` for `CTMD` leaves, so it must not merge-mine CashTokens. If its coinbase output 0 carries a `CTMM` record, that record must be the empty commitment.

### Stratum V1 Translator Proxies

A Translator Proxy accepts Stratum V1 connections from mining devices and opens Extended Channels upstream, one per device or one aggregated channel for many devices. Upstream is a pool, or the Mining Server of a Job Declaration Client. Coinbase-Only and Full-Template Job Declaration are invisible to the Stratum V1 devices. Stratum V1 itself is outside this specification; these rules cover the Stratum V2 side and the translation boundary.

1. A Translator Proxy must accept `NewExtendedMiningJob.merkle_path` of depth 32 or more ([Frame Size and Merkle Path Depth](#frame-size-and-merkle-path-depth)), and must forward every entry in the `merkle_branch` list of `mining.notify`, with no Bitcoin-sized 15- or 16-branch cap.
2. A Translator Proxy must negotiate `0x4C54` on its upstream Mining connection whenever the upstream coinbase can be more than 65,535 bytes (such as on a direct-payout pool). It must rebuild the suffix from the `0x07` chunks and the core suffix, and send the whole suffix as `coinb2`.
3. `mining.notify` carries `coinb1` and `coinb2` in hex. A coinbase of `max_coinbase_size` bytes therefore needs a JSON line of about `2 * max_coinbase_size` bytes plus about 67 bytes per merkle branch, which is just over 2,000,000 bytes at the 1,000,000-byte `max_coinbase_size` of today. A Translator Proxy must not cap outgoing lines below that.
4. Stratum V1 firmware that mines direct-payout pools should accept lines of that length. It must still bound the lines it reads: an unterminated or longer line must close the connection once it passes about `2 * max_coinbase_size` plus the merkle branch bytes.
5. A Standard-Channel Stratum V2 device receives only the 32-byte `merkle_root`, but a Stratum V1 device receives the whole coinbase on every job. Pools with very large payee sets should weigh that cost when choosing between direct coinbase outputs and the [covenant payout tree](#covenant-payout-tree).
6. On an aggregated channel, a Translator Proxy should negotiate `0x0002` and send the name of each Stratum V1 worker with its shares, so that the pool still sees hashrate per worker.
7. Stratum V1 has no future jobs. A Translator Proxy must hold a `future_job` until the matching `SetNewPrevHash` arrives, then send `mining.notify` with `clean_jobs = true`.
8. A later job on the same tip should go out with `clean_jobs = false`, so that shares on the earlier job of that tip stay valid. Such jobs include the full template after an empty template, and fee refreshes (rule 7 of [Bitcoin Cash Adaptation](#bitcoin-cash-adaptation)).
9. The pool or Job Declaration Client owns the coinbase. A Translator Proxy must not add a witness commitment or change any coinbase byte other than the extranonce it assigns to each Stratum V1 device.
10. Stratum V1 has no counterpart to `0x4D4D`. A Translator Proxy may negotiate `0x4D4D` upstream and verify or log `JobLeaves` (`0xCD4D`) for its Stratum V1 devices.

### Requested Payout Outputs (0x5052)

Extension `0x5052` lets a Job Declaration Client obtain, over the encrypted Job Declaration connection, the coinbase outputs that a direct-payout pool requires for a job token, and lets a second node verify them.

A direct-payout pool pays its miners in the coinbase and can be run by one operator or by a share chain. `0x5052` applies to either: the pool computes the output set for each job token, the miner runs a Job Declaration Client that requests it, and an independent node can recompute it. Custody decides whether the extension applies; topology does not.

#### Support and Negotiation

1. A non-custodial direct-payout pool that serves Job Declaration (such as BitcoinCash-p2poolv2) must support `0x5052`, and must use the [Covenant Payout Tree](#covenant-payout-tree) when its payee set does not fit in the coinbase budget: it must not drop a payee, and it must not move an overflowing payee into custody. A custodial pool may omit `0x5052` and keep single-output custodial payouts.
2. A client negotiates `0x5052` with `RequestExtensions` after `SetupConnection.Success` on a Job Declaration connection (Full-Template or Coinbase-Only), together with `0x4C54` when supported.
3. A pool that serves Mining and Job Declaration grants `0x5052` on Job Declaration connections. A Mining connection or a Template Provider must not grant `0x5052`.
4. Every frame carries `extension_type = 0x5052` with the channel bit clear. Integers are little-endian, and `prev_hash` uses the byte order of `SetCustomMiningJob.prev_hash`.

#### Messages of 0x5052

| `msg_type` | Name | Direction | Summary |
|---|---|---|---|
| `0x00` | `RequestPayoutOutputs` | Client -> Pool | Request the coinbase outputs and scriptSig prefix for a job token |
| `0x01` | `RequestPayoutOutputs.Success` | Pool -> Client | Returns outputs (the tail, if `0x07` chunks preceded), version, sequence, lock time and `coinbase_prefix` |
| `0x02` | `RequestPayoutOutputs.Error` | Pool -> Client | Refusal or staleness error code |
| `0x03` | `PayoutOutputsStale` | Pool -> Client | Notice that the payout anchor or the Bitcoin Cash tip moved |
| `0x04` | `VerifyPayoutOutputs` | Client -> Pool | Independent verification against a second node |
| `0x05` | `VerifyPayoutOutputs.Success` | Pool -> Client | Deterministically recomputed output set for byte-for-byte comparison |
| `0x06` | `VerifyPayoutOutputs.Error` | Pool -> Client | Verification error or rate-limit code |
| `0x07` | `PayoutOutputs.Chunk` | Pool -> Client | Repeatable `B0_16M` output chunks when outputs are more than 65,535 bytes (requires `0x4C54`) |

#### 0x00 RequestPayoutOutputs

Client to pool.

| Field | Type | Meaning |
|---|---|---|
| `request_id` | `U32` | Correlation identifier echoed in the reply |
| `mining_job_token` | `B0_255` | Token from `AllocateMiningJobToken.Success` |
| `available_payout_value` | `U64` | Total distributed, in `base_unit` (satoshis today); must equal `coinbase_tx_value_remaining` of the template |
| `height` | `U32` | Template block height; must be at least `1` |
| `prev_hash` | `U256` | Template previous block hash |
| `nbits` | `U32` | Template compact difficulty target |
| `coinbase_script_head` | `B0_255` | ScriptSig prefix before the coinbase tag (BIP34 height push and an optional client node push); must be at most `23` bytes |
| `operator_name` | `STR0_255` | Configured operator or pool tag string, or empty |
| `node_subversion` | `STR0_255` | BIP14 subversion of the template-building node (for example `/Knuth:1.9.0/`), or empty |

#### 0x01 RequestPayoutOutputs.Success

Pool to client.

| Field | Type | Meaning |
|---|---|---|
| `request_id` | `U32` | Echoed from `RequestPayoutOutputs` |
| `flags` | `U32` | Bit 0 = `EXACT_OUTPUTS` (`0x00000001`); all other bits must be zero |
| `coinbase_tx_version` | `U32` | Required coinbase version (on P2Poolv2: `2`) |
| `coinbase_tx_input_nSequence` | `U32` | Required input sequence (on P2Poolv2: `0xfffffffe`) |
| `coinbase_tx_locktime` | `U32` | Required lock time (on P2Poolv2: `height - 1`) |
| `coinbase_tx_outputs` | `B0_64K` | `CompactSize` output count and serialized outputs, or the trailing bytes after any `0x07` `PayoutOutputs.Chunk` frames (empty if `0x07` carried the whole payload) |
| `coinbase_prefix` | `B0_255` | `coinbase_script_head` followed by a push of the deterministic coinbase tag |

#### Messages 0x02 to 0x06

- `0x02` `RequestPayoutOutputs.Error`: `request_id: U32 | error_code: STR0_255`.
- `0x03` `PayoutOutputsStale`: empty payload (0 bytes). The pool must send it whenever the payout anchor of the token moves (on a share-chain pool, the anchoring share) or the active Bitcoin Cash tip changes. The client should keep mining its last valid installed job, allocate a fresh token and request outputs again, and should not fail over on staleness alone.
- `0x04` `VerifyPayoutOutputs`: the layout of `0x00` with `user_identifier: STR0_255` inserted right after `mining_job_token` (the `AllocateMiningJobToken.user_identifier` identity). A client sends it to a second node that did not issue the token. That node must recompute the outputs deterministically, without storing state or allocating tokens.
- `0x05` `VerifyPayoutOutputs.Success`: the layout of `0x01`, preceded by `0x07` chunks when the outputs are more than 65,535 bytes and `0x4C54` is negotiated.
- `0x06` `VerifyPayoutOutputs.Error`: the layout of `0x02`.

#### 0x07 PayoutOutputs.Chunk

Pool to client, `extension_type = 0x5052`, channel bit clear.

```text
request_id: U32 | coinbase_tx_outputs_chunk: B0_16M
```

1. A pool must not send `0x07` unless both `0x5052` and `0x4C54` were granted on the Job Declaration connection.
2. When the serialized `coinbase_tx_outputs` are more than 65,535 bytes (up to `max_coinbase_size`), the pool must send one or more `0x07` frames in order, then `0x01` (or `0x05`) with the same `request_id`.
3. The client rebuilds the outputs from the `0x07` chunks followed by `coinbase_tx_outputs` of `0x01` or `0x05`. The rebuilt buffer starts with the `CompactSize` output count, followed by all serialized outputs. [Chunking Rules](#chunking-rules) apply.
4. If `0x4C54` was not negotiated on the Job Declaration connection and the serialized outputs are more than 65,535 bytes, the pool must return `0x02` (or `0x06`) with `payout-outputs-too-large`, so that clients supporting only `0x5052` keep working.
5. Clients pass large outputs on over Mining (`0x4C54` `0x06` and `SetCustomMiningJob`) and Full-Template Job Declaration (`0x4C54` `0x05` and `DeclareMiningJob`).

#### Limits and Error Codes

1. A Job Declaration connection may hold output sets for at most 8 open tokens. A pool that receives a request for a 9th must close the connection.
2. A node must limit `VerifyPayoutOutputs` to 1 request in flight and at most 4 requests per second per connection. It must answer excess requests with `verify-rate-limited`, and must not close the connection for them.
3. A node must reject a token whose payout anchor lies more than `MAX_VERIFY_ANCHOR_DEPTH` below its confirmed tip with `unknown-anchor`. A share-chain pool counts the depth in shares and sets the constant to `100`. A pool with another anchor counts it in that unit and sets the constant to cover the reorganisation distance that the pool serves.
4. Sending one of the error codes below must not close the connection. A malformed frame must close the connection.

| Error Code | Condition |
|---|---|
| `invalid-mining-job-token` | Token unknown, expired, used, or fails to decode in verify |
| `stale-payout-outputs` | The payout anchor of the token (on a share-chain pool, the anchoring share), or the Bitcoin Cash template tip or bits, moved |
| `invalid-request` | Unresolved identity, height 0, missing height push or `coinbase_script_head` longer than 23 bytes, invalid value |
| `payout-outputs-too-large` | Outputs exceed the active `max_coinbase_size`, or exceed 65,535 bytes when `0x4C54` is not negotiated |
| `payout-outputs-unavailable` | No payout set exists for the token yet (on a share-chain pool, no PPLNS weights for the window), or the node does not serve payout outputs |
| `unknown-anchor` | Verify anchor missing, uncached, missing its Bitcoin Cash header, or deeper than `MAX_VERIFY_ANCHOR_DEPTH` |
| `verify-rate-limited` | Verify concurrency (more than 1) or rate (more than 4 per second) exceeded |

### Covenant Payout Tree

When the payees of a pool do not fit in its coinbase budget `C`, the pool must pay the overflow through the covenant payout tree, a keyless Bitcoin Cash covenant. The pool must not drop a payee, and it must not move an overflowing payee into custody. `C` is the active `max_coinbase_size` on shares without tokens, or `T = 3,072` bytes on token shares, whose single-input claim hashes the coinbase in VM script. A pool that uses the covenant payout tree must build it as follows:

1. The pool must aggregate payees by locking bytecode (allowed payee types: P2PKH, P2SH20, P2SH32) and sort them in ascending order of credited weight `w_i` (ties broken by locking bytecode, lexicographically). Payees `1..j` whose cumulative output sizes fit in budget `P = C - S` must be paid in the coinbase, with no fee and no dust floor. `S` covers the fixed coinbase overhead, the `CTMM` output 0, the 44-byte P2SH32 tree root output, worst-case padding and the share commitment.
2. If all payees fit in `P + 44`, the pool must omit the tree output and pay every payee in the coinbase. Otherwise the first payee that does not fit, and every larger payee after it, must move into the tree. A payee must not be split between a coinbase output and the tree.
3. The pool must group tree leaves in canonical order with fan-out `F = 500` outputs per node transaction (1 transaction for up to 500 tree payees; 2 levels for up to 250,000 tree payees). Every tree node, including the root in the coinbase, must be a P2SH32 output. Its redeem script must commit to its child outputs, zero tokens on all outputs, input value `V`, `nVersion = 2`, `nLockTime = 0`, `nSequence = 0xffffffff` and a single input. It must also carry deterministic zero filler `Z = 8 * k` bytes for VM operation and hash budget. The script uses the 2022 introspection opcodes and the 2026 loop opcodes (`OP_BEGIN` and `OP_UNTIL`). A pool must not accept a payee set whose tree payees exceed the 250,000-payee limit.
4. The output commitment `H` of `k` serialized outputs `out_0..out_{k-1}` is `acc_0 = empty`, `acc_{i+1} = SHA256(acc_i || out_i)`, `H = acc_k`. `out_i` is the 8-byte little-endian output value, the minimal script-number encoding of the locking script length (one byte for the allowed payee scripts and for P2SH32), and the locking script bytes. Tokens are absent.
5. The root covenant must commit to three fee-rate variants, each a rational rate in `base_unit` per 1,000 bytes. For a variant, `n` is the number of tree payees, `s_i` is the serialized size of the output of payee `i`, `B_j` is the serialized size of node transaction `j`, and `O = sum_j B_j - sum_i s_i` is the bytes that are not payee outputs. Payee `i` funds `phi_i = ceil(s_i * rate_per_kb / 1000) + ceil(O * rate_per_kb / (1000 * n))` and receives its amount less `phi_i`. Each non-root node output holds the total value of its outputs plus `ceil(B_j * rate_per_kb / 1000)`; the root output holds the total tree value, and the root transaction pays `ceil(B_root * rate_per_kb / 1000)` plus the rounding excess of the shared term, which is below `n` satoshis. The root allows the three output commitments in ascending rate order; every other node allows one commitment, the outputs of that variant. BitcoinCash-p2poolv2 starts with `[1000, 2000, 3000]` satoshis per kilobyte (1, 2 and 3 satoshis per byte), which costs about 42 satoshis per payee at 1,000 sat/kB for 500 P2PKH outputs.
6. A tree leaf below the active relay dust threshold at the highest permitted variant must merge into the largest payee, until all tree outputs satisfy relay dust rules.
7. Tree unroll transactions carry no signatures, and their txids are known as soon as the block is found. Nodes of the pool should broadcast them once the coinbase is mature under the active `coinbase_maturity` ([Dynamic Consensus Bounds](#dynamic-consensus-bounds)), and must not assume a fixed count of blocks.
8. Every root and node redeem script must be built from the template in [`covenant/tree_node.cashasm`](covenant/tree_node.cashasm), with the push encoding, fixed parameter slot widths and hash-check form defined there. The serialized script must equal the template bytes for the given parameters; a script with different bytes does not satisfy this specification. [`covenant/vectors.json`](covenant/vectors.json) holds worked vectors and rejected spends, checked by [`covenant/verify_vectors.py`](covenant/verify_vectors.py). The tested reference is the `NodeCovenant` of BitcoinCash-p2poolv2; [`covenant/reference/README.md`](covenant/reference/README.md) links the source and tests.

### CashTokens Merge-Mining Disclosure (0x4D4D)

Extension `0x4D4D` lets a pool show miners which CashTokens ([CHIP-2022-02](https://github.com/cashtokens/cashtokens)) leaves its coinbase output 0 commits to, and deliver proof when a share wins a token claim.

1. A pool that does not merge-mine CashTokens may omit `0x4D4D`. A pool or Full-Template declarator that commits a non-empty CashTokens merge-mining root in coinbase output 0 must support it.
2. All integers are little-endian. `SHA256` is single SHA-256 and `HASH256` is double SHA-256. Hashes are written in internal byte order (not reversed).

#### Output 0 Commitment (CTMM) and Disclosure (CTMD)

Coinbase output 0 carries the 53-byte `CTMM` record:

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

The empty commitment is `root = 0x00 * 32`, `h = 0`, `salt = 0`.

A `CTMD` disclosure blob serializes the leaves behind a non-empty `CTMM` root:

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

1. The 69-byte `TokenSplit` preimage encodes `(0x03 || d_bps u16le || d_hash 32 || f_bps u16le || f_hash 32)`, and `ext = SHA256(split_preimage)`.
2. `d_bps` and `f_bps` must each be at most 10,000. A rate of `0` must pair with an all-zero 32-byte hash, and a rate above `0` with a non-zero `HASH256(locking_bytecode)`.
3. When both rates are zero, the leaf must use `ext = 0x00 * 32` (`split_flag = 0x00`).
4. Tree folding: `slot = u32le(SHA256(0x02 || salt_le4 || category32)[0..4]) mod 2^h`; `leaf_hash = SHA256(0x00 || leaf_preimage_169)`; `node = SHA256(0x01 || left || right)`; empty slots hash as `0x00 * 32`. A `CTMD` leaf set is valid only if its leaves, placed and folded this way with `h` and `salt`, give the root in output 0.

#### Mining Channel Messages

1. `0x4D4D` is negotiated with `0x0001` on Mining connections, Standard or Extended. A server that supports `0x4D4D` must grant it when requested on any connection with mining channels.
2. A server that merge-mines CashTokens must send `JobLeaves` and `WinProof` with the channel bit set (`extension_type = 0xCD4D`, bytes `4d cd`).

`0x00` `JobLeaves` (server to client, `0xCD4D`). The server must send it after each job (`NewMiningJob` or `NewExtendedMiningJob`) whose coinbase commits to a non-empty `CTMM` root, as the next message for that channel.

```text
channel_id: U32 | job_id: U32 | output0: 53B | n: U16 | ctmd: B[n] | aux_branches: (leaf_count * h * 32B)
```

`aux_branches` holds the auxiliary merkle sibling hashes of each disclosed leaf (`h * 32` bytes per leaf, ordered leaf to root, in `CTMD` leaf order).

`0x01` `WinProof` (server to client, `0xCD4D`). The server must send one `WinProof` for each token category whose `target_bits` the submitted share met, after the `SubmitShares.Success` that accepts the share and before any later message for that channel.

```text
channel_id: U32 | job_id: U32 | category: U256 | n: U16 | aux_proof_v2: B[n] | m: U8 | split_preimage: B[m]
```

`m` is `0` (no split) or `69` (`TokenSplit` preimage). `aux_proof_v2` is the AuxProof v2 serialization: `"CTMP" | 0x02 | header (80) | h (1) | salt (4) | aux_branch (32*h) | head_len (u16) | coinbase_head (head_len) | tail_len (u16) | coinbase_tail (tail_len) | d (1) | coinbase_branch (32*d)`, with `h <= 16` and `d <= 25`.

#### Job Declaration and Audit Logs

1. A Full-Template declarator whose coinbase output 0 carries a non-empty `CTMM` root must put the serialized `CTMD` bytes in `DeclareMiningJob.excess_data`.
2. A Full-Template Job Declaration Server must validate that `CTMD` against the root in output 0, and must reject the declaration if it is not valid.
3. Coinbase-Only jobs follow rule 4 of [Validation, Broadcast and Merge-Mining](#validation-broadcast-and-merge-mining).
4. A Standard-Channel device (`NewMiningJob`) does not receive the full coinbase. Merge-mining pools should therefore write owner-readable JSON Lines logs of each Standard-Channel job `(time, channel, job, output0, leaves)` and each win `(time, channel, job, payout_hash, category, proof, split)` for independent audit.

### Dynamic Consensus Bounds

1. Every Bitcoin Cash Stratum V2 implementation must take its bounds from the active consensus parameters, monetary precision (`base_unit`) and network relay fee policy (`min_relay_fee_per_kb`), rather than from constants of one era. They apply at the height and MTP of the target block:
   - `size_limit`: the active ABLA block size limit of the template or parent block (at least 32,000,000 bytes on Bitcoin Cash mainnet today, at least 3,200,000 bytes per one-minute block after Faster Blocks activates, and changing with ABLA state).
   - `max_tx_size`: the active consensus maximum transaction size (1,000,000 bytes today), capped at `size_limit` in `TemplateLimits` as the effective maximum transaction size of a template.
   - `max_coinbase_size`: the active consensus maximum coinbase transaction size (equal to `max_tx_size` today), capped at `size_limit` in `TemplateLimits`. If a future upgrade sets the coinbase limit to `size_limit` or another bound, implementations must track that value.
   - `min_tx_size`: the consensus minimum transaction size (65 bytes since Upgrade 9).
   - `base_unit`: the smallest consensus accounting unit (10^-8 BCH, 1 satoshi, today). If a future upgrade adds fractional satoshis, `base_unit` follows it; `U64` value fields can count units down to 10^-11 BCH.
   - `min_relay_fee_per_kb`: the active network minimum relay fee rate in `base_unit` per 1,000 bytes (1,000 sat/kB, which is 1 sat/byte, today). It can go below 1 sat/byte without a consensus change.
   - `future_time_limit`: the latest header timestamp the node accepts for the target block. It is two hours ahead of node time before Faster Blocks activates, and twelve minutes ahead of the local clock after it, with the transition floor that CHIP-2025-03 defines.
   - `coinbase_maturity`: the depth at which a coinbase output can be spent (100 blocks today; 60,000 ticks, which is 1,000 one-minute blocks, after Faster Blocks activates).
2. Fixed constants of one upgrade era, such as the 32 MB ABLA floor, the 1,000,000-byte `max_tx_size`, the two-hour future-time limit or the 100-block coinbase maturity, must not be hardcoded as permanent wire limits. Faster Blocks changes three of them at one activation.
3. `U64` value fields (`NewTemplate.coinbase_tx_value_remaining` and `available_payout_value` of `0x5052`) must be read as counts of `base_unit`.
4. Implementations must not build a fixed 1 sat/byte rate or an integer-satoshi fee floor into wire semantics.
5. Raising a cap for large blocks or large coinbases must not remove the cap. The [Node API Rules](#node-api-rules) and rule 4 of [Stratum V1 Translator Proxies](#stratum-v1-translator-proxies) apply this to replies and to Stratum V1 lines.

## Rationale

[Appendix: Rationale &rarr;](rationale.md#rationale)

- [Use of Core Stratum V2 Framing and Negotiated Extensions](rationale.md#use-of-core-stratum-v2-framing-and-negotiated-extensions)
- [Use of Mandatory Replies to Extension Requests](rationale.md#use-of-mandatory-replies-to-extension-requests)
- [Use of a Required Extension by Default](rationale.md#use-of-a-required-extension-by-default)
- [Use of One Extension for Large Templates and Large Coinbases](rationale.md#use-of-one-extension-for-large-templates-and-large-coinbases)
- [Use of Delta Pushes with Merkle Path Verification](rationale.md#use-of-delta-pushes-with-merkle-path-verification)
- [Use of Empty-Template-First Tip Changes](rationale.md#use-of-empty-template-first-tip-changes)
- [Use of Node API Setups](rationale.md#use-of-node-api-setups)
- [Choice of Coinbase-Only Job Declaration as the Default](rationale.md#choice-of-coinbase-only-job-declaration-as-the-default)
- [Use of a Separate Payout Extension (0x5052)](rationale.md#use-of-a-separate-payout-extension-0x5052)
- [Use of the Covenant Payout Tree](rationale.md#use-of-the-covenant-payout-tree)
- [Choice of Rational Fee Variants](rationale.md#choice-of-rational-fee-variants)
- [Use of Verifiable Merge-Mining Disclosure](rationale.md#use-of-verifiable-merge-mining-disclosure)
- [Use of Dynamic Consensus Bounds](rationale.md#use-of-dynamic-consensus-bounds)
- [Choice of U64 Value Fields Counted in base_unit](rationale.md#choice-of-u64-value-fields-counted-in-base_unit)
- [Use of Translator Proxies for Stratum V1 Hardware](rationale.md#use-of-translator-proxies-for-stratum-v1-hardware)
- [Choice of Minimal Firmware Requirements](rationale.md#choice-of-minimal-firmware-requirements)

## Evaluation of Alternatives

[Appendix: Evaluation of Alternatives &rarr;](alternatives.md#evaluation-of-alternatives)

- [Changing Core Stratum V2 Messages](alternatives.md#changing-core-stratum-v2-messages)
- [A Separate Bitcoin Cash Wire Protocol](alternatives.md#a-separate-bitcoin-cash-wire-protocol)
- [Wider Frame Lengths Instead of Chunking](alternatives.md#wider-frame-lengths-instead-of-chunking)
- [U64 Missing-Transaction Positions](alternatives.md#u64-missing-transaction-positions)
- [Coinbase Fields Capped at 65,535 Bytes](alternatives.md#coinbase-fields-capped-at-65535-bytes)
- [Upstream 0x0003 Weight-Based Payouts for P2Pool](alternatives.md#upstream-0x0003-weight-based-payouts-for-p2pool)
- [U128 Value Fields Now](alternatives.md#u128-value-fields-now)
- [A Separate Extension for Large Coinbases](alternatives.md#a-separate-extension-for-large-coinbases)
- [Coinbase-Only Job Declaration Alone](alternatives.md#coinbase-only-job-declaration-alone)

## Risk Assessment

[Appendix: Risk Assessment &rarr;](risk-assessment.md#risk-assessment)

- [Risks and Security Considerations](risk-assessment.md#risks-and-security-considerations)
  - [Memory and CPU Exhaustion](risk-assessment.md#memory-and-cpu-exhaustion)
  - [Unnegotiated Frames and Connection State](risk-assessment.md#unnegotiated-frames-and-connection-state)
  - [Template Divergence Under Delta Pushes](risk-assessment.md#template-divergence-under-delta-pushes)
  - [Slow Readers on Template Distribution](risk-assessment.md#slow-readers-on-template-distribution)
  - [Verification Load on Requested Payout Outputs](risk-assessment.md#verification-load-on-requested-payout-outputs)
  - [Hidden Merge-Mining Leaves](risk-assessment.md#hidden-merge-mining-leaves)
  - [Block Withholding Under Coinbase-Only Job Declaration](risk-assessment.md#block-withholding-under-coinbase-only-job-declaration)
  - [Unbounded Buffers After Raised Caps](risk-assessment.md#unbounded-buffers-after-raised-caps)
  - [Untested Large-Template Code Paths](risk-assessment.md#untested-large-template-code-paths)
  - [Mixed-Coin Pool Compatibility](risk-assessment.md#mixed-coin-pool-compatibility)
  - [Consensus Changes Beyond the Wire Limits](risk-assessment.md#consensus-changes-beyond-the-wire-limits)
- [Upgrade Costs](risk-assessment.md#upgrade-costs)
- [Ongoing Costs](risk-assessment.md#ongoing-costs)
- [Scaling Limits and Upgrade Triggers](risk-assessment.md#scaling-limits-and-upgrade-triggers)

## Test Vectors

The [`conformance/`](conformance/README.md) and [`covenant/`](covenant/README.md) directories hold the test material for this proposal:

- [`conformance/README.md`](conformance/README.md): the conformance test matrix by role. It covers Template Providers, Coinbase-Only and Full-Template Job Declaration (`CO-01` to `CO-05`, `JD-01` to `JD-09`), Extended Mining pools and proxies, Translator Proxies (`TR-01` to `TR-05`), Node API template sources (`SRC-01`, `SRC-02`), `0x5052` and `0x4D4D`. Its +/-1 boundary checks include 65,535 against 65,536 transactions and `size_limit / 65` against one more. They also cover the `U24` maximum of 16,777,215 bytes against one more, `Kept` bitmap lengths and unused bits, `TemplateLimits`, `merkle_path` depth 32, empty chunks and chunk-count caps, and coinbase reassembly past 16,777,215 bytes.
- [`conformance/test-vectors.json`](conformance/test-vectors.json): hex frames (header and payload) for `0x0001`, `0x4C54` (`0x01` to `0x0A`), `0x5052` (`0x00` to `0x07`) and `0x4D4D` (`0x00`, `0x01`), plus `Kept` bitmap vectors and `CTMD` to `output0` root-folding and AuxProof v2 fixtures.
- [`conformance/verify_vectors.py`](conformance/verify_vectors.py): a Python 3 standard-library verifier for frame round-trips, channel-bit headers (`0x4C54`, `0xCC54`, `0xCD4D`), `CTMD` root folding, AuxProof v2 parsing, bitmap edge cases, boundary invariants, and the ASCII punctuation of every Markdown file.
- [`conformance/live/`](conformance/live/README.md): scripts that run Knuth and P2Pool against each other and check that the `TemplateLimits` a Template Provider sends are the limits it enforces.
- [`covenant/`](covenant/README.md): the normative [node redeem script template](covenant/tree_node.cashasm), worked [vectors](covenant/vectors.json) for one-output, three-output, 500-output and root nodes with commitment chains, canonical and rejected spends and fee-rate variants, and the [verifier](covenant/verify_vectors.py) that rebuilds them from the template. The [reference notes](covenant/reference/README.md) link the tested BitcoinCash-p2poolv2 implementation.

## Implementations

Status as of 2026-12-22. The CHIP maintainer maintains BitcoinCash-p2poolv2 and Pickaxe and wrote the Knuth Stratum V2 pull requests. Message numbers below are what each repository implements, not the messages a role may use.

- [BitcoinCash-p2poolv2](https://github.com/CyberAshven/BitcoinCash-p2poolv2): P2Pool node acting as Job Declaration Server (Coinbase-Only by default, and Full-Template) and Template Distribution client. The current tree serves Stratum V2 only. It implements Coinbase-Only by default, `0x0001`, `0x0002`, `0x4C54` `0x01` to `0x0A`, `0x5052` `0x00` to `0x07`, `0x4D4D` and the covenant payout tree (`F = 500`, fee rates per 1,000 bytes). [PR #336](https://github.com/CyberAshven/BitcoinCash-p2poolv2/pull/336), merged into the `alpha` branch, added `0x4C54` `0x05` to `0x0A` and `0x5052` `0x07` with the Chunking Rules, checks STR0_255 as printable ASCII and applies the Faster Blocks future time limit. [PR #337](https://github.com/CyberAshven/BitcoinCash-p2poolv2/pull/337), merged into `alpha`, removed the `sv2_backward_compatible` setting: it requires `0x4C54` of every Job Declaration connection, of a Mining connection that sets its own jobs and of its Template Provider (Serving Bitcoin Cash, Backward Compatibility rule 4), and logs a warning for each refusal naming the peer and what it sent. Coinbase-Only Job Declaration is in the [v0.0.1-alpha pre-release](https://github.com/CyberAshven/BitcoinCash-p2poolv2/releases/tag/v0.0.1-alpha).
  - Reference documentation: [`docs/bch-job-declaration.md`](https://github.com/CyberAshven/BitcoinCash-p2poolv2/blob/main/docs/bch-job-declaration.md).
  - [Coinbase-Only rules and open-access rationale](https://github.com/CyberAshven/BitcoinCash-p2poolv2/blob/main/docs/bch-job-declaration.md#coinbase-only).
  - [Configuration keys such as `sv2_coinbase_only`](https://github.com/CyberAshven/BitcoinCash-p2poolv2/blob/main/docs/bch-job-declaration.md#running-it).
  - [Binary version-5 token layout, `donation=` and `min-payout=` mining-identity options, and the 120-second, 64-token eviction lifecycle](https://github.com/CyberAshven/BitcoinCash-p2poolv2/blob/main/docs/bch-job-declaration.md#job-tokens).
  - [Declared coinbase validation rules](https://github.com/CyberAshven/BitcoinCash-p2poolv2/blob/main/docs/bch-job-declaration.md#rules-a-declared-job-must-meet).
  - [The optional `POST /jd_prepare` HTTP endpoint](https://github.com/CyberAshven/BitcoinCash-p2poolv2/blob/main/docs/bch-job-declaration.md#read-only-preparation-for-an-external-declarator).
  - [Encrypted Noise and two-node Bitcoin Cash Node regtest harnesses](https://github.com/CyberAshven/BitcoinCash-p2poolv2/blob/main/docs/bch-job-declaration.md#tests).
- [Knuth](https://github.com/k-nuth/kth): Integrated Stratum V2 Full Node (Template Provider, local Mining Server, built-in Job Declaration Client) that also serves the Node API. Merkle-path-only Template Distribution is merged ([#804](https://github.com/k-nuth/kth/pull/804)) and released since v1.8.0; the rest of the Stratum V2 stack is under review.
  - Reference documentation: [`docs/sv2.md`](https://github.com/k-nuth/kth/blob/master/docs/sv2.md), including the [template flow](https://github.com/k-nuth/kth/blob/master/docs/sv2.md#template-flow).
  - Under review: Noise ([#807](https://github.com/k-nuth/kth/pull/807)); local Mining Server with printable `STR0_255` fields and the core error codes of this proposal ([#817](https://github.com/k-nuth/kth/pull/817)); built-in Job Declaration Client with Coinbase-Only default, Full-Template, solo fallback and a printable identity ([#832](https://github.com/k-nuth/kth/pull/832)); failover between upstreams ([#833](https://github.com/k-nuth/kth/pull/833)); Tor and I2P upstreams ([#993](https://github.com/k-nuth/kth/pull/993), [#1005](https://github.com/k-nuth/kth/pull/1005)); `0x5052` `0x00` to `0x06` ([#834](https://github.com/k-nuth/kth/pull/834)) and `0x07` ([#835](https://github.com/k-nuth/kth/pull/835)); `0x4C54` `0x01` to `0x0A` ([#835](https://github.com/k-nuth/kth/pull/835), [#879](https://github.com/k-nuth/kth/pull/879)); `0x0002` ([#881](https://github.com/k-nuth/kth/pull/881)); empty-template-first tip changes ([#1184](https://github.com/k-nuth/kth/pull/1184)); `0x4D4D` ([#1186](https://github.com/k-nuth/kth/pull/1186)).
  - Node API: JSON-RPC `getblocktemplate` on `master`; mining over gRPC and Cap'n Proto under review in [#1181](https://github.com/k-nuth/kth/pull/1181) and [#1183](https://github.com/k-nuth/kth/pull/1183).
  - [#834](https://github.com/k-nuth/kth/pull/834) is the default path. `sv2.jd.mode` defaults to `coinbase-only`: the node does not send the transaction list, asks the pool for the coinbase outputs (`0x5052` `0x00` to `0x03`), and installs them with `SetCustomMiningJob`. It can also check those outputs against a second pool node (`0x5052` `0x04` to `0x06`) and compares them byte for byte before it declares. `PayoutOutputsStale` never fails over: the node waits for the next template. On its own, #834 covers a payout of at most 65,535 bytes and does not request `0x4C54`.
  - [#835](https://github.com/k-nuth/kth/pull/835) and [#879](https://github.com/k-nuth/kth/pull/879) lift the transaction-count limit. A template of more than 65,535 transactions is declared in pages (`0x4C54` `0x01` and `0x02` on Job Declaration, `0x03` and `0x04` on Template Distribution). A `ProvideMissingTransactions` reply that does not fit one frame carries the longest prefix that fits, and the pool asks again. Once `0x4C54` is granted, frames up to the full `U24` length of 16,777,215 bytes are sent and received on every connection, as [Frame Size and Merkle Path Depth](#frame-size-and-merkle-path-depth) requires.
  - [#835](https://github.com/k-nuth/kth/pull/835), which builds on #834, also carries coinbases above 65,535 bytes as chunks, up to the 1,000,000-byte consensus transaction limit. With it, coinbase-only requests `0x4C54` too. The client sends `0x05` to the Job Declaration Server in Full-Template and `0x06` on the Mining connection in Coinbase-Only, rebuilds `0x0A` and `0x5052` `0x07` (from the pool and from the second node), and receives `0x07` from an upstream pool. The local Mining Server answers `RequestExtensions`, grants `0x4C54`, and sends `0x07` to downstream Extended Channels. A sequence is capped at 17 chunks and 1,000,000 bytes. Full-Template requires `0x4C54` from the Job Declaration Server: without the grant the node mines solo and does not continue degraded, and a Coinbase-Only refusal leads to one Full-Template retry on a new connection.
  - [#879](https://github.com/k-nuth/kth/pull/879), which builds on #835, adds the Template Provider side: it sends `0x09` after `SetNewPrevHash` and before any `0x03` or `0x04`, and receives `0x08`. It refuses every client that does not request `0x4C54` ([Serving Bitcoin Cash](#serving-bitcoin-cash) rule 1) and has no backward-compatible serving ([Backward Compatibility](#backward-compatibility) rule 4). Each refusal is logged as a warning that names the client and what it sent. Clients of the released merkle-path-only Template Provider must request `0x4C54`.
  - Not yet in Knuth: `ntime` rolling is bounded by a fixed two hours, not by the active `future_time_limit` that rule 5 of [Bitcoin Cash Adaptation](#bitcoin-cash-adaptation) requires. The fix waits on the Faster Blocks `future_time_limit` of [#1109](https://github.com/k-nuth/kth/pull/1109).
- [Pickaxe](https://github.com/CyberAshven/pickaxe-miner): miner, Job Declaration client and server, Template Distribution client and server, and merge-mining. It originated the `CTMM` and `CTMD` v2 and `0x4D4D` disclosure format, merged in [PR #70](https://github.com/CyberAshven/pickaxe-miner/pull/70). On its `dev` branch it implements `0x0001`, `0x0002`, `0x5052` `0x00` to `0x07`, and `0x4C54` `0x01` to `0x0A`. Its `0x4C54` `0x01` and `0x02` are in Job Declaration and `0x03` and `0x04` in Template Distribution. [PR #196](https://github.com/CyberAshven/pickaxe-miner/pull/196), merged into `dev`, added `0x4C54` `0x05` to `0x0A` on its Job Declaration client and server and its Template Distribution client and server and `0x5052` `0x04` to `0x07` on its Job Declaration server and `0x07` on its client. It counts ASERT ticks across the Chipnet switch to one-minute blocks. [PR #205](https://github.com/CyberAshven/pickaxe-miner/pull/205), merged into `dev`, adds the `VerifyPayoutOutputs` (`0x5052` `0x04`) client (`--jd-verify-node`), Mining server `0x4C54` `0x06` and `0x07`, strict `0x4C54` with refusal warnings across Template Distribution, both Full-Template and Coinbase-Only Job Declaration, and Mining work selection, Handshake rule 5 closing on ungranted BCH extensions, active Faster Blocks `future_time_limit` on Chipnet and Mainnet, empty `0x02` `ProvideMissingTransactions` rejection, and round-trip tests against all 23 conformance vectors. [PR #209](https://github.com/CyberAshven/pickaxe-miner/pull/209), merged into `dev`, carries chunked `0x07` coinbase suffixes through its P2Pool SV2 relay door and its Stratum V1 adapter, puts the job number the device knows in `0x4D4D` `0x00` and `0x01`, closes on a `SetCustomMiningJob` whose coinbase is over 1,000,000 bytes, and accepts shares up to exactly the active `future_time_limit`. It reads node work over the Node API (JSON-RPC, bchd gRPC, Knuth gRPC or Cap'n Proto).
- [Mujina](https://github.com/256foundation/mujina): ASIC mining firmware (Stratum V1) that reaches Stratum V2 pools through a Translator Proxy. The open pull request [`256foundation/mujina#155`](https://github.com/256foundation/mujina/pull/155), ready for review since 2026-12-06, raises its pool message cap to 2 MiB so that `mining.notify` can carry a 1,000,000-byte coinbase.

The Knuth Template Provider sends `0x4C54` `0x09` and receives `0x08` ([#879](https://github.com/k-nuth/kth/pull/879)), and the BitcoinCash-p2poolv2 and Pickaxe Template Distribution clients send `0x08` and read `0x09`. The Knuth Job Declaration Client sends `0x05` and `0x06` and reads `0x0A`, `0x07` and `0x5052` `0x07` ([#835](https://github.com/k-nuth/kth/pull/835)). The BitcoinCash-p2poolv2 and Pickaxe Job Declaration Servers receive `0x05` and send `0x0A` and `0x5052` `0x07`, and both BitcoinCash-p2poolv2 and Pickaxe receive `0x06` and send `0x07` as a pool. The Pickaxe P2Pool SV2 relay door and Stratum V1 adapter also carry `0x07` from the pool to the device.

## Stakeholders

[Stakeholders &rarr;](stakeholders.md#stakeholders)

## Feedback & Reviews

- [CHIP repository issues](https://github.com/CyberAshven/CHIP-BitcoinCash-StratumV2/issues)
- [Bitcoin Cash Research thread](https://bitcoincashresearch.org/t/chip-2026-12-stratum-v2-for-bitcoin-cash/2837)

## Acknowledgements

This specification builds on the following work:

- the upstream Stratum V2 specification ([`stratum-mining/sv2-spec`](https://github.com/stratum-mining/sv2-spec));
- ABLA ([CHIP-2023-04](https://gitlab.com/0353F40E/ebaa)) and the keyless payout-commitment switch design by `bitcoincashautist` ([gist](https://gist.github.com/A60AB5450353F40E/56e61ea9f90e78e64e6e0d6d3dc3a343));
- Pickaxe (`pickaxe-miner`) for the `CTMM` and `CTMD` v2 and `0x4D4D` merge-mining disclosure format;
- Knuth (`k-nuth/kth`) for native Template Distribution on Bitcoin Cash;
- `BitcoinCash-p2poolv2` for the first `0x4C54`, `0x5052` and covenant payout tree implementations and test runs, from which the `covenant/` template and vectors are taken.

## Changelog

- **v0.0.1 (2026-12-17)**: First published version. It defines the Bitcoin Cash extension namespace, the chain binding rules, the chain id derivation for forks, testnets and resets, the deviation from the experimental id rule, and the extensions `0x4C54`, `0x5052` and `0x4D4D`. It takes the bounds that Faster Blocks changes (the per-block size floor, the future-time limit and coinbase maturity) from the active consensus rules, and records each implementation by pull request.

## Copyright

This document is placed in the public domain under CC0-1.0 Universal ([LICENSE](LICENSE)).
