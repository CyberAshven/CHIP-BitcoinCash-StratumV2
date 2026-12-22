#!/usr/bin/env bash
# Run Knuth and P2Pool against each other and check TemplateLimits on the wire.
#
#   live_check.sh regtest    a new chain: the probe, then P2Pool mines blocks through SubmitSolution
#   live_check.sh chipnet    a synced copy of a chipnet data directory: the probe, then P2Pool takes live templates
#   live_check.sh stop       remove the containers of an interrupted or kept run
#
# Read README.md in this directory first. Settings come from the environment:
#   KTH_BIN           the kth executable to test                               (required)
#   P2POOL_BIN        the p2poolv2 executable                                  (required)
#   WORK              directory for configs, logs and regtest data             (required)
#   CHIPNET_DATA      a COPY of a synced kth chipnet directory; kth writes to it   (chipnet only)
#   DURATION=45       seconds P2Pool runs after the probe
#   KTH_IMAGE, P2POOL_IMAGE, MINER_IMAGE    images with the libraries of each executable
set -euo pipefail

usage() { sed -n '2,16s/^# \{0,1\}//p' "$0"; exit 2; }
fail() { echo "FAIL $*"; failed=1; }
die() { echo "error: $*" >&2; exit 2; }

NODE=sv2-live-kth POOL=sv2-live-p2pool MINER=sv2-live-miner
stop_all() { docker rm -f "$MINER" "$POOL" >/dev/null 2>&1 || true
             docker stop -t 60 "$NODE" >/dev/null 2>&1 || true; docker rm "$NODE" >/dev/null 2>&1 || true; }

mode=${1:-}
case $mode in
    regtest) node_port=18444 rpc_port=18443
             address=bchreg:qqzldt8u5mafprrw6uljppyqg30uhl97ey890dqm34
             share=rp2pool:qqzldt8u5mafprrw6uljppyqg30uhl97eyee64x0zz ;;
    chipnet) node_port=48333 rpc_port=48332
             address=bchtest:qq7zv4hntp8rfx55eryvtwu2znhn8j33c5e32l2lfu ;;
    stop) stop_all; exit 0 ;;
    *) usage ;;
esac

here=$(cd "$(dirname "$0")" && pwd)
: "${KTH_BIN:?set KTH_BIN}" "${P2POOL_BIN:?set P2POOL_BIN}" "${WORK:?set WORK}"
KTH_IMAGE=${KTH_IMAGE:-ghcr.io/bitcoincash1/knuth-ci-deps:toolchain-gcc16}
P2POOL_IMAGE=${P2POOL_IMAGE:-ghcr.io/cyberashven/bitcoincash-p2poolv2:latest}
MINER_IMAGE=${MINER_IMAGE:-p2poolv2/sv2-cpu-miner:test}
DURATION=${DURATION:-45}
KTH_BIN=$(realpath -e "$KTH_BIN") P2POOL_BIN=$(realpath -e "$P2POOL_BIN")
for name in "$NODE" "$POOL" "$MINER"; do
    [ -z "$(docker ps -aq --filter "name=^$name$")" ] || die "container $name exists: run '$0 stop' first"
done

mkdir -p "$WORK"
run=$(mktemp -d "$(realpath "$WORK")/$mode-XXXXXX"); mkdir "$run/conf" "$run/kth" "$run/pool"
if [ "$mode" = chipnet ]; then
    data=$(realpath -e "${CHIPNET_DATA:?set CHIPNET_DATA}") outbound=8
    [ -d "$data/internal_db" ] || die "$data is not a kth data directory"
    mount=$data:/chain/chipnet
else
    # kth sets up a data directory only when it creates it, so only the parent exists.
    mkdir "$run/chain"; mount=$run/chain:/chain outbound=0
fi

cat > "$run/conf/kth.cfg" <<EOF
log.debug_file=/data/debug.log
log.error_file=/data/error.log
log.archive_directory=/data/log-archive
net.inbound_port=$node_port
net.outbound_connections=$outbound
net.hosts_file=/data/peers.dat
net.threads=2
db.directory=/chain/$mode
db.db_max_size=$([ "$mode" = regtest ] && echo 2000000000 || echo 600000000000)
db.db_mode=full
chain.cores=2
chain.priority=false
node.display=log
rpc.enabled=true
rpc.bind=127.0.0.1
rpc.port=$rpc_port
rpc.user=livecheck
rpc.password=livecheck
sv2.enabled=true
sv2.bind=127.0.0.1
sv2.port=8442
EOF

cat > "$run/conf/p2pool.toml" <<EOF
[network]
listen_address = "/ip4/127.0.0.1/tcp/6886"
dial_peers = []
max_pending_incoming = 10
max_pending_outgoing = 10
max_established_incoming = 10
max_established_outgoing = 10
max_established_per_peer = 2
max_workbase_per_second = 10
max_userworkbase_per_second = 10
max_miningshare_per_second = 100
max_inventory_per_second = 100
max_transaction_per_second = 100
max_requests_per_second = 100
dial_timeout_secs = 10

