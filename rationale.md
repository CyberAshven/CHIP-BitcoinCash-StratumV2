# Rationale

This document explains the design decisions of [CHIP-2026-12 Stratum V2 for Bitcoin Cash](README.md); terms are defined in [Terms](README.md#terms).

<details>

<summary><strong>Table of Contents</strong></summary>

- [Use of Core Stratum V2 Framing and Negotiated Extensions](#use-of-core-stratum-v2-framing-and-negotiated-extensions)
- [Use of a Bitcoin Cash Extension Namespace](#use-of-a-bitcoin-cash-extension-namespace)
- [Use of Mandatory Replies to Extension Requests](#use-of-mandatory-replies-to-extension-requests)
- [Use of a Required Extension by Default](#use-of-a-required-extension-by-default)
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

The identifiers `0x4C54`, `0x5052` and `0x4D4D` lie in the range `0x4000` to `0x7FFF`, which core Stratum V2 keeps for experimental extensions. [Use of a Bitcoin Cash Extension Namespace](#use-of-a-bitcoin-cash-extension-namespace) covers the namespace, the position of the upstream project and the reference implementation, and worked examples for other chains.

A multi-coin pool that already runs Stratum V2 for Bitcoin enables `0x0001` and `0x4C54` on its Bitcoin Cash endpoints and keeps core behaviour on its Bitcoin endpoints. Multi-coin operation is not the reason for backward-compatible serving: a server that already answers `0x0001` grants the ids per endpoint. The allowance exists because a Bitcoin Cash deployment may reach a running pool before its clients catch up, and it ends when they do. The pool adds `0x5052` and `0x4D4D` only if it pays miners in the coinbase or merge-mines CashTokens.

On small blocks, `0x4C54` adds no frames. With at most 65,535 transactions and coinbase fields of at most 65,535 bytes, the traffic is byte-for-byte core Stratum V2. This is what lets backward-compatible serving take core clients below those limits.

## Use of a Bitcoin Cash Extension Namespace

[Core Stratum V2 section 3.4](https://github.com/stratum-mining/sv2-spec/blob/main/03-Protocol-Overview.md#34-protocol-extensions) requires each `extension_type` value either to sit in `0x4000` to `0x7FFF` and stay out of production equipment, or to be allocated. Allocations are requested by email to the Bitcoin Protocol Development List and `extensions@stratumprotocol.org`, and [section 3.4.1](https://github.com/stratum-mining/sv2-spec/blob/main/03-Protocol-Overview.md#341-extension-type-field-usage) places the registry in the specification repository. No allocation exists for Bitcoin Cash: the project closed a direct-payout extension on the ground that the premise, not the message layout, was wrong ([sv2-spec PR #249](https://github.com/stratum-mining/sv2-spec/pull/249), closed by plebhash, 2026-11-04). It states that the repository specifies Stratum V2 for Bitcoin, and that a fork of the specification for another chain keeps its own registry, with the section 3.4 rule on experimental ids for that fork to restate or drop ([sv2-spec PR #250](https://github.com/stratum-mining/sv2-spec/pull/250#issuecomment-6637767636), plebhash, 2026-11-04). A Stratum V2 maintainer gave Bitcoin Cash the same advice (bit-aloo, Stratum V2 Discord, 2026-12-15).

The proposal therefore keys the meaning of an `extension_type` value on a pair, `(chain_id, extension_type)`, and defines the Bitcoin Cash namespace inside the range ([Extension Namespace](README.md#extension-namespace)). `chain_id` must change at every fork. The genesis block hash does not work, because Bitcoin, Bitcoin Cash, BSV and eCash share it. The hash of the first block that only the chain has does work, because a fork produces a block that no other chain has.

### Examples

The chain id below is the hash of that block on that chain, not the block height. The records that count are in [registry.md](registry.md); the rows below are illustrations, and a chain publishes its own row when it ships.

| Chain | Chain id | Range it may define | Result |
|---|---|---|---|
| Bitcoin | block `0` | `0x4000` to `0x7FFF` for experiments, allocated ids for production | Bitcoin Cash never grants a Bitcoin Cash id on a Bitcoin connection |
| Bitcoin Cash | block `478,559` | `0x4000` to `0x7FFF` | `0x4C54`, `0x5052` and `0x4D4D` as defined by this proposal |
| BSV | block `556,767` | `0x4000` to `0x7FFF` | It may give `0x4C54` a different meaning; no collision with Bitcoin Cash |
| eCash | block `661,648` | `0x4000` to `0x7FFF` | Same; a pool serving both chains grants each endpoint its own list |
| DigiByte | block `0` | `0x4000` to `0x7FFF` | Independent chain with its own genesis; SHA256d is one of its five algorithms, so it shares hardware but not history |

A worked deployment: a pool serves Bitcoin on port `3333`, Bitcoin Cash on `3334` and eCash on `3335`, each with its own grant list. A client on `3334` requests `0x4C54` and receives the Bitcoin Cash meaning. A client on `3335` requests `0x4C54` and receives what eCash assigns, or nothing. Frames never cross endpoints. If a server ever granted a Bitcoin Cash id on the eCash endpoint, the client checks `prev_hash` against its own chain before it mines.

### Why the chain id is a block hash

An integer would need an authority: a registry that decides who owns which value, a queue, and a rule for disputes. The Stratum V2 registry is the specification repository, which serves Bitcoin only and leaves a fork for another chain to keep its own registry ([sv2-spec PR #250](https://github.com/stratum-mining/sv2-spec/pull/250#issuecomment-6637767636)). The address it gives for allocation requests, `extensions@stratumprotocol.org`, has no mail server. A block hash needs none of that. Any chain computes its own value from a block it already has, and no one can be refused one.

| Identifier | Size | Assigned by | Problem |
|---|---|---|---|
| Integer | 1 to 2 bytes | a registry | needs an authority, a queue and dispute rules, and can be squatted |
| Name string | variable | convention | spelling, case and aliases, and every chain claims the short names |
| Network magic | 4 bytes | each implementation | Bitcoin Cash and BSV inherited the same value |
| SLIP-44 coin type | 4 bytes | a registry | it numbers coins for wallet key paths, and the registry is not ours |
| Block hash | 32 bytes | nobody | none, and it is already public and verifiable |

The size costs nothing at runtime. The chain id is not in the frame header and not in any message, so 32 bytes cost what 1 byte would. It appears in configuration, in logs, in documentation and in the optional `prev_hash` check. Implementations should hardcode the Bitcoin Cash value, accept a short alias such as `bch` in configuration, and compare all 32 bytes.

### Test networks, resets and shared history

A testnet derives its chain id the same way, and the rules that would cost an allocator a dispute cost a hash nothing. A fork point is a block that both chains have, so its hash names the parent, not the child; the id is the first block only the child has. A reset produces a new chain, hence a new id, and the previous id retires with the chain it named.

This is why an implementation must not compile a table of chain ids keyed by network name. Every testnet creation and every reset would then be a release of every dependency that carries the table. Mainnet may be a compiled default because it does not reset. Everything else comes from configuration or from the endpoint. Where two chains share an id anyway, as every regtest and every snapshot clone does, the endpoint binding of [Extension Namespace](README.md#extension-namespace) rule 4 separates them, and the id check is a local mode rather than an identity.

### What another chain needs to do

1. Choose `chain_id` as the hash of the first block that only it has, the first block after its last fork, or the genesis hash if it never forked.
2. Assign the ids it needs inside `0x4000` to `0x7FFF` and publish what each one means.
3. Bind the ids to its own endpoints, and refuse them on a connection whose chain it cannot establish.
4. Answer `0x0001`, and never rewrite extension ids in a proxy.

A server that serves one chain does not compare a chain id. A client from another chain either hashes a Bitcoin Cash template, which is valid Bitcoin Cash work, or submits work that Bitcoin Cash validation rejects. Neither case costs the chain anything, and neither is a reason to bind ids more tightly inside a single-chain node.

The binding rules protect the other direction. A Bitcoin Cash client pointed at a foreign endpoint must not mine there, and must not be granted a Bitcoin Cash id on that connection. That is a Bitcoin Cash user losing money, which is why the rules exist. A Bitcoin client reaching a Bitcoin Cash server is the harmless case, and a node does not defend against it.

### Which components need a chain id

A chain id is needed only where one component holds more than one chain at once.

| Component | Chains it holds | Can it mix them |
|---|---|---|
| A node with Stratum V2 built in | one | no |
| A proxy in front of one node | one | no |
| A multi-coin pool | several | yes, per endpoint |
| A multi-coin proxy | several | yes |

A node that serves one chain is never in that position, so it does not compare a chain id and has nothing to defend. The risk lives entirely in the multi-chain layer: a pool front end, or a proxy that fronts several chains.

This is why [Handshake Rules](README.md#handshake-rules) rule 5 forbids translating frames, and why rule 4 puts the chain on the endpoint. Both rules exist for the multi-chain layer. Remove that layer and the class of error disappears with it: no frame translation, no second tip, no second `prev_hash`, and no way to hand Bitcoin Cash work to an endpoint on another chain.

A translator for Stratum V1 hardware has the same shape as a node. It bridges ASICs to one chain, so it inherits the same answer: no chain id and no mixing, with `0x4C54` negotiated upstream whenever the upstream coinbase can be more than 65,535 bytes ([Use of Translator Proxies for Stratum V1 Hardware](#use-of-translator-proxies-for-stratum-v1-hardware)). It becomes a multi-chain proxy only if someone builds it that way, and then rules 4 and 5 apply.

Integrated Stratum V2 is therefore the reference deployment, and the simplest correct one: one process, one chain, one set of listeners, and no middlebox that must be correct about a rule the node satisfies by construction.

### Relationship to upstream and the reference implementation

Upstream is the Stratum V2 specification and its reference implementation, the SRI libraries (`stratum-mining/stratum`). The specification owns the frame header, Noise, the core messages and the Bitcoin-only extensions. This proposal keeps all of them unchanged: it adds no core message and no TLV field to a core message, and it uses ids only in the range the specification sets aside for non-production experiments.

The SRI libraries are codecs, not a registry. They parse and emit frames by `extension_type` and do not consult an allocation list at runtime, so a Bitcoin Cash deployment can carry these ids through SRI-based code without forking the crates. What the deployment must do is configuration: grant the ids on Bitcoin Cash endpoints, refuse them elsewhere, and answer `0x0001`. The specification rule for an unknown extension is to discard it, which is why [Use of Mandatory Replies to Extension Requests](#use-of-mandatory-replies-to-extension-requests) requires an answer instead of a silent drop.

### The deviation

Section 3.4 says ids in the experimental range must not be in production equipment. This proposal restates that rule for Bitcoin Cash, which the upstream project leaves to a fork for another chain ([sv2-spec PR #250](https://github.com/stratum-mining/sv2-spec/pull/250#issuecomment-6637767636)). The core project declined a non-Bitcoin extension, its specification stays Bitcoin-only, and the namespace is what remains. The deviation is bounded: the ids are chain-bound, enabled only through `0x0001`, refused when the chain is unknown, and replaced by aliases if an allocation ever arrives ([Handshake Rules](README.md#handshake-rules) rule 7).

## Use of Mandatory Replies to Extension Requests

[Core Stratum V2 section 3.4](https://github.com/stratum-mining/sv2-spec/blob/main/03-Protocol-Overview.md#34-protocol-extensions) has a receiver discard messages of an unknown `extension_type` that it would process itself. A Bitcoin Cash client asks for `0x4C54`, `0x5052` and `0x4D4D` with `RequestExtensions` right after `SetupConnection.Success`. If a server dropped that request, the client could only wait for a timeout, on every reconnect.

Requiring every Bitcoin Cash server to answer `0x0001` turns that wait into one round trip. The client wait of `clamp(2 * setup_rtt, 250 ms, 10 s)` scales with the measured setup round trip. Slow links such as Tor are not cut off early, and a silent server is still detected within 10 seconds.

## Use of a Required Extension by Default

If `0x4C54` code ran only above 65,535 transactions or 65,535-byte coinbases, implementations could run for months on small blocks without exercising it. A demand surge would then break declarations across a pool at once.

Three rules move that failure to the first connection. Serving Bitcoin Cash refuses peers that lack `0x4C54` when they connect. A Full-Template Job Declaration Server uses the `U32` message `0x02` for every missing-transactions request, so that path runs on every declared job. The conformance suite tests both sides of 65,535 transactions and of `floor(size_limit / min_tx_size)` transactions.

A client that can not get `0x4C54` fails over or stops with an error that names it. It does not mine in a degraded mode that fails later, when blocks grow.

Backward-compatible serving is the one way around that, and it is a transition, not a resting place. It exists so a running pool is not forced into a flag day, and it ends when the clients it serves negotiate `0x4C54`. A deployment that never intends to require the extension is not following this proposal; it is only postponing the connection failure the extension exists to surface.

## Use of One Extension for Large Templates and Large Coinbases

`0x4C54` groups ten messages, but no program implements all of them. A Template Provider implements `0x03`, `0x04`, `0x08` and `0x09`. A centralized Job Declaration pool implements `0x01` and `0x02`, and receives `0x05` and `0x06` with one small shared chunk accumulator. An Extended-Channel proxy adds `0x07`. Standard-Channel firmware implements none.

A custodial pool whose coinbases stay within 65,535 bytes sends no `0x07`, `0x08` or `0x0A` frames, and can still validate a single pool payout output on Job Declaration. Keeping large templates and large coinbases in one extension means that a peer which negotiates `0x4C54` supports both. [A Separate Extension for Large Coinbases](alternatives.md#a-separate-extension-for-large-coinbases) covers the split alternative.

## Use of Delta Pushes with Merkle Path Verification

In Push Mode, a Template Provider sends each new template as a bitmap of kept transactions plus the added transactions. Steady-state Template Distribution traffic is then the new mempool transactions plus `ceil(N / 8)` bitmap bytes per refresh.

The client rebuilds the transaction set, sorts it in CTOR order and checks the merkle path against `NewTemplate.merkle_path` before it uses the template as the next base. CTOR makes the order a function of the set, so equal sets give equal merkle paths. A mismatch closes the connection, and the next push is a Full Push. The client therefore does not mine on a set that differs from the one the Template Provider holds.

## Use of Empty-Template-First Tip Changes

On a new tip, assembling and CTOR-sorting a full block from a large mempool takes measurable time. Sending a template with only the coinbase first lets hardware move to the new tip while the full template is built, which reduces stale work. Pushing on node events instead of polling removes the polling interval from the same path.

Measured on regtest with this order, Knuth sends `SetNewPrevHash` 1.7 to 6.2 ms after connecting a block with 5,000 transactions left in the mempool (87 to 115 ms before the change). With 20,000 left, it takes 7.6 to 13.9 ms (421 to 453 ms before). Both are medians of three blocks ([`k-nuth/kth#1184`](https://github.com/k-nuth/kth/pull/1184), under review).

Tip changes come ten times as often with one-minute blocks. [CHIP-2025-03 Faster Blocks](https://gitlab.com/0353F40E/fablous) ([discussion](https://bitcoincashresearch.org/t/chip-2025-03-faster-blocks-for-bitcoin-cash/1513)) is accepted and sets them on mainnet from 2027-05-15; chipnet has run them since 2026-11-15.

## Use of Node API Setups

A node team does not have to ship Stratum V2 for its node to be used with Stratum V2 pools. A pool or Job Declaration Client can read `getblocktemplate`, gRPC or Cap'n Proto itself, or a bridge can turn that API into Template Distribution.

The cost is latency and bandwidth. JSON-RPC sends every transaction in hex, more than twice the block size, and needs polling or long polling. gRPC and Cap'n Proto are binary and can stream. A bridge adds a hop. A Native Template Provider removes the bridge and pushes work on node events, and an Integrated Stratum V2 Full Node removes the Template Distribution hop.

The Node API rules keep reply caps on this route from silently capping large templates. Common library defaults, such as a 4 MiB gRPC receive limit, are far below a 32 MB template.

## Choice of Coinbase-Only Job Declaration as the Default

Under ABLA, uploading a 32 MB template over Job Declaration, or larger ones as `size_limit` grows, and fetching transaction data on every block, costs time and bandwidth. When the payout rules of the pool already remove the gain from withholding, that transfer buys nothing, because the full node of the declarator already holds and validates the block.

In Coinbase-Only mode, a miner builds blocks of any size ABLA allows and proves its coinbase in `O(log N)` space: at most 32 sibling hashes, or 1,024 bytes, for up to 2^32 transactions. That makes custom transaction selection practical over residential links, slow relays, Tor and I2P. It also pairs with merkle-path-only Template Providers, which send no transaction data.

Full-Template stays for the cases in which the pool needs to see transactions ([Mode Selection](README.md#mode-selection)). The withholding trade-off is in [Block Withholding Under Coinbase-Only Job Declaration](risk-assessment.md#block-withholding-under-coinbase-only-job-declaration).

## Use of a Separate Payout Extension (0x5052)

The proposed upstream payout extension `0x0003` ([sv2-spec PR #203](https://github.com/stratum-mining/sv2-spec/pull/203), open) pays the miners of the pool accounting window in the coinbase and routes the remainder, including every miner it does not represent, to an operator-controlled `pool_payout`. It is non-custodial for the represented miners and custodial for the rest. A pool that pays every payee in the coinbase differs on every row below.

| Property | Upstream `0x0003` (sv2-spec PR #203) | Bitcoin Cash non-custodial pool (`0x5052`, P2Poolv2 today) |
|---|---|---|
| Custody model | Remainder goes to the operator-controlled `pool_payout` | No operator custody; every payee paid in the coinbase |
| Output order | `pool_payout`, payouts, fixed outputs, client outputs | Output 0 = `CTMM` commitment, PPLNS outputs, padding, share commitment last |
| Weight arithmetic | 64-bit weights (at most about 1.84 x 10^19) | 128-bit window work |
| Computation and round trip | Client computes from pushed weights, with no round trip on job declaration | Pool computes per job token, one request each |
| Share commitment | None | Per-miner, per-share `OP_RETURN` binding `coinbase_prefix` and the share header |
| Update cadence | Periodic weight tables | Every share (about 10 seconds on BitcoinCash-p2poolv2), changing the anchor and the split |
| Overflow | Fixed payee scripts and scalar weights only | The tree root script embeds the `base_unit` sum `V` and the output hash `H`, which static weights can not express |

Adopting `0x0003` in P2Poolv2 would need four incompatible share-chain rule changes: an operator-controlled `pool_payout` output, reordered outputs, 64-bit weights, and no `coinbase_prefix` commitment. It still could not express the root of the covenant payout tree. `0x5052` instead returns the outputs that the pool computes for each job token, byte for byte, and lets a second node recompute them.

The rows above describe BitcoinCash-p2poolv2, the first implementation. A pool run by one operator differs on the share commitment, the weight width and the update cadence, and agrees on custody, output order and the tree. That difference is in the implementation, not in the extension.

The trade is structural. `0x0003` exists to keep job declaration free of a request-response step, and it pays for that with a formula that both sides must implement identically, including dust, integer rounding and the residual. `0x5052` sends the finished bytes and needs no formula, at the cost of one request per token and the staleness rules that follow from it. A successor extension could push an output set with a distribution identifier, which would remove the round trip without giving up the exact bytes.

### Who the extension is for

A miner on a pool that it does not run can not see the payout split until it checks it. A miner on its own node needs nothing: the node computes the outputs, and the share chain or the payout rule already binds them. The objection to PR #249, that a P2Pool miner validates its own node, is therefore correct, and it is why this proposal does not claim to improve the self-run case. It says nothing about the remote case, which is the case the extension serves.

The beneficiary is any miner on a direct-payout pool that it does not operate. That pool may be run by one operator or by a share chain. Custody, not topology, decides whether the extension applies.

### What the second node can check

`0x5052 0x04` is only as strong as the node that answers it.

| Pool | Who can recompute the outputs | What the miner gains |
|---|---|---|
| P2Pool, miner runs its own node | the miner | nothing; the share chain already binds the split |
| P2Pool, remote node | any other P2Pool node | a check by a node the operator does not control |
| One operator, payout rule and token format published | any independent node that runs the same rule | a check without trusting that operator |
| One operator, rule private | only that operator | the messages exist, the trust does not change |

The last row is the limit, and it is worth stating. The extension standardizes the question and the answer, not the rule behind them. A pool that wants the check to mean something publishes its payout rule and token format, so that an independent node can recompute; a pool that keeps them private has a second machine, not a second opinion. P2Poolv2 needs no such step: its payout rule is the share-chain protocol, so any P2Pool node can recompute the outputs, as in the first two rows.

## Use of the Covenant Payout Tree

A coinbase holds a limited number of outputs ([Motivation](README.md#motivation)), and a token share caps its coinbase at `T = 3,072` bytes so that a single-input claim can hash it in VM script. Pools with more payees need another way to pay them.

The covenant payout tree adds one 44-byte P2SH32 output to the coinbase and pays up to 250,000 tree payees in two levels of 500-output transactions. Its transactions need no signatures, and their txids are known when the block is found. Any node can broadcast them after maturity, and no operator holds the funds. A non-custodial pool whose payee set does not fit in the coinbase budget must use the tree: it must not drop a payee or leave one in custody.

The template in [`covenant/tree_node.cashasm`](covenant/tree_node.cashasm) fixes the redeem script byte for byte across pools. A pool fills the parameters, matches [`covenant/vectors.json`](covenant/vectors.json) and passes the conformance row; it does not write a covenant script of its own, so two implementations cannot diverge into an unspendable root or a bypass. CashScript, Rust and other sources are prototypes or references, not the norm.

Paying the smallest payees in the coinbase first keeps them out of the tree, where fees and dust limits would cost them the largest share of their payout. The largest payees, for whom a tree fee is a small fraction, go into the tree.

## Choice of Rational Fee Variants

The covenant payout tree commits to three fee rates in `base_unit` per 1,000 bytes, instead of a fixed integer number of satoshis per byte. Bitcoin Cash nodes already account relay fees per kilobyte. A later version of the payout rule (on a share chain, a later share version) can therefore lower the variants below 1 satoshi per byte (such as 100, 10 or 1 sat/kB) as relay policy and dust limits fall, and to fractional-satoshi rates if a future upgrade adds them.

Paying as many payees as possible in the coinbase, with no fee and no dust floor, protects small miners. Keeping tree fees rational and upgradeable protects tree payees. Together they keep a high per-byte fee floor from trapping either group if the value of BCH rises.

## Use of Verifiable Merge-Mining Disclosure

A covenant can merge-mine CashTokens through an `OP_RETURN` commitment in coinbase output 0. Without disclosure, a miner hashing on such a job has to trust that the root commits to its leaves and its agreed fee splits.

`JobLeaves` discloses the leaves and their branches before hashing, and `WinProof` delivers the proof a winner needs to claim its tokens. Because a valid leaf set folds into the root in output 0, an operator can not add hidden leaves or skim payouts without the miner seeing it. Standard-Channel devices do not receive the coinbase, so the audit logs give their owners the same record.

Coinbase-Only jobs carry no `DeclareMiningJob.excess_data`, so they can not disclose leaves, and they do not merge-mine.

## Use of Dynamic Consensus Bounds

Bitcoin Cash parameters change through network upgrades. ABLA ([CHIP-2023-04](https://gitlab.com/0353F40E/ebaa)) changes `size_limit` with demand. Faster Blocks ([CHIP-2025-03](https://gitlab.com/0353F40E/fablous)) changes the per-block size limit, the future-time limit and coinbase maturity at one activation. A future upgrade could also raise `max_tx_size` (for example to 4 MB or 8 MB), set a separate coinbase limit, or add finer monetary units. Wire limits tied to the constants of one era would turn each such upgrade into a Stratum V2 upgrade. Taking every bound from the active consensus parameters, through `TemplateLimits` or the Node API, lets the same messages work before and after.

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
