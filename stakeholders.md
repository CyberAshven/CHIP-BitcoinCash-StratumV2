# Stakeholder Responses and Statements

The CHIP process expects the maintainers of a proposal to seek out the stakeholders it affects, ask for their review, and show that the ecosystem approves of the proposal before it is considered final. This document lists the stakeholder groups of [CHIP-2026-12 Stratum V2 for Bitcoin Cash](README.md), what each group implements, the projects contacted so far, and their position on this CHIP. Terms are defined in [Terms](README.md#terms).

No project has given a formal statement on this CHIP yet, so every row is Pending. The last column lists work done with the CHIP maintainer so far, which is not a statement on the CHIP.

<details>

<summary><strong>Table of Contents</strong></summary>

- [Full Nodes](#full-nodes)
- [Pools and Stratum Servers](#pools-and-stratum-servers)
- [Miners and Proxies](#miners-and-proxies)
- [Firmware](#firmware)
- [Statements](#statements)

</details>

## Full Nodes

Full nodes and Template Providers include Knuth, Bitcoin Cash Node, Flowee, bchd and node-API bridges. A node team does not have to build Stratum V2 into its node: a pool or Job Declaration Client can read work over the Node API, with or without a bridge ([Roles and Node Setups](README.md#roles-and-node-setups)). A node that supplies templates reports an accurate `size_limit` and supplies templates with no witness data, in CTOR order, refreshed after each tip change ([Full Node Requirements](README.md#full-node-requirements)). A Native Template Provider or bridge uses the same `0x0001` and `0x4C54` framing as any other Template Provider, and a merkle-path-only Template Provider serves Coinbase-Only clients at any block size.

| Name | Role | As of Version | Approve | Disapprove | Neutral | Pending | Work with the maintainer so far |
|---|---|---|---|---|---|---|---|
| [Knuth](https://github.com/k-nuth/kth) (`k-nuth/kth`, Fernando Pelliccioni) | Integrated Stratum V2 Full Node and Native Template Provider | 0.0.1 | | | | Pending | 49 pull requests from the maintainer merged, including the Stratum V2 Template Distribution baseline ([#804](https://github.com/k-nuth/kth/pull/804)); the rest of the Stratum V2 stack is under review (for example [#1184](https://github.com/k-nuth/kth/pull/1184)) |

## Pools and Stratum Servers

Centralized Bitcoin Cash pools implement core Stratum V2 with `0x0001` and `0x4C54`; they do not need `0x5052` or `0x4D4D`. Multi-coin SHA256 pools share Rust, C and C++ Stratum V2 codecs with Bitcoin and add the Bitcoin Cash extensions as additive handlers, without forking core parsers. Decentralized and token-mining pools, such as P2Pool, also implement Requested Payout Outputs (`0x5052`), the covenant payout tree and CashTokens Merge-Mining Disclosure (`0x4D4D`).

| Name | Role | As of Version | Approve | Disapprove | Neutral | Pending | Work with the maintainer so far |
|---|---|---|---|---|---|---|---|
| [cashstratum](https://github.com/cashstratum/cashstratum) | Stratum V2 pool server | 0.0.1 | | | | Pending | Merged [#5](https://github.com/cashstratum/cashstratum/pull/5) (per-block ASERT `nBits` steps) and [#6](https://github.com/cashstratum/cashstratum/pull/6) (answering `RequestExtensions` `0x0001` on Mining and Job Declaration servers). In [#7](https://github.com/cashstratum/cashstratum/issues/7) the maintainer called the write-up "a useful map of where BCH SV2 stands" and tested #6 end to end against the SRI Translator; both ship in the next cashstratum release |
| [RustStratum](https://github.com/RustStratum/ruststratum) | Pool and Stratum server | 0.0.1 | | | | Pending | Issue [#2](https://github.com/RustStratum/ruststratum/issues/2) open on Stratum V2 by default with Job Declaration and the Bitcoin Cash extensions; no reply yet |
| [Spiral Pool](https://github.com/SpiralPool/Spiral-Pool) | Pool | 0.0.1 | | | | Pending | Bitcoin Cash P2SH32 payout bug reported in [#22](https://github.com/SpiralPool/Spiral-Pool/issues/22); no reply yet |

## Miners and Proxies

Miners who run their own nodes, for example with the Knuth Job Declaration Client, Pickaxe or the SRI Job Declaration Client, use Coinbase-Only Job Declaration by default, and Full-Template where a pool requires it ([Mode Selection](README.md#mode-selection)). Without one shared specification, each pool and Template Provider would need its own framing workarounds or JSON-RPC sidecars, or would fail on templates of more than 16,777,215 bytes or 65,535 transactions. Farms with Stratum V1 hardware reach Bitcoin Cash Stratum V2 pools through a Translator Proxy, which follows the Bitcoin Cash rules for merkle depth and large coinbases ([Stratum V1 Translator Proxies](README.md#stratum-v1-translator-proxies)).

No project in this group has been contacted yet.

## Firmware

ASIC firmware projects include NerdQAxe, Mujina, Braiins, Canaan, DCENT_OS and other commercial firmware. Standard-Channel firmware needs no Bitcoin Cash extension ([Choice of Minimal Firmware Requirements](rationale.md#choice-of-minimal-firmware-requirements)). Firmware maintainers are stakeholders so that firmware avoids Bitcoin-only assumptions, such as a fixed 10-minute block interval, rejecting Bitcoin Cash network parameters, or poor buffering if a future upgrade made blocks faster. Firmware also handles `0x0001` when it requests optional features, and can support `0x0002` and `0x4D4D`. Stratum V1 firmware is outside the wire scope of this proposal. It reaches Stratum V2 pools through a Translator Proxy and receives the whole coinbase in every `mining.notify`, so its line-length limit matters on direct-payout pools.

| Name | Role | As of Version | Approve | Disapprove | Neutral | Pending | Work with the maintainer so far |
|---|---|---|---|---|---|---|---|
| [NerdQAxe NerdOS](https://github.com/shufps/nerd-os-rs) (`shufps/nerd-os-rs`) | ASIC firmware (Stratum V2) | 0.0.1 | | | | Pending | Merged [#134](https://github.com/shufps/nerd-os-rs/pull/134) (Stratum V2: receive large extended jobs in Noise chunks) and [#136](https://github.com/shufps/nerd-os-rs/pull/136) (Bitcoin Cash CashAddr payout verification) |
| [Mujina](https://github.com/256foundation/mujina) | ASIC firmware (Stratum V1) | 0.0.1 | | | | Pending | Pull request [#155](https://github.com/256foundation/mujina/pull/155) open (accept a notify carrying a 1 MB coinbase); no reply yet |
| [Canaan Avalon Nano 3s](https://github.com/Canaan-Creative/Avalon_Nano3s) | ASIC firmware | 0.0.1 | | | | Pending | Issue [#6](https://github.com/Canaan-Creative/Avalon_Nano3s/issues/6) and pull request [#5](https://github.com/Canaan-Creative/Avalon_Nano3s/pull/5): coinbases over 6,208 bytes do not reach the miner; open, no reply yet |
| [DCENT_OS](https://github.com/DCentralTech/DCENT_OS) | ASIC firmware (Stratum V2) | 0.0.1 | | | | Pending | Issue [#8](https://github.com/DCentralTech/DCENT_OS/issues/8): Stratum V2 payloads over 65,519 bytes arrive in several Noise messages; open, no reply yet |

## Statements

No stakeholder statements are recorded yet. Statements will be added here as stakeholders review this proposal.