[store]
path = "/p2poolv2/store.db"
pplns_ttl_days = 7

[stratum]
chain = "bitcoin-cash"
bitcoin_cash_network = "$mode"
hostname = "127.0.0.1"
sv2_port = 3336
wait_for_chain_sync = false
start_difficulty = 1
minimum_difficulty = 1
bootstrap_address = "$address"
donation_address = "$address"
version_mask = "1fffe000"
zmqpubhashblock = "tcp://127.0.0.1:28332"
node_p2p_address = "127.0.0.1:$node_port"
template_source = "sv2"
template_provider_address = "127.0.0.1:8442"

[bitcoinrpc]
url = "http://127.0.0.1:$rpc_port"
username = "livecheck"
password = "livecheck"

[logging]
file = "/p2poolv2/p2pool.log"
console = true
level = "info"
stats_dir = "/p2poolv2/stats"

[api]
hostname = "127.0.0.1"
port = 46884
EOF

failed=0
trap stop_all EXIT
as_me=(--user "$(id -u):$(id -g)" --cpu-shares 512)
python_client() {
    docker run --rm "${as_me[@]}" --network "container:$NODE" -w /live -e HOME=/tmp -v "$here:/live:ro" "$KTH_IMAGE" python3 -I "/live/$@"
}

echo "== $mode, logs in $run"
sha256sum "$KTH_BIN" "$P2POOL_BIN"
docker run -d --name "$NODE" "${as_me[@]}" --cpus 2 -v "$run/kth:/data" -v "$mount" -v "$run/conf:/conf:ro" \
    -v "$KTH_BIN:/kth:ro" "$KTH_IMAGE" /kth -c /conf/kth.cfg --init_run --network "$mode" >/dev/null
# A node with a chain scans its block files first, which takes minutes on a slow disk.
for _ in $(seq 300); do
    grep -q "Template Provider listening" "$run/kth/debug.log" 2>/dev/null && break
    [ -n "$(docker ps -q --filter "name=^$NODE$")" ] || { docker logs --tail 20 "$NODE"; die "kth stopped"; }
    sleep 1
done
grep -q "Template Provider listening" "$run/kth/debug.log" || die "kth opened no Template Provider in 300 seconds"

if [ "$mode" = regtest ]; then
    python_client regtest_seed.py --url "http://127.0.0.1:$rpc_port" --user livecheck --password livecheck
fi

echo "== probe"
python_client template_limits_probe.py --wait 300 || fail "the probe did not pass"

echo "== P2Pool, $DURATION seconds"
docker run -d --name "$POOL" "${as_me[@]}" --cpus 2 --network "container:$NODE" -v "$P2POOL_BIN:/pool:ro" \
    -v "$run/conf/p2pool.toml:/config.toml:ro" -v "$run/pool:/p2poolv2" \
    -e RUST_LOG=info,p2poolv2_lib::stratum::sv2=debug --entrypoint /pool "$P2POOL_IMAGE" --config /config.toml >/dev/null
if [ "$mode" = regtest ]; then
    sleep 5
    docker run -d --name "$MINER" --cpus 1 --cpu-shares 512 --network "container:$NODE" "$MINER_IMAGE" \
        --pool 127.0.0.1:3336 --user-identity "$address.cpu,p2p=$share" --max-submits-per-minute 60 >/dev/null
fi
sleep "$DURATION"
for name in "$POOL" $([ "$mode" = regtest ] && echo "$MINER"); do
    [ -n "$(docker ps -q --filter "name=^$name$")" ] || fail "$name stopped during the run"
    docker logs "$name" 2>&1 | sed 's/\x1b\[[0-9;]*m//g' > "$run/$name.log"
done

count() { grep -cE "$1" "$2" || true; }
taken=$(count 'Template Provider template [0-9]+: block size limit' "$run/$POOL.log")
refused=$(count 'allows a transaction or coinbase above its block size limit' "$run/$POOL.log")
echo "P2Pool: $taken templates taken, $refused refused for their TemplateLimits"
[ "$taken" -gt 0 ] || fail "P2Pool took no template"
[ "$refused" -eq 0 ] || fail "P2Pool refused templates"
if [ "$mode" = regtest ]; then
    submitted=$(count '\[sv2\] Submitted block ' "$run/kth/debug.log")
    accepted=$(count '\[sv2\] Submitted block [0-9a-f]+: accepted$' "$run/kth/debug.log")
    # On a busy machine the miner can find two blocks for one height. The node keeps the first.
    second=$(count '\[sv2\] Submitted block [0-9a-f]+: insufficient work to reorganize$' "$run/kth/debug.log")
    echo "kth: $accepted of $submitted blocks from SubmitSolution accepted, $second came second at their height"
    [ "$accepted" -gt 0 ] || fail "no block was accepted"
    [ $((accepted + second)) -eq "$submitted" ] || fail "kth refused a block for another reason"
fi
[ "$failed" -eq 0 ] && echo "== passed"
exit "$failed"
