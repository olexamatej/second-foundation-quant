#!/usr/bin/env bash
# Mirror this checkout's bot code onto the hackathon VM. Never starts, stops or restarts a service.
#
#   deploy/vm-sync.sh            stage, verify as metju without the API key, then promote bot/, kit/ and the v2rb seed
#   deploy/vm-sync.sh --state    also copy the live bot's runs/live state files (do this right before cutover)
#
# Promotion writes bot/strategy.py last, so a running bot's next hot reload sees a complete module set.
# Modules imported by strategy.py are not reloaded by run.py; a change to them still needs a restart.
# Requires the WireGuard tunnel and the `sf-vm` SSH alias (docs/INFRASTRUCTURE.md).
set -euo pipefail
cd "$(dirname "$0")/.."

HOST=${SF_VM:-sf-vm}
APP=/srv/hackathon/apps/second-foundation-quant
STAGE=/tmp/sfq-stage
with_state=false
[[ ${1:-} == --state ]] && with_state=true

rev=$(git rev-parse --short HEAD)
[[ -z $(git status --porcelain -- bot kit) ]] || rev="$rev-dirty"  # includes untracked modules
lock_sha=$(sha256sum uv.lock | cut -c1-64)
SEED=research/drift_fix/shat_v2r_live.parquet  # _v2rb_core.SEED
STATE=(pnl.jsonl v2rd_dhat.jsonl v2rb_shat.jsonl bot.jsonl leaderboard.jsonl)

echo "sync $rev -> $HOST:$APP"
tar -cf - --exclude=__pycache__ bot/*.py kit/sf_hackathon_client "$SEED" |
    ssh -o BatchMode=yes "$HOST" "sudo -n rm -rf $STAGE && mkdir -p $STAGE && tar -xf - -C $STAGE && chmod -R a+rwX $STAGE"

ssh -o BatchMode=yes "$HOST" bash -s -- "$APP" "$STAGE" "$rev" "$lock_sha" "$SEED" <<'REMOTE'
set -euo pipefail
APP=$1 STAGE=$2 REV=$3 LOCK=$4 SEED=$5
[[ $(sha256sum "$APP/uv.lock" | cut -c1-64) == "$LOCK" ]] || { echo "ABORT: uv.lock differs from the VM venv"; exit 1; }
ln -s "$APP/data" "$STAGE/data"
mkdir -p "$STAGE/runs/live" && chmod -R a+rwX "$STAGE/runs"
cd "$STAGE"
sudo -n -u metju env -u SF_HACKATHON_API_KEY timeout 120 "$APP/.venv/bin/python" -I -c '
import compileall, sys, time
sys.path[:0] = ["kit", "."]
assert compileall.compile_dir("bot", quiet=1), "compile failed"
t = time.monotonic()
import bot.run, bot.strategy
warm = getattr(bot.run, "warm_model", None)
warm and warm()
print(f"verify ok: import + warm {time.monotonic() - t:.1f}s")
'
sudo -n -u metju rsync -rlt --checksum --exclude=strategy.py "$STAGE/bot/" "$APP/bot/"
sudo -n -u metju rsync -rlt --checksum "$STAGE/kit/" "$APP/kit/"
sudo -n -u metju mkdir -p "$APP/$(dirname "$SEED")"
sudo -n -u metju rsync -t --checksum "$STAGE/$SEED" "$APP/$SEED"
sudo -n -u metju rsync -rlt --checksum "$STAGE/bot/strategy.py" "$APP/bot/strategy.py"
echo "$REV $(date -u +%FT%TZ)" | sudo -n -u metju tee "$APP/.bot-revision" >/dev/null
sudo -n rm -rf "$STAGE"
echo "promoted $REV; second-foundation-bot is $(systemctl is-active second-foundation-bot || true)"
REMOTE

if $with_state; then
    present=(); for f in "${STATE[@]}"; do [[ -f runs/live/$f ]] && present+=("$f"); done
    tar -cf - -C runs/live "${present[@]}" |
        ssh -o BatchMode=yes "$HOST" "sudo -n -u metju tar -xf - -C $APP/runs/live && ls -l $APP/runs/live"
fi
