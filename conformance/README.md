# Bitcoin Cash Stratum V2 Conformance Suite and Boundary Matrix

This directory provides normative conformance test cases, binary wire vectors (`test-vectors.json`), and a standalone Python 3 verification script (`verify_vectors.py`) for [CHIP-2026-12 Stratum V2 for Bitcoin Cash](../README.md). Terms are defined in [Terms](../README.md#terms).

## Quick Verification

```sh
python3 conformance/verify_vectors.py
python3 covenant/verify_vectors.py
```

To regenerate `test-vectors.json` deterministically from `verify_vectors.py`:

```sh
python3 conformance/verify_vectors.py --generate
```

Every run verifies:

1. Wire-level encode/decode round-trips against `test-vectors.json` across `0x0001`, `0x4C54` (`0x01`..`0x0A`), `0x5052` (`0x00`..`0x07`), and `0x4D4D` (`0x00`, `0x01`), including `CTMD` v2 leaf-to-`output0` root folding and structural `AuxProof` v2 verification.
2. Channel-bit header encoding (`0x4C54` vs `0xCC54`, `0xCD4D`).
3. `0x04 RequestTransactionData.Kept` bitmap lengths, least-significant-bit-first indexing, zeroed trailing bits, and invalid bitmap rejection.
4. +/-1 boundary assertions for txid paging, ABLA transaction counts, `U24` frame caps, `TemplateLimits` bounds, empty-chunk / chunk-count DoS caps, and multi-chunk coinbases exceeding 16 MiB.
5. Pure ASCII punctuation compliance across all Markdown documents in the repository.

The covenant verifier rebuilds every vector in [`covenant/vectors.json`](../covenant/vectors.json) from the normative [node redeem script template](../covenant/tree_node.cashasm), including script bytes, P2SH32 hash, locking and unlocking scripts, output commitment chains, transaction hex and txid, root fee and rounding formulas, and the rejected spends.

---

## Mandatory Implementation Test Matrix

Any implementation claiming compliance with CHIP-2026-12 must pass every row applicable to its role in an automated integration suite before claiming readiness.

### 1. Extensions Negotiation (`0x0001`) and Fail-Fast Handshake

| Test ID | Scenario | Expected Behaviour |
|---|---|---|
| `NEG-01` | Client sends `RequestExtensions` (`0x0001`, `0x00`) right after `SetupConnection.Success` | Server replies immediately (within the client wait of the CHIP [Handshake Rules](../README.md#handshake-rules)) with `RequestExtensions.Success` or `.Error`; must not discard silently |
| `NEG-02` | Client sends `RequestExtensions` prior to `SetupConnection.Success` | Server closes the connection |
| `NEG-03` | Serving Bitcoin Cash: client omits `0x4C54` on Template Distribution or Full-Template Job Declaration, or sends `CoinbaseOutputConstraints` / `AllocateMiningJobToken` without `0x4C54` | Server sends `RequestExtensions.Error` with `required_extensions = [0x4C54]` and refuses templates or tokens for that connection; a later request on the same connection does not restore service |
| `NEG-04` | Backward Compatibility: server configured to allow non-`0x4C54` clients below 65,535 transactions / 16 MiB / 65,535 B coinbase | Server replies `RequestExtensions.Error` with empty `required_extensions`, continues serving core-only on that connection, and emits explicit connect-time warning |
| `NEG-05` | Client or server sends any `0x4C54`, `0x5052`, or `0x4D4D` frame without prior grant in `RequestExtensions.Success` | Peer closes the connection |
| `NEG-06` | Multi-coin server receives `RequestExtensions` for `0x4C54`, `0x5052` or `0x4D4D` on an endpoint that serves another chain | Server does not grant them and lists them in `unsupported_extensions` |
| `NEG-07` | After core allocation: client requests both the allocated id and the id of this proposal for one extension | Server grants at most one id of the pair, the allocated id when supported; frames under the other id close the connection |
| `NEG-08` | Client requests `0x4C54`, `0x5052` or `0x4D4D` on a connection whose chain the server cannot establish, or a server grants them on such a connection | Server does not grant them and lists them in `unsupported_extensions`; the client must not treat the ids as Bitcoin Cash scoped on that connection |

### 2. Job Declaration Large Templates (`0x4C54` `0x01`, `0x02`)

| Test ID | Scenario | Expected Behaviour |
|---|---|---|
| `JD-01` | Declare exactly `65,535` non-coinbase transactions | Zero `0x01` pages emitted; core `DeclareMiningJob.wtxid_list` carries `65,535` txids |
| `JD-02` | Declare `65,536` non-coinbase transactions (`+1` boundary) | One `0x01` page (`65,535` txids) precedes `DeclareMiningJob` (`1` txid) with same `request_id` |
| `JD-03` | Declare `70,000` non-coinbase transactions (`> 65,535`) | `0x01` page(s) + core message reassemble to `70,000` txids in CTOR order; missing-transaction positions `65,535`..`69,999` requested via `0x02` (`U32`) |
| `JD-04` | Exercise `0x02` (`U32` positions) when requested count `< 65,536` on Bitcoin Cash server | Server emits `0x02`; client answers with `ProvideMissingTransactions.Success` |
| `JD-05` | Declare exactly `floor(size_limit / 65)` transactions (`492,307` at `size_limit = 32,000,000`; `984,615` at `size_limit = 64,000,000`) | Declaration accepted within the ABLA bound |
| `JD-06` | Declare `floor(size_limit / 65) + 1` transactions (`+1` boundary) | Server rejects declaration and closes the connection |
| `JD-07` | Requested transactions exceed one `U24` frame (`16,777,215` B payload, `+1` boundary) | Client sends longest non-empty prefix that fits one frame in core `ProvideMissingTransactions.Success`; server verifies txids and sends next `0x02` batch for remainder |
| `JD-08` | Single transaction at `max_tx_size` (e.g. `1,000,000` B today, or `4,000,000` / `8,000,000` B when upgraded) vs `max_tx_size + 1` | A transaction of `max_tx_size` bytes accepted; `max_tx_size + 1` rejected |
| `JD-09` | `0x01` page sent after `DeclareMiningJob` for same `request_id`, empty `0x01`/`0x02` batch, `0x01` pages exceeding per-request cap (`max(16, ceil(floor(size_limit / min_tx_size) / 65535) + 1)`), or 9th concurrent pending `request_id` | Server closes the connection |

### 3. Template Distribution Push and Delta (`0x4C54` `0x03`, `0x04`)

| Test ID | Scenario | Expected Behaviour |
|---|---|---|
| `TD-01` | Template > 32 MB ABLA floor (e.g. `33 MB` across `> 65,535` transactions), plus empty `0x03` page rejection test | Template Provider pushes multiple non-empty `0x03` pages followed by core `RequestTransactionData.Success` (`<= 16,777,215` B each); client closes the connection on any empty `0x03` page |
| `TD-02` | `0x04 Kept` bitmap boundary lengths for `base_count` in `{0, 1, 8, 9, 16, 17}` | Bitmaps of `ceil(base_count / 8)` bytes accepted; least-significant-bit-first bit order selects the kept transactions |
| `TD-03` | `0x04 Kept` invalid length or non-zero unused high bits in last byte | Client closes the connection |
| `TD-04` | Delta template reorders kept + added transactions into CTOR order | Reconstructed coinbase merkle path matches `NewTemplate.merkle_path`; deliberately altered list mismatches and closes the connection |
| `TD-05` | New `NewTemplate` emitted before the `RequestTransactionData.Success` of the prior template arrives (backpressure / tip change abort) | Client drops partial transaction list and clears `base_template_id`; next push must be a Full Push (`0x04` delta before Full Push closes the connection) |
| `TD-06` | `0x09` `TemplateLimits` emitted after `NewTemplate` and before `0x03`/`0x04`; template with `block_size_limit` below the consensus maxima (e.g. `200,000` bytes) vs equal to and above them; zero limit, `max_tx_size > block_size_limit`, `max_coinbase_size > block_size_limit`, `min_tx_size > max_tx_size` or `min_tx_size > max_coinbase_size`, mismatched `template_id`, or `0x09` sent after `0x03`/`0x04` | Valid 36-byte `0x09` updates the active bounds of the client; the Template Provider sends both maxima capped at `block_size_limit`; any out-of-range field, mismatched `template_id`, or late `0x09` after push starts closes the connection |

### 4. Large Coinbase Chunking (`0x4C54` `0x05`/`0x06`/`0x07`/`0x08`/`0x0A`, `0x5052` `0x07`)

| Test ID | Scenario | Expected Behaviour |
|---|---|---|
| `CB-01` | Coinbase outputs/suffix/tx `<= 65,535` B (`65,535` B exact) | Zero chunk frames (`0x05`, `0x06`, `0x07`, `0x08`, `0x0A`, `0x5052 0x07`) emitted; core fields carry full bytes |
| `CB-02` | Coinbase outputs/suffix `= 65,536` B (`+1` boundary) | One prefix chunk frame emitted + core message completes payload; concatenated buffer matches original byte for byte |
| `CB-03` | Coinbase at active `max_coinbase_size` (e.g. `1,000,000` B) vs `max_coinbase_size + 1` | A coinbase of `max_coinbase_size` bytes accepted; `max_coinbase_size + 1` rejected |
| `CB-04` | Synthetic upgrade test: `max_coinbase_size = 32,000,000` B with `17,000,000` B (`> 16 MiB`) coinbase | Splits into two `B0_16M` prefix chunks + core tail, showing no 16 MiB coinbase ceiling |
| `CB-05` | `0x4C54` `0x06` (`0xCC54`) / `0x07` (`0xCC54`) frame channel-bit check | Wire header has bit `0x8000` set (`0xCC54`); missing channel bit closes the connection or misroutes check fails |
| `CB-06` | `0x5052` request when outputs `> 65,535` B without `0x4C54` negotiated | Server returns `RequestPayoutOutputs.Error` with `payout-outputs-too-large` (no `0x5052 0x07` sent) |
| `CB-07` | `0x5052` request when outputs `> 65,535` B with `0x4C54` negotiated | Server emits `0x5052 0x07` chunk(s) then `0x5052 0x01` (`RequestPayoutOutputs.Success`) matching byte for byte |
| `CB-08` | `0x08` `SubmitSolution.CoinbaseTx` (`65,535` B -> 0 chunks; `65,536` B -> 1 chunk; `max_coinbase_size` accepted; `max_coinbase_size + 1` closes the connection; >16 MiB multi-chunk reassembly) | Template Provider reassembles `0x08` chunks + `SubmitSolution.coinbase_tx` byte for byte and rejects oversized or >4 pending `template_id` buffers |
| `CB-09` | `0x0A` `AllocateMiningJobToken.CoinbaseOutputs` (`65,535` B -> 0 chunks; `65,536` B -> 1 chunk; allowed on Full-Template and Coinbase-Only Job Declaration with `0x4C54`) | Client reassembles `0x0A` chunks + `AllocateMiningJobToken.Success.coinbase_tx_outputs`; closes the connection on overflow or >8 open `request_id` buffers |
| `CB-10` | Zero-length chunk on `0x05`, `0x06`, `0x07`, `0x08`, `0x0A`, or `0x5052` `0x07`; per-request chunk count at the cap `max(16, ceil(max_coinbase_size / 65535) + 1)` vs `+1` | A sequence at the chunk-count cap accepted; any zero-length chunk or `cap + 1` chunk flood closes the connection |
| `CB-11` | Sender chunk sizes for coinbases of `65,536` B, `1,000,000` B and `17,000,000` B | Every chunk except the last carries at least `65,535` B, and the chunk count stays within the CB-10 cap |

### 5. Base Bitcoin Cash Rules, `0x5052`, and `0x4D4D`

| Test ID | Scenario | Expected Behaviour |
|---|---|---|
| `BCH-01` | Declared coinbase includes BIP141 witness commitment (`6a 24 aa 21 a9 ed ...`) | Rejected by Bitcoin Cash server / validator |
| `BCH-02` | `ntime` rolled below `Median Time Past + 1` or above the active `future_time_limit`, tested at `node_time + 7200` before Faster Blocks activates and at `node_time + 720` after it (`+/-1` second each) | Share rejected past the bound, accepted at it |
| `BCH-03` | Full `U24` (`16,777,215` B) payload acceptance on `0x4C54` connection and `merkle_path` depth `>= 32` | Full `U24` frames and 32-branch `merkle_path` accepted without private cap disconnects |
| `BCH-04` | `STR0_255` field (`operator_name`, `node_subversion`, an error code) holding byte `0x20` or `0x7E`, and holding `0x1F` or `0x7F` | Bytes `0x20` to `0x7E` accepted; any other byte is a protocol error |
| `BCH-05` | Covenant payout tree unroll broadcast at `coinbase_maturity - 1` and at `coinbase_maturity` (`100` blocks before Faster Blocks activates; `60,000` ticks, `1,000` blocks, after it) | Not broadcast before maturity; broadcast at it |
| `P2-01` | `VerifyPayoutOutputs` against second node with `0x5052` (`EXACT_OUTPUTS`) | Byte-for-byte identical outputs and `coinbase_prefix`; anchor >100 deep returns `unknown-anchor`; >4/s returns `verify-rate-limited` |
| `P2-02` | Payee set at the coinbase budget `P` vs one byte over `P`, on a share without tokens and on a token share with `C = 3,072` bytes, and a payee set at `P + 44` | Every payee in the coinbase with no tree output when the set fits in `P`; overflow moves the largest payees to the tree with a 44-byte P2SH32 root, no payee dropped, split or left in custody; when every payee fits in `P + 44` the tree output is omitted |
| `P2-03` | Node covenant template against [`covenant/tree_node.cashasm`](../covenant/tree_node.cashasm) and [`covenant/vectors.json`](../covenant/vectors.json) (`python3 covenant/verify_vectors.py`) | Every vector reproduces the exact redeem script, P2SH32 script hash, locking output, unlocking script and transaction bytes; the root accepts all three fee-rate variants and rejects altered outputs, moved satoshis, extra outputs, tokens, wrong version, lock time, sequence, filler or value |
| `P3-01` | `0x4D4D` (`0xCD4D`) `JobLeaves` and `WinProof` + `DeclareMiningJob.excess_data` `CTMD` | Decoded leaves fold to `output0` root; tampered leaf or aux branch rejected |

### 6. Coinbase-Only Job Declaration Mode (Default)

| Test ID | Scenario | Expected Behaviour |
|---|---|---|
| `CO-01` | Pool with Coinbase-Only disabled receives `SetupConnection` with `DECLARE_TX_DATA` clear | Server replies `SetupConnection.Error` with `error_code = "unsupported-feature-flags"` and `flags = 0x00000001` (`DECLARE_TX_DATA`), then closes the connection; the client retries in Full-Template mode on a new connection and sends no second `SetupConnection` on the refused one |
| `CO-02` | Coinbase-Only connection (`DECLARE_TX_DATA` clear) sends `0x4C54` `0x01`, `0x02`, or `0x05` (even when `0x4C54` was granted for `0x0A`/`0x5052 0x07`) | Server closes the connection |
| `CO-03` | Coinbase-Only `SetCustomMiningJob` installs private template with `merkle_path` depth `32` and `0x4C54` `0x06` (`0xCC54`) outputs `> 65,535` B without `DeclareMiningJob` | Job installed (`SetCustomMiningJob.Success`) |
| `CO-04` | Coinbase-Only `SetCustomMiningJob` carries a non-empty `CTMM` root in coinbase output 0 | Job rejected (`SetCustomMiningJob.Error`; merge-mining forbidden without `DeclareMiningJob.excess_data` `CTMD` v2) |
| `CO-05` | Client sends `PushSolution` on a Coinbase-Only Job Declaration connection | Server ignores `PushSolution` silently without closing the connection or broadcasting an incomplete block |

### 7. Translator Proxies (CHIP [Stratum V1 Translator Proxies](../README.md#stratum-v1-translator-proxies))

| Test ID | Scenario | Expected Behaviour |
|---|---|---|
| `TR-01` | Upstream `NewExtendedMiningJob` with `merkle_path` depth `32` | `mining.notify` carries all `32` `merkle_branch` entries; a Stratum V1 share on that job gives the same merkle root the pool computes from `SubmitSharesExtended` |
| `TR-02` | Upstream coinbase suffix of `65,535` B (zero `0x07` chunks) and of `65,536` B (one `0x07` chunk plus the core suffix) | `coinb2` decodes byte for byte to the reassembled suffix in both cases |
| `TR-03` | Upstream coinbase at active `max_coinbase_size` (`1,000,000` B today) with `32` merkle branches | The whole `mining.notify` line (just over `2,000,000` B) is sent without truncation |
| `TR-04` | Two Stratum V1 workers share one aggregated Extended Channel with `0x0002` granted | Each `SubmitSharesExtended` carries the name of the worker that found the share |
| `TR-05` | `future_job` followed by `SetNewPrevHash`, then a second job on the same tip | First `mining.notify` waits for `SetNewPrevHash` and sets `clean_jobs = true`; the same-tip job sets `clean_jobs = false`, and shares on the first job are still accepted |

### 8. Node API Template Sources (CHIP [Roles and Node Setups](../README.md#roles-and-node-setups))

| Test ID | Scenario | Expected Behaviour |
|---|---|---|
| `SRC-01` | Pool or Job Declaration Client reads a template larger than 16 MiB (a `32,000,000` B block at `size_limit = 32,000,000`) over JSON-RPC, gRPC, or Cap'n Proto | Reply accepted with no private size cap; the job has no witness commitment, CTOR order, and the full `merkle_path` depth the block needs |
| `SRC-02` | Node API reports `size_limit = 64,000,000` | Declared-transaction and coinbase bounds follow `64,000,000` (CHIP [Dynamic Consensus Bounds](../README.md#dynamic-consensus-bounds)), not a hardcoded `32,000,000` |
