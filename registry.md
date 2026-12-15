# Extension Namespace Registry

This file records which chain uses which `extension_type` values, and which chain id identifies that chain. It records published claims. It does not grant permission, and it is not an allocation authority.

## Why the record exists

`extension_type` is 16 bits, and core Stratum V2 reserves `0x4000` to `0x7FFF` for experimental extensions. A number on its own cannot identify a meaning across chains, so the key is the pair `(chain_id, extension_type)` ([Extension Namespace](README.md#extension-namespace)). Two chains may use the same number as long as each one publishes what it means.

## Chain records

| Chain | `chain_id` | Record |
|---|---|---|
| Bitcoin Cash | hash of block `478,559` | Defined by [CHIP-2026-12](README.md); ids below |

Chains used as examples in the rationale, and not recorded here as claims: Bitcoin (block `0`), BSV (block `556,766`), eCash (block `661,648`), DigiByte (block `0`). Each may publish a row of its own.

## The key in practice

A Bitcoin Cash extension is identified by the pair, never by the number alone. The chain id of Bitcoin Cash is the hash of block `478,559`:

`000000000000000000651ef99cb9fcbe0dadde1d424bd9f15ff20136191a5eec`

| Chain | `chain_id` | `extension_type` | Meaning |
|---|---|---|---|
| Bitcoin Cash | `000000000000000000651ef99cb9fcbe0dadde1d424bd9f15ff20136191a5eec` | `0x4C54` | Large Templates and Large Coinbases |
| Bitcoin Cash | same | `0x5052` | Requested Payout Outputs |
| Bitcoin Cash | same | `0x4D4D` | CashTokens Merge-Mining Disclosure |
| Bitcoin | `000000000019d6689c085ae165831e934ff763ae46a2a6c172b3f1b60a8ce26f` | `0x4C54` | Not assigned |
| BSV | hash of block `556,766` | `0x4C54` | Whatever BSV assigns |
| eCash | `000000000000000004284c9d8b2c8ff731efeaec6be50729bdc9bd07f910757d` | `0x4C54` | Whatever eCash assigns |

A short form for logs and configuration: `bch:4c54`, `bch:5052`, `bch:4d4d`. Each one stands for the pair of the Bitcoin Cash chain id and the number.

The chain id does not travel in every frame. A frame carries only `extension_type`, and the endpoint supplies the chain. Message `0x01` of `0x4C54` starts with the bytes `54 4c 01` on every chain. On a Bitcoin Cash endpoint those bytes are `DeclareMiningJob.Transactions`; on another endpoint they are whatever that chain assigned, or an unknown extension that the peer discards.

## Aliases and short forms

- The canonical value is the full 32-byte hash, written as 64 hex characters. It is the only value the registry records, and the only value two implementations compare.
- An implementation may accept a local alias in configuration, such as `bch` or `bch-mainnet`. Aliases are convenience only: the implementation resolves the alias to the full hash and compares all 32 bytes.
- A prefix is enough for a log line, such as `bch:0000000000651ef9`. A prefix must never be used where the full value is required, and it must never be sent to a peer as an identity.
- Test networks and other forks use their own chain id, taken from their own first block. They do not inherit the mainnet value or its alias.

## Bitcoin Cash extension ids

| `extension_type` | Wire values | Name | Protocols | Section |
|---|---|---|---|---|
| `0x4C54` | `0x4C54`, `0xCC54` | Large Templates and Large Coinbases | Template Distribution, Job Declaration, Mining | [0x4C54](README.md#large-templates-and-large-coinbases-0x4c54) |
| `0x5052` | `0x5052` | Requested Payout Outputs | Job Declaration | [0x5052](README.md#requested-payout-outputs-0x5052) |
| `0x4D4D` | `0x4D4D`, `0xCD4D` | CashTokens Merge-Mining Disclosure | Mining | [0x4D4D](README.md#cashtokens-merge-mining-disclosure-0x4d4d) |

`0x0001` (Extensions Negotiation) and `0x0002` (Worker-Specific Hashrate Tracking) are core Stratum V2 extensions. They are not recorded here, and this proposal does not own them.

## Adding a record

1. Publish your specification, with the meaning of every id you use.
2. Choose `chain_id` as the hash of the first block that only your chain has, or the genesis hash if the chain never forked.
3. Open a pull request that adds one row to each table.
4. Do not ask for permission. A record states what your chain already published.

## Change rules

- A published id does not move. If a global allocation arrives, the allocated id becomes the primary and the published id stays valid as an alias ([Handshake Rules](README.md#handshake-rules) rule 7).
- A chain id never changes. A fork produces a new chain, and the new chain gets a new `chain_id` from its own first block.
- A record is corrected only to fix a mistake in the record, never to reassign a meaning.
