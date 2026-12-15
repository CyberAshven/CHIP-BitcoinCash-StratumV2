# Extension Namespace Registry

This file records which chain uses which `extension_type` values, and which chain id identifies that chain. It records published claims. It does not grant permission, and it is not an allocation authority.

## Why the record exists

`extension_type` is 16 bits, and core Stratum V2 reserves `0x4000` to `0x7FFF` for experimental extensions. A number on its own cannot identify a meaning across chains, so the key is the pair `(chain_id, extension_type)` ([Extension Namespace](README.md#extension-namespace)). Two chains may use the same number as long as each one publishes what it means.

## Chain records

| Chain | `chain_id` | Record |
|---|---|---|
| Bitcoin Cash | hash of block `478,559` | Defined by [CHIP-2026-12](README.md); ids below |

Chains used as examples in the rationale, and not recorded here as claims: Bitcoin (block `0`), BSV (block `556,766`), eCash (block `661,648`), DigiByte (block `0`). Each may publish a row of its own.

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
