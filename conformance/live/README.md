# Live TemplateLimits Check

These scripts run a real Template Provider ([Knuth](https://github.com/k-nuth/kth)) against a real client ([P2Pool](https://github.com/CyberAshven/BitcoinCash-p2poolv2)) and check that the `TemplateLimits` it sends are the limits it enforces. They cover the Template Provider side of `TemplateLimits` and `SubmitSolution.CoinbaseTx` in rows `TD-06`, `CB-03`, `CB-08` and `CB-10` of the [test matrix](../README.md#mandatory-implementation-test-matrix). Codec errors and invalid limits in those rows stay with the vectors and unit tests. They need Docker, so CI does not run them.

| File | Purpose |
|---|---|
| `template_limits_probe.py` | Direct Template Distribution client. Reads `TemplateLimits`, then sends `SubmitSolution.CoinbaseTx` sequences at each bound and one byte or one piece past it. Python 3 standard library only. |
| `regtest_seed.py` | Mines block 1 of an empty regtest chain, because a node at its genesis block serves no template. |
| `live_check.sh` | Starts the node, runs the probe, then runs P2Pool against the node and counts what each side accepted. |

## Probe Any Provider

The provider must accept plaintext connections at the address, which should be loopback:

```sh
python3 conformance/live/template_limits_probe.py --host 127.0.0.1 --port 8442
```

It exits with 0 when every bound holds. Use it only on a node you run.

## Regtest

About one minute. A CPU miner on P2Pool finds blocks, which P2Pool sends to the node through `SubmitSolution`:

```sh
KTH_BIN=/path/to/kth P2POOL_BIN=/path/to/p2poolv2 WORK=/path/to/scratch conformance/live/live_check.sh regtest
```

P2Pool must be built from its `alpha` branch at 817ee5e3 or later: older builds do not check `TemplateLimits`. The miner image is `docker/sv2-cpu-miner` of the P2Pool repository; name another with `MINER_IMAGE`.

## Chipnet

The block size limit of chipnet has a floor of 200,000 bytes and can grow above it from block to block (ABLA). It is far below the 1,000,000-byte consensus limit of a transaction, so this is where the cap on both maxima shows. On regtest both maxima are 1,000,000 bytes and only the enforcement is tested.

```sh
KTH_BIN=/path/to/kth P2POOL_BIN=/path/to/p2poolv2 WORK=/path/to/scratch \
    CHIPNET_DATA=/path/to/copy/of/chipnet DURATION=300 conformance/live/live_check.sh chipnet
```

- `CHIPNET_DATA` is a copy of a synced chipnet data directory of kth, about 8 GB. The node under test writes to it, so never name the directory of a node in use.
- Stop the node before you copy its directory. A copy taken while it runs is not consistent. Leave out `sv2-*.key`: those are the Noise keys of that node.
- The node connects to chipnet peers, so its templates follow the live tip. No miner runs: only the probe and the templates are checked.

Logs and configs of each run stay in a directory of their own under `WORK`. `live_check.sh stop` removes the containers of an interrupted run.
