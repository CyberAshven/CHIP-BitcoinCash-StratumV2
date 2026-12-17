# Extension Namespace Registry

This file records which chain uses which `extension_type` values, and which chain id identifies that chain. It records published claims. It does not grant permission, and it is not an allocation authority.

## Why the record exists

`extension_type` is 16 bits, and core Stratum V2 reserves `0x4000` to `0x7FFF` for experimental extensions. A number on its own cannot identify a meaning across chains, so the key is the pair `(chain_id, extension_type)` ([Extension Namespace](README.md#extension-namespace)). Two chains may use the same number as long as each one publishes what it means.

## Chain records

| Chain | `chain_id` | Record |
|---|---|---|
| Bitcoin Cash | `000000000000000000651ef99cb9fcbe0dadde1d424bd9f15ff20136191a5eec` | Defined by [CHIP-2026-12](README.md); hash of block `478,559`; ids below |

Chains used as examples in the rationale, and not recorded here as claims: Bitcoin (block `0`), BSV (block `556,767`), eCash (block `661,648`), DigiByte (block `0`). Each may publish a row of its own.

## The key in practice

A Bitcoin Cash extension is identified by the pair, never by the number alone. The chain id of Bitcoin Cash is the hash of block `478,559`:

`000000000000000000651ef99cb9fcbe0dadde1d424bd9f15ff20136191a5eec`

| Chain | `chain_id` | `extension_type` | Meaning |
|---|---|---|---|
| Bitcoin Cash | `000000000000000000651ef99cb9fcbe0dadde1d424bd9f15ff20136191a5eec` | `0x4C54` | Large Templates and Large Coinbases |
| Bitcoin | `000000000019d6689c085ae165831e934ff763ae46a2a6c172b3f1b60a8ce26f` | `0x4C54` | Not assigned |
| BSV | hash of block `556,767` | `0x4C54` | Whatever BSV assigns |
| eCash | `000000000000000004284c9d8b2c8ff731efeaec6be50729bdc9bd07f910757d` | `0x4C54` | Whatever eCash assigns |

A short form for logs and configuration: `bch:4c54`, `bch:5052`, `bch:4d4d`. Each one stands for the pair of the Bitcoin Cash chain id and the number. The other two Bitcoin Cash ids share the same chain id and are listed under [Bitcoin Cash extension ids](#bitcoin-cash-extension-ids).

The chain id does not travel in every frame. A frame carries only `extension_type`, and the endpoint supplies the chain. Message `0x01` of `0x4C54` starts with the bytes `54 4c 01` on every chain. On a Bitcoin Cash endpoint those bytes are `DeclareMiningJob.Transactions`; on another endpoint they are whatever that chain assigned, or an unknown extension that the peer discards.

## Aliases and short forms

- The canonical value is the full 32-byte hash, written as 64 hex characters. It is the only value the registry records, and the only value two implementations compare.
- An implementation may accept a local alias in configuration, such as `bch` or `bch-mainnet`. Aliases are convenience only: the implementation resolves the alias to the full hash and compares all 32 bytes.
- A prefix is enough for a log line, such as `bch:0000000000651ef9`. A prefix must never be used where the full value is required, and it must never be sent to a peer as an identity.
- Test networks and other forks use their own chain id, taken from their own first block. They do not inherit the mainnet value or its alias.

## Testnets and resets

A test network derives its chain id the same way a main network does: the hash of the first block that only that chain has.

- Never a block height. Two chains have blocks at the same height, so a height identifies nothing.
- Never the fork point, or any block before it. The last shared block belongs to the parent chain, so its hash is the parent chain id. Using it gives two chains one id by construction.
- A testnet forked from Bitcoin Cash mainnet takes the hash of the first block it mines for itself, not the hash of the mainnet block it forked from.

A reset produces a new chain. The first block after the reset is a block only the new chain has, so the new chain has a new chain id. The previous id is retired with the chain it identified. It is not reassigned, and it is not an alias of the new one.

A chain with no block of its own has no chain identity. A regtest starts from a fixed genesis that every regtest shares, and a snapshot clone repeats its source up to the snapshot height. Such chains carry the same chain id by construction, and no id can separate them. An implementation must treat them as a local mode: the id check is disabled or set from local configuration, and the chain is never presented to a peer that expects a public chain id.

If two chains do carry the same chain id, the endpoint still decides which chain a connection serves ([Extension Namespace](README.md#extension-namespace) rule 4). A server that fronts several chains must bind them by endpoint and must not rely on the chain id alone to separate them.

A public testnet that expects third-party connections should have a row here, and the row should be marked retired after a reset. A private testnet needs no row.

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
- A chain id never changes. A fork produces a new chain, and the new chain gets a new `chain_id` from its own first block. A reset likewise produces a new chain, so the previous id retires with the chain it identified and is not reassigned.
- A record is corrected only to fix a mistake in the record, never to reassign a meaning.
