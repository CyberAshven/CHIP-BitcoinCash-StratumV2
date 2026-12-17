# Stakeholders

This document lists the groups of software that [CHIP-2026-12 Stratum V2 for Bitcoin Cash](README.md) affects and what each group implements. The projects named are examples only. Terms are defined in [Terms](README.md#terms).

<details>

<summary><strong>Table of Contents</strong></summary>

- [Full Nodes](#full-nodes)
- [Pools and Stratum Servers](#pools-and-stratum-servers)
- [Miners and Proxies](#miners-and-proxies)
- [Firmware](#firmware)

</details>

## Full Nodes

Examples: Knuth, Bitcoin Cash Node, Flowee, bchd and node-API bridges.

A node team does not have to build Stratum V2 into its node: a pool or Job Declaration Client can read work over the Node API, with or without a bridge ([Roles and Node Setups](README.md#roles-and-node-setups)). A node that supplies templates reports an accurate `size_limit` and supplies templates with no witness data, in CTOR order, refreshed after each tip change ([Full Node Requirements](README.md#full-node-requirements)). A Native Template Provider or bridge uses the same `0x0001` and `0x4C54` framing as any other Template Provider, and a merkle-path-only Template Provider serves Coinbase-Only clients at any block size.

## Pools and Stratum Servers

Examples: centralized Bitcoin Cash pools, multi-coin SHA256 pools, Stratum V2 pool servers such as cashstratum, and decentralized pools such as P2Pool.

A custodial pool implements core Stratum V2 with `0x0001`, and `0x4C54` where it serves Template Distribution or Job Declaration or sends coinbases of more than 65,535 bytes; it does not need `0x5052`. A pool that pays its miners in the coinbase, whether one operator or a share chain runs it, also implements Requested Payout Outputs (`0x5052`) when it serves Job Declaration, and the covenant payout tree when its payees do not fit in the coinbase ([Requested Payout Outputs](README.md#requested-payout-outputs-0x5052)). A pool that merge-mines CashTokens implements CashTokens Merge-Mining Disclosure (`0x4D4D`). Multi-coin SHA256 pools share Rust, C and C++ Stratum V2 codecs with Bitcoin and add the Bitcoin Cash extensions as additive handlers, without forking core parsers.

## Miners and Proxies

Examples: miners who run their own nodes with a Job Declaration Client such as Knuth or Pickaxe, and farms with Stratum V1 hardware behind a Translator Proxy.

Miners who run their own nodes use Coinbase-Only Job Declaration by default, and Full-Template where a pool requires it ([Mode Selection](README.md#mode-selection)). Without one shared specification, each pool and Template Provider would need its own framing workarounds or JSON-RPC sidecars, or would fail on templates of more than 16,777,215 bytes or 65,535 transactions. Farms with Stratum V1 hardware reach Bitcoin Cash Stratum V2 pools through a Translator Proxy, which follows the Bitcoin Cash rules for merkle depth and large coinbases ([Stratum V1 Translator Proxies](README.md#stratum-v1-translator-proxies)).

## Firmware

Examples: NerdQAxe, Mujina, Braiins, Canaan, DCENT_OS and other commercial firmware.

Standard-Channel firmware needs no Bitcoin Cash extension ([Choice of Minimal Firmware Requirements](rationale.md#choice-of-minimal-firmware-requirements)). Firmware maintainers are stakeholders so that firmware avoids Bitcoin-only assumptions, such as a fixed 10-minute block interval, rejecting Bitcoin Cash network parameters, or buffering that can not keep up with the one-minute blocks that Faster Blocks ([CHIP-2025-03](https://gitlab.com/0353F40E/fablous)) brings to mainnet on 2027-05-15. Firmware also handles `0x0001` when it requests optional features, and can support `0x0002` and `0x4D4D`. Stratum V1 firmware is outside the wire scope of this proposal. It reaches Stratum V2 pools through a Translator Proxy and receives the whole coinbase in every `mining.notify`, so its line-length limit matters on direct-payout pools.
