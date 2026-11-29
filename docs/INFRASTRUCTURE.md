# Hackathon infrastructure

**Containerize new application services by default.** Prefer rootless Podman for bots, dashboards, workers, and their dependencies wherever the workload supports it. See [deployment runtime](#deployment-runtime) before provisioning a service.

## Service inventory

This is the entry point for deployed hackathon services. The access column
lists the URL or the way to reach a worker that has no HTTP listener.

| Service | Access | Runtime and configuration | Verification or runbook |
| --- | --- | --- | --- |
| VM access | WireGuard at `hackathon-vpn.lufy.cz:51820/udp`, then SSH as your VM user at `10.77.42.1:22` | `wg-quick@wg0.service` and `ssh.service` on `sf-hackathon`. Per-user access bundles supply the client profile and pinned host key. | [Connect to the VM](#connect-to-the-vm) |
| Caddy gateway | [VPN health page](http://10.77.42.1/) | `caddy.service` reads `/etc/caddy/Caddyfile` and `/etc/caddy/apps/*.caddy`. The VPN site strips the dashboard prefix and proxies to `127.0.0.1:8767`. The public HTTPS route is inactive. | [Caddy configuration](#caddy-configuration) |
| Strategy Lab | [Dashboard](http://10.77.42.1/dashboard/) and [agent API catalog](http://10.77.42.1/dashboard/api/agent/v1) over WireGuard | Compose project `strategy-lab` runs as `metju` with read-only market data and execution logs under `runs/live` and attaches to `eval-hub_default` (`SF_EVAL_HUB_URL=http://eval-hub:8768`) for optional manual MetaCentrum replay offload. It evaluates each eligible settled day on the VM. Its offline replay jobs write only to `runs/live/dashboard-replays`. Stack configuration lives at `/srv/hackathon/apps/strategy-lab/compose.yaml`. `hackathon-deploy@strategy-lab.timer` checks the GHCR `production` tag. | [Market and team PnL verification](#verify-market-and-team-pnl), [agent API verification](#verify-the-agent-api), [offline replays](#offline-replays), and [GitHub deployment](#github-deployment) |
| Eval Hub + Cloudflare Tunnel | [Eval Hub API](http://10.77.42.1/eval-hub/healthz) over WireGuard (team submissions) and ephemeral `https://<id>.trycloudflare.com` (Bearer-authenticated worker API only) | Docker Compose project `eval-hub` runs `eval-hub` as `metju:hackathon` (`127.0.0.1:8768` team API, `127.0.0.1:8769` worker API) alongside `cloudflared` (`--protocol http2 --url http://eval-hub:8769`). Stack config and SQLite queue live at `/srv/hackathon/apps/eval-hub`. Writes completed dev runs into `/srv/hackathon/apps/second-foundation-quant/runs/`. | [Remote MetaCentrum Eval Hub](#remote-metacentrum-eval-hub) |
| Live market indexer | VM SSH, then a read-only SQLite query or a Parquet snapshot scoped to round `r1`, `r2`, or `r3` | Docker Compose project `market-index`, service `watcher`, runs as `lufy`. Stack configuration and persistent data live under `/srv/hackathon/apps/market-index`. The host harness's `data/market_index` is a symlink to the watcher's data directory; Strategy Lab and Eval Hub mount that same directory read-only. | [Live reads, snapshots and watcher operations](#live-market-indexer) |
| Trading bot | VM SSH and systemd. Outbound orders go to the organizer game API. | `second-foundation-bot.service` runs as `metju` from the dashboard checkout and reads `/etc/second-foundation-quant/market.env`. Keep this service stopped while the team bot runs elsewhere. The selector controls the holiday load correction and the other trading overlays. Uses a single writer lock at `runs/live/writer.lock` and writes `runs/live/bot.jsonl`, `runs/live/fuel_anchor.json`, and read-only day-ahead forecasts in `runs/live/nuclear_day_ahead.jsonl`. | [Bot operations and fuel monitoring](#trading-bot-operations) |
| PnL monitor | VM SSH and logs under the dashboard checkout's `runs/live` | `second-foundation-pnl.service` runs as `metju` from the dashboard checkout and reads the same environment file. Enabled. Writes `runs/live/pnl.jsonl`. | [Bot operations and fuel monitoring](#trading-bot-operations) |
| Failover: Strategy Lab | [sf.krejzac.cz](https://sf.krejzac.cz/) and its [agent API](https://sf.krejzac.cz/api/agent/v1), public, no login | On padi's Hetzner host: user unit `sf-dashboard.service` runs `dashboard/server.py --port 8766` from `~/second-foundation-quant`. It has no `SF_EVAL_HUB_URL`, because the page is public and a hub link would let anyone queue MetaCentrum jobs. The named tunnel `sf-dashboard` (Compose project in `~/sf-dashboard-deploy`, service `tunnel`) routes to it. That project's old `dashboard` container is stopped. | `curl -fsS https://sf.krejzac.cz/api/market/days`; `journalctl --user -u sf-dashboard` |
| Failover: dashboard deploys | `https://sf-deploy.krejzac.cz/hook` (POST) | `.github/workflows/failover-dashboard.yml` pings the hook on each push to `master` that touches `dashboard/`, `sf_harness/`, `bot/` or `kit/`. The user units `sf-deploy-hook` (`~/sf-dashboard-deploy/hook.py`) and `sf-deploy-tunnel` receive it and start `sf-dashboard-deploy.service` (`watch.sh`), which fast-forwards `~/sf-dashboard-src`, rebuilds the frontend when needed, restarts the dashboard and rolls back on a failed health check. `sf-dashboard-deploy.timer` repeats the deploy every 15 min as a fallback. | `tail ~/sf-dashboard-deploy/watch.log` |
| Failover: market indexer | Same host, `data/market_index/live.sqlite3` | User unit `sf-market-index.service` runs `bot/index_market.py ... watch` with the API key from the checkout's `.env`. It was seeded from a VM snapshot. Coordinate which watcher maintains the live index before switching hosts. | `journalctl --user -u sf-market-index` |
| Failover: Eval Hub | Team API at `https://sf-eval.krejzac.cz` (needs `SF_EVAL_HUB_TOKEN`, ask padi) and `http://127.0.0.1:8768` on that host; worker API at `https://sf-eval-worker.krejzac.cz` (user unit `sf-eval-worker-tunnel`) | User units `sf-eval-hub.service` (`EVAL_TEAM_TOKEN` gates requests that come through Cloudflare) and `sf-eval-tunnel.service` (named tunnel `sf-eval`). State and tokens are in `~/.local/state/sf-eval-hub`. The MetaCentrum worker `meta-hildor4` reaches it through `frontend_sync.py` with that URL in `worker.env` (the old VM values are in `worker.env.vm-bak`). | `SF_EVAL_HUB_TOKEN=... python3 scripts/remote_eval.py --hub https://sf-eval.krejzac.cz status` |

### Run dev evals through the failover hub

The failover hub submits dev evals to padi's MetaCentrum node.

```sh
git pull                                   # remote_eval.py needs the token and User-Agent support
export SF_EVAL_HUB_URL=https://sf-eval.krejzac.cz
export SF_EVAL_HUB_TOKEN=<from padi>       # never in Git or a shared channel
python3 scripts/remote_eval.py status
python3 scripts/remote_eval.py eval --problem market_full --strategy <module:Class> --note <slug>   # no --wait
python3 scripts/remote_eval.py pull <run_id>
```

- A `market_full` or `market_historical` eval takes about 3–5 min and up to ~16 min. One eval is mostly sequential, so more threads per job do not speed it up.
- Submit variants in parallel, without `--wait`: up to 16 run at once, and the rest queue on the hub. Check progress with `status`, then fetch results with `pull`.
- Summaries land in `runs/summary/` on padi's host as well. The dashboard at https://sf.krejzac.cz is read-only for evals; replays there run on the same node.

### Keep the service inventory current

1. Before changing a deployment, read its inventory entry and runbook. Compare
   them with the effective configuration on the target host, including any
   systemd drop-ins, Compose overrides and proxy routes.
2. In the same change, add or update the entry with the service name, host,
   runtime and account, endpoint and access scope, configuration source,
   persistent data and a read-only verification command. For workers, give the
   consumer path in place of a URL. Document secret names and provisioning
   locations only. When retiring a service, remove its active entry and fix
   links or dependent instructions.
3. Verify the service under its documented account and runtime. For HTTP
   services, check the documented URL from its intended access network. For
   workers, check the documented status and one safe read of their output.
   Record what you checked in the change summary. If a check is blocked, mark
   the affected entry as unverified and record what remains to check.

## Connect to the VM

Each team member receives one private bundle from the operator. Bundles are named `lufy.tar.gz`, `ramsay.tar.gz`, `metju.tar.gz`, and `padi.tar.gz`. Use the account named by your bundle.

| File | Purpose |
| --- | --- |
| `hackathon.conf` | WireGuard client profile for `hackathon-vpn.lufy.cz:51820`. It contains a private key. |
| `id_ed25519` | Private SSH key for the matching VM account. |
| `known_hosts` | Pinned VM SSH host key for `10.77.42.1`. |
| `CONNECT.md` | Per-account connection instructions. |

On Linux or macOS, extract the bundle from the folder where you received it. Set `member` to your own account.

```sh
member=lufy
access_dir="${XDG_DATA_HOME:-$HOME/.local/share}/second-foundation-access/$member"
umask 077
mkdir -p "$access_dir"
chmod 700 "$access_dir"
tar -xzf "${member}.tar.gz" -C "$access_dir"
chmod 600 "$access_dir/hackathon.conf" "$access_dir/id_ed25519"
```

Import `hackathon.conf` in your WireGuard client and activate it. On Linux with `wg-quick` installed, run `sudo wg-quick up "$access_dir/hackathon.conf"`. Check the tunnel and log in using the pinned host key.

```sh
curl -fsS --max-time 5 http://10.77.42.1/
ssh -i "$access_dir/id_ed25519" -o IdentitiesOnly=yes \
    -o "UserKnownHostsFile=$access_dir/known_hosts" \
    -o StrictHostKeyChecking=yes "$member@10.77.42.1"
```

The health page should say `Hackathon VM is online`. If the SSH host key changes, verify the replacement with the infrastructure operator before updating the pin. Where WireGuard runs on the operator's desktop, use the operating system's WireGuard client to bring up the tunnel before asking an agent to connect. Keep both private files and the archive outside the checkout. Application secrets and private registry credentials are distributed privately as needed for each service.

The four accounts have private home directories and passwordless sudo inside the guest. Use `/srv/hackathon/apps` for shared workloads and `sudo` for Docker and systemd administration. Each team member runs agents on their own workstation and uses SSH to operate services on the VM.

## Live market indexer

The `market-index` Docker Compose stack runs on `sf-hackathon` as `lufy`
(UID 1000, GID 1001). It uses the read-only game API, shares the team's
request quota and restarts with Docker. This VM already has Docker Compose
installed.

| Path under `/srv/hackathon/apps/market-index` | Contents |
| --- | --- |
| `app/` | Indexer sources, organizer client and Dockerfile |
| `compose.yaml` | Watcher service definition |
| `.env` | Private `SF_HACKATHON_API_KEY` and optional `SF_HACKATHON_API_URL` |
| `data/` | SQLite index, verified history and replay snapshots |

### Read live data as a teammate

Connect over WireGuard with [your own VM account](#connect-to-the-vm). The
index lives in the private watcher directory. Teammates with VM sudo access
can read through the running container using the commands below. These reads
use the existing index, so they require no game API key on your workstation
and consume no game API quota.

```sh
stack=/srv/hackathon/apps/market-index
sudo docker compose --project-directory "$stack" -f "$stack/compose.yaml" \
    -p market-index exec -T watcher python - 2025-07-31 2025-08-08 <<'PY'
import json
import sys
from datetime import date
from pathlib import Path

from sf_harness.market_index import connect, latest_market

start, end = map(date.fromisoformat, sys.argv[1:])
path = Path("/srv/hackathon/apps/market-index/data/live.sqlite3")
with connect(path) as db:
    game_id = db.execute("SELECT game_id FROM games ORDER BY rowid DESC LIMIT 1").fetchone()[0]
    print(json.dumps(latest_market(db, game_id, start, end, competition_round="r2")))
PY
```

Replace the two arguments with the simulated UTC delivery dates you want.
The end date is exclusive. Check `realised_available` before using settlement
values. For refresh timing, inspect `first_seen_utc` in the returned rows.
Use `r1` before July 31, 2025 UTC, `r2` from July 31, 2025 through
November 22, 2026 UTC, or `r3` from November 23, 2026 UTC onward.

### Work with a pinned snapshot

For backtests, use a snapshot ID. The following commands run on the VM over
SSH. Read the game ID from the logs and substitute it for `GAME_ID`.

```sh
stack=/srv/hackathon/apps/market-index
market_data="$stack/data"
sudo docker compose --project-directory "$stack" -f "$stack/compose.yaml" \
    -p market-index logs --tail 50 watcher
sudo docker compose --project-directory "$stack" -f "$stack/compose.yaml" \
    -p market-index exec -T watcher python bot/index_market.py \
    --db "$market_data/live.sqlite3" snapshot --game GAME_ID --competition-round r2 \
    --output "$market_data/snapshots"
```

The export prints the snapshot directory. Check `competition_round.id` and
the UTC delivery bounds in its `manifest.json`. The flag scopes all three
live tables. Omit it to export all rounds. Replace `r2` with `r3` to export
the 180 MW round. To pull it into your local checkout,
run the following from your workstation with `member` and `access_dir` set
as in the [connection instructions](#connect-to-the-vm). Snapshot payloads
include team results, so share them within the team.

```bash
set -o pipefail
snapshot_id=SNAPSHOT_ID
mkdir -p data/market_index/snapshots
ssh -i "$access_dir/id_ed25519" -o IdentitiesOnly=yes \
    -o "UserKnownHostsFile=$access_dir/known_hosts" -o StrictHostKeyChecking=yes \
    "$member@10.77.42.1" \
    "sudo -u lufy tar -C /srv/hackathon/apps/market-index/data/snapshots -cf - -- '$snapshot_id'" \
    | tar -xf - -C data/market_index/snapshots
```

Use the [Arrow reader examples](../README.md#live-market-index) in the repo.
For historical rows, pass your local checksum-named archive directory as
`archive_root` to `snapshot.history(...)`. The snapshot includes its live
Parquet files and pins the historical archive by checksum.

### Deploy and operate the watcher

For a fresh install, connect as `lufy` using the pinned SSH command above.
Prepare the directory and its data bind mount.

```sh
sudo install -d -m 0700 -o lufy -g "$(id -gn)" /srv/hackathon/apps/market-index
cd /srv/hackathon/apps/market-index
install -d -m 0700 app data
```

Upload `bot/index_market.py`, `sf_harness/{__init__,market_index}.py`,
`kit/sf_hackathon_client/`, `deploy/market-index.Dockerfile` and its
`.dockerignore` into `app/`, retaining their relative paths. Upload
`deploy/market-index.compose.yaml` as `compose.yaml` in the stack directory.
Provision `.env` privately with mode `0600`. Docker receives it at runtime.
Start only one watcher against this database.

```sh
sudo docker compose -p market-index build
sudo docker compose -p market-index up -d --no-build
sudo docker compose -p market-index ps
sudo docker compose -p market-index logs --tail 50 watcher
```

For a code update, upload the changed sources and repeat the build and
`up` commands. To retire the watcher, run
`sudo docker compose -p market-index down`. The bind-mounted data stays on
disk. The VM builds this stack locally.

## Deployment runtime

- **Preferred for new workloads** — Build an OCI image from a version-controlled `Containerfile` or `Dockerfile` and run it with rootless Podman where supported. For an always-on service, check `podman --version` on the VM and use a rootless Quadlet under the service owner's account when available. Keep persistent data in volumes or explicit bind mounts and publish HTTP ports on loopback for Caddy. [Podman Quadlet documentation](https://docs.podman.io/en/stable/markdown/podman-systemd.unit.5.html)
- **Compose fallback** — Use the existing Docker Compose deployment path when a workload depends on Docker-specific behavior or already uses the `hackathon-deploy@` integration. That timer invokes Docker Compose. A Podman workload needs its own deployment unit. If reusing a Compose file with Podman, verify it with the installed Compose provider. [Podman Compose documentation](https://docs.podman.io/en/latest/markdown/podman-compose.1.html)
- **Host-native exceptions** — Use a host-native service only when containerization is impractical, such as host networking infrastructure or a workload with a concrete host dependency. Record the reason in the service's deployment notes. Migrate existing host-native services as a separate, tested change.

## Deploy with the Docker Compose fallback

Create `/srv/hackathon/apps/<stack>/compose.yaml`. Choose a lowercase stack name made up of letters, digits, hyphens, or underscores, starting with a letter or digit. Use a registry image and publish its application port on loopback for Caddy to reach it. Pick a free host port per app.

```yaml
services:
  web:
    image: ghcr.io/your-org/your-app:production
    restart: unless-stopped
    ports:
      - "127.0.0.1:8080:80"
```

GitHub-hosted Actions can build and publish to GHCR. Grant the publishing job `contents: read` and `packages: write`, authenticate with `GITHUB_TOKEN`, and publish the `production` tag from the release branch. For a private image, pass the operator-provided package read credential through standard input to `sudo docker login ghcr.io --username <registry-user> --password-stdin` on the VM. The deploy service uses root's Docker credential store.

```sh
stack=your-app
sudo systemctl start "hackathon-deploy@$stack.service"
sudo journalctl -u "hackathon-deploy@$stack.service" -n 50 --no-pager
sudo systemctl enable --now "hackathon-deploy@$stack.timer"
```

The service pulls the image and runs Compose with the stack name as the project name. The timer repeats the deployment about every two minutes. Verify the first run by checking the service log and the app's HTTP response. For a rollback, set the image to a known-good digest in `compose.yaml` and start the deploy service again. To take a stack offline, stop automatic deployment first.

```sh
sudo systemctl disable --now "hackathon-deploy@$stack.timer"
sudo systemctl stop "hackathon-deploy@$stack.service"
sudo docker compose --project-name "$stack" \
    --file "/srv/hackathon/apps/$stack/compose.yaml" down
```

## Serve a dashboard

### Second Foundation Quant

The dashboard runs as `metju` in the `strategy-lab` Compose stack. The
container mounts market history and harness runs from
`/srv/hackathon/apps/second-foundation-quant`. Caddy serves
[Strategy Lab](http://10.77.42.1/dashboard/) over WireGuard and strips
`/dashboard/` before forwarding requests to `127.0.0.1:8767`.

```sh
systemctl list-timers hackathon-deploy@strategy-lab.timer
sudo journalctl -u hackathon-deploy@strategy-lab.service -n 30 --no-pager
curl -fsS http://10.77.42.1/dashboard/api/market/days
```

The dashboard reads the watcher's SQLite index in read-only mode. After the
watcher creates the database and its SQLite sidecars, give `metju` read
access using `setfacl` from the Debian `acl` package. New sidecars inherit
the default read ACL from the watcher data directory.

```sh
stack=/srv/hackathon/apps/market-index
db="$stack/data/live.sqlite3"
sudo setfacl -m u:metju:--x "$stack" "$stack/data"
sudo setfacl -m d:u:metju:r-- "$stack/data"
sudo setfacl -m u:metju:r-- "$db" "$db-wal" "$db-shm"
```

The API's `live_days` array lists the indexed days available to the dashboard. The host harness must read the same database, including its live SQLite WAL; do not copy just `live.sqlite3`. On the VM, as `metju`, create the directory link if the harness path is absent:

```sh
cd /srv/hackathon/apps/second-foundation-quant/data
ln -sT /srv/hackathon/apps/market-index/data market_index
readlink -f market_index/live.sqlite3
```

#### Verify market and team PnL

From a WireGuard client, check that the range API serves indexed delivery
dates and published team PnL. The command prints only the response shape.

```sh
dashboard=http://10.77.42.1/dashboard
end=$(curl -fsS "$dashboard/api/market/days" \
  | python3 -c 'import json,sys; print(json.load(sys.stdin)["live_days"][-1])')
curl -fsS "$dashboard/api/market/range?source=live&end=$end&days=7" \
  | python3 -c 'import json,sys; d=json.load(sys.stdin); print(d["source"], len(d["days"]), any("team_result" in h for day in d["days"] for h in day["rows"]))'
```

The last value is true when at least one hour in the window has published PnL.
In **Trh**, check the **Náš tým · živě** series alongside market prices and
open a date from the daily table to see hourly PnL and signed filled energy.
Select **Dny nasazení** to open the recorded v0 and v2 rounds. Live strategy
labels are pinned to indexed round IDs and checked against the team results
documented in [the strategy log](../research/strategies.md#live-sim-dny-2025-01-0101-13-runslivepnljsonl).
Imported bot result files stay in the browser's market view.

Check that the daily analysis can read the live index through the VPN.

```sh
curl -fsS "$dashboard/api/market/analysis" \
  | python3 -c 'import json,sys; d=json.load(sys.stdin); print(d["day"], len(d["rows"]), sum(h["pnl_eur"] is not None for h in d["rows"]))'
```

In **Analýza dne**, select a gain or a loss on a day with published team
results and confirm the position and spread in the hour detail. An open day
can show an auction outlook with pending settlement and missing team PnL.

#### Verify the agent API

From WireGuard, verify that the catalog, round execution, team PnL and matched Oracle diagnostics
are available through the same proxy. The commands print only coverage and
response shape. See the [Strategy Lab API guide](STRATEGY_LAB_API.md).

```sh
dashboard=http://10.77.42.1/dashboard
curl -fsS "$dashboard/api/agent/v1" \
  | python3 -c 'import json,sys; d=json.load(sys.stdin); assert d["version"] == 1; print(sorted(d["endpoints"]))'
curl -fsS "$dashboard/api/agent/v1/teams?days=7" \
  | python3 -c 'import json,sys; d=json.load(sys.stdin); print(d["window"], len(d["teams"]), len(d["daily"][-1]["published_pnl_eur"]), d["stale"])'
curl -fsS "$dashboard/api/agent/v1/oracle-gap?days=7" \
  | python3 -c 'import json,sys; d=json.load(sys.stdin); s=d["summary"]; print(d["window"], *(s[k] for k in ("indexed_hours", "settled_hours", "paired_hours", "position_hours")))'
round=$(curl -fsS "$dashboard/api/market/analysis" \
  | python3 -c 'import json,sys; print(json.load(sys.stdin)["round_id"])')
curl -fsS "$dashboard/api/agent/v1/rounds/$round" \
  | python3 -c 'import json,sys; d=json.load(sys.stdin); print(d["round_id"], d["current_release"], sorted(d["links"]))'
curl -fsS "$dashboard/api/agent/v1/rounds/$round/execution" \
  | python3 -c 'import json,sys; d=json.load(sys.stdin); print(d["round_id"], d["status"], d["indexed_team_hours"])'
```

#### Offline replays

In **Trh → Živá data → Test botů na živých datech**, select bot versions and
click **Přepočítat** to replay the chosen dates. The shared bot selection and
runner apply only to manual replays. Strategy Lab discovers `bot/strategy_v*.py`
policies from the deployed image and lists `bot/strategy.py` as **Aktivní · strategy.py**.
Newly discovered policies are selected by default. Both modes include Oracle.

With automatic replay enabled, the VM evaluates all policies for each eligible
settled UTC delivery day, newest first. Missed days and revised releases are
picked up automatically. Incomplete batches are retried after a cooldown and
persist across dashboard restarts. Turn off the automatic checkbox to keep manual
replays only. Manual MetaCentrum replays send the deployed Python sources through
Eval Hub's code bundle support so the worker can resolve the same policies.

The container runs `sf-harness eval --problem live_market --zone dev` for each
selected version that needs a new result and saves the run IDs, summaries and hourly artifacts in
`runs/live/dashboard-replays`. All bots use the same SQLite read snapshot. A
day needs a complete published price series and the brief for its active round.
The strategy sees the captured brief and prices available by the simulated
gate and observed by the watcher before that brief. Separate forecast, outage, and
fuel feeds are unavailable in the brief index, so this is not full live parity. Stateful bots warm up on
earlier captured rounds.

VM replays share a persistent cache for matching inputs.
Each cache entry points to the original harness run. Changing the selection
reuses results for bots already evaluated on that snapshot. Changes to the
prices, gate or warm-up inputs, training archive, evaluation code, or bot
settings invalidate the cached result.

The simulator fills eligible limit orders at recorded day-ahead prices.
It assumes the price and available liquidity stay fixed when a different bot
trades. The replay Oracle knows final prices and applies the same fill model.
The replay panel follows the date and range shown on the market chart,
including single-day details. The live tab opens on the newest settled day by
default. Its latest job is indexed by that exact window. Results are sorted by
run time by default; the replay table also offers sorting by simulated PnL.
Use **Sledovat živý den** to follow the last fully settled day again after
opening a historical date. The replay table lists the evaluated UTC dates and shows the published
team result alongside the simulated result for rounds where that version
actually submitted. Pairing requires the same indexed round and release,
matching accepted and settled book revisions in the live logs, and agreement
with the indexed settlement.

Before deploying the Compose file with replays, prepare the writable submount
as `metju`. The surrounding `/runs` mount stays read-only.

```sh
install -d -m 0750 /srv/hackathon/apps/second-foundation-quant/runs/live/dashboard-replays
curl -fsS http://10.77.42.1/dashboard/api/market/replay/settings
curl -fsS http://10.77.42.1/dashboard/api/market/replay/window_YYYY-MM-DD_1
```

Use an eligible UTC date in the second command. Check `auto: true`, `active` in
`bots`, and the corresponding daily job's state and coverage. Deploy the Eval Hub
whitelist update for manual remote replays of `active` and suffixed variants.

#### GitHub deployment

Push dashboard changes directly to `master`. GitHub Actions builds and
checks the container, then publishes the image to GHCR with tags for the
commit SHA and `production`.
The VM's existing deploy timer checks `production` about every two minutes.

To provision the VM, install [the dashboard Compose file](../deploy/dashboard.compose.yaml)
as `/srv/hackathon/apps/strategy-lab/compose.yaml`. Keep the `metju` database
ACLs above and set the container's numeric identity to match that account.
Use a GitHub account with package read access and a classic token scoped to
`read:packages` for the VM's registry login.

```sh
stack=/srv/hackathon/apps/strategy-lab
printf 'DASHBOARD_UID=%s\nDASHBOARD_GID=%s\n' "$(id -u metju)" "$(id -g metju)" \
    | sudo tee "$stack/.env" >/dev/null
sudo docker login ghcr.io -u GITHUB_USERNAME
sudo systemctl start hackathon-deploy@strategy-lab.service
curl -fsS http://127.0.0.1:8767/api/market/days
```

Once the response includes live days, configure Caddy's
`handle_path /dashboard/*` upstream as `127.0.0.1:8767`. Validate and reload
Caddy, check the VPN URL, then enable polling.

```sh
sudo systemctl enable --now hackathon-deploy@strategy-lab.timer
sudo journalctl -u hackathon-deploy@strategy-lab.service -n 50 --no-pager
```

To roll back, set `DASHBOARD_IMAGE` in the stack's `.env` to the full GHCR image
name with a known-good commit tag or digest and restart
`hackathon-deploy@strategy-lab.service`. Remove that override to resume
deploying `production`.

The `second-foundation-bot` and `second-foundation-pnl` services use
`runs/live` for their logs and read `SF_HACKATHON_API_KEY` from
`/etc/second-foundation-quant/market.env`. The environment file must be
owned and readable only by root. Confirm the previous order writer has
stopped before starting `second-foundation-bot`.


#### Trading bot operations

Confirm which host runs the team bot before deploying. While the devbox is
the order writer, keep the VM writer stopped. The devbox uses the user units
`sf-bot` and `sf-pnl`. Deploy there by updating its checkout and hot-reloading
the strategy or restarting `sf-bot` with `systemctl --user restart sf-bot`.
Stop the devbox writer before moving order submission back to the VM.

The VM order writer runs as `metju` under
`second-foundation-bot.service`. The unit takes a nonblocking lock on
`runs/live/writer.lock`. Any of the four teammates with a private VM access
bundle can operate it through their own account and sudo. Push durable
changes directly to `master`. The VM bot does not pull those commits
automatically. Deploy as `metju` under
`/srv/hackathon/apps/second-foundation-quant`. The checkout remains
service-account writable and team readable. Use
`sudo -u metju` for an approved edit to the running copy. The next round
reloads `bot/strategy.py`. Changes to its imported modules or `bot/run.py`
require a coordinated restart of the existing unit.

```sh
app=/srv/hackathon/apps/second-foundation-quant
sudo systemctl is-active second-foundation-bot second-foundation-pnl
sudo journalctl -u second-foundation-bot -n 10 --no-pager -o cat
sudo -u metju tail -n 5 "$app/runs/live/bot.jsonl" | python3 -c '
import json, sys
keys = ("day", "strategy", "revision", "n_orders", "left_s", "error", "fuel_anchor")
for line in sys.stdin:
    row = json.loads(line)
    print(json.dumps({key: row.get(key) for key in keys}))
'
```

**Holiday load.** The v2rs selector applies a −334.5436 MW demand correction
on Good Friday, Easter Monday, May 1, the Friday after Ascension, and November
17 using UTC delivery dates. It shifts the structural spread before the order
ladder and keeps the auction-price forecast. The operator approved the live
switch after the five-date PnL gate failed. Set
`HOLIDAY_LOAD_ADJUSTMENT = False` in `bot/strategy.py` to roll back at the next
reload. Verify `-holiday-load` on accepted rounds and the spread-shift log on a
qualifying delivery date.

**Post-loss size guard.** For a 180 MW round, a complete D−2 team loss of
at least €34,951.02 triggers a one-day cut to 75% of the planned order sizes
at the same limits. The runner uses the existing opening market-data read,
checks its simulated release cutoff against the gate, and leaves size at 100%
when the complete result is unavailable. Both the initial clipped book and
any rejection fallback follow the same sizing. The operator approved the
switch after the conditional replay missed its dev gate. [Replay evidence](../research/post_loss_size/README.md)

Deploy the updated checkout and restart the existing `sf-bot` on Ramsay's
designated writer. Check the next accepted round's `revision`, `error`,
`left_s`, and `order_size_factor`. A triggered round logs
`order_size_factor=0.75` and `post_loss_pnl_eur`. For immediate rollback, set
`POST_LOSS_SIZE = False` in `bot/strategy.py`. The next round hot-reloads the
change.

**Wind level.** The default `v2rs-fuel-trailing-kguard-nosolar-wind-level-thermal-nuc`
adds a gate-time daily wind offset before building either fuel-aware or base
limits. The adjustment uses complete settled archive days and the opening
brief's provider trajectories. The running bot label is in
`runs/live/bot.jsonl`. To roll the wind change back, set `WIND_LEVEL = False`
in `bot/strategy.py` and confirm the next accepted round drops the
`-wind-level` suffix. The selector reloads on the next round.

**Thermal merit (nuclear).** `bot/thermal_merit.py` adds a post-drift residual
merit-order adjustment (`+4.07 EUR/MWh` per GW when `extras=True`, `+8.20` when
`extras=False`) on hours with gate-known returning nuclear (`NUC*`) outages, and
exact `0.0` on all other hours. To roll it back without restarting, set
`THERMAL_MERIT = False` in `bot/strategy.py` and confirm the next accepted round
drops the `-thermal-nuc` suffix.

**Nuclear day-ahead forecast.** The live selector queues the opening outlook,
outage notices, and prior spreads for a background forecast. The worker waits
for the accepted book in `runs/live/bot.jsonl` before fitting, then writes an
hourly comparison to `runs/live/nuclear_day_ahead.jsonl`. It has no order
submission client. Each row includes the round, receipt revision, strategy
label, and either hourly forecasts or a `forecast_error`. The worker drops
pending forecasts if it is behind so it can keep up with the round cadence.

For the initial activation, install `bot/nuclear_day_ahead.py` and
`bot/nuclear_forecast_shadow.py` before updating the selector. These modules
are imported lazily after it reloads, so the first activation requires no
service restart. To verify, match a forecast row's round and revision to the
accepted order log and check that it contains a full set of delivery hours.

```sh
app=/srv/hackathon/apps/second-foundation-quant
sudo systemctl is-active second-foundation-bot
sudo -u metju tail -n 1 "$app/runs/live/nuclear_day_ahead.jsonl"
```

**Watch the fuel-aware limits.** `v2rs-fuel-trailing` uses gate-eligible
gas, coal and carbon quotes. It selects the fuel anchor independently for
buys and sells when that side's incremental shadow P&L is positive over
the preceding 28 calendar days and at least seven recorded days have
fully settled. The comparison preserves v2rs's spread, sides, volumes
and ladder. It simulates fills at the observed clearing price.

Check the next five rounds for a nonempty accepted book, an empty
`error`, and adequate `left_s`. Read `fuel_anchor.mode`, `settled_days`,
`sides` and `shadow_edge` in the bot log. Expect `warming` with the
original limits after rollout or a history revision. `active` reports the
sides using fuel limits. `baseline` means neither side qualified. Repeated
`missing_quotes`, `no_forecast`, or `fallback` warrant checking the quote
feed or state file. Compare each side's trailing shadow contribution with
settled P&L and fills in the Strategy Lab round inspector. The prior
research correction passed in the pooled live shadow but did not beat
plain v2 in the full archive. Keep the early-vs-late sell-fill reversal
and downside under review.

For immediate rollback, set `FUEL_LIMITS = False` in `bot/strategy.py`
as `metju`, then check the next accepted round reports `v2rs`. Keep
`runs/live/fuel_anchor.json` for investigation. Put the corresponding
edit in Git so the next deployment preserves the rollback.

### Caddy configuration

For team-only access, add a route to the VPN site in `/etc/caddy/Caddyfile`. This example serves an app that supports `/dashboard/` as its base path. If the app expects `/` on its upstream, use `handle_path` to strip the prefix and check that the app's links and redirects still work under `/dashboard/`.

```caddy
http://10.77.42.1 {
    bind 10.77.42.1
    handle /dashboard/* {
        reverse_proxy 127.0.0.1:8080
    }
    handle {
        respond "Hackathon VM is online" 200
    }
}
```

```sh
sudo caddy validate --config /etc/caddy/Caddyfile
sudo systemctl reload caddy
```

Verify the route from a WireGuard client at `http://10.77.42.1/dashboard/`.

Public HTTPS is optional and currently inactive. For an app intended for visitors outside the VPN, configure these two pieces.

1. In Nginx Proxy Manager, add a Proxy Host for `hackathon.lufy.cz` using HTTP to `192.168.1.9:18080`. Enable a Let's Encrypt certificate and Force SSL. Proxmox accepts this backend connection from the proxy at `192.168.1.106`.
2. In the VM, replace the health response in `/etc/caddy/apps/public.caddy` with the app's loopback upstream. Validate and reload Caddy as above, then verify `https://hackathon.lufy.cz` from outside the VPN.

```caddy
http://hackathon.lufy.cz {
    bind 172.30.217.2
    reverse_proxy 127.0.0.1:8080 {
        header_up X-Forwarded-Proto https
    }
}
```

## Remote MetaCentrum Eval Hub

`eval-hub` lets teammates submit `dev`-only `sf-harness eval` jobs and parallel `live_market` replays over WireGuard (`http://10.77.42.1/eval-hub`), while a MetaCentrum 64-core worker polls the Bearer-authenticated worker API through a `cloudflared` quick tunnel (`trycloudflare.com`) and writes finished summaries/artifacts directly into `/srv/hackathon/apps/second-foundation-quant/runs/` so Strategy Lab updates automatically.

Docker Compose is used because Podman is not installed on `sf-hackathon`.

| Path under `/srv/hackathon/apps/eval-hub` | Contents |
| --- | --- |
| `app/` | `eval_hub/server.py` and `deploy/eval-hub.Dockerfile` |
| `compose.yaml` | `eval-hub` + `cloudflared` Compose stack (`deploy/eval-hub.compose.yaml`) |
| `.env` | Private `EVAL_WORKER_TOKEN`, `EVAL_HUB_UID`, `EVAL_HUB_GID`, `HACKATHON_GID` (mode `0600`) |
| `data/` | SQLite queue (`queue.sqlite3`), temporary code overlay bundles, and transient WAL backups |

### Deploy and verify on the VM

```sh
stack=/srv/hackathon/apps/eval-hub
sudo docker compose --project-directory "$stack" -f "$stack/compose.yaml" -p eval-hub up -d --build
sudo docker compose --project-directory "$stack" -f "$stack/compose.yaml" -p eval-hub ps
# Read the active trycloudflare.com worker URL (changes on cloudflared restart):
sudo docker compose --project-directory "$stack" -f "$stack/compose.yaml" -p eval-hub logs cloudflared 2>&1 | grep -oE 'https://[a-z0-9-]+\.trycloudflare\.com' | tail -n 1
# Read-only VPN verification:
curl -fsS http://10.77.42.1/eval-hub/healthz
curl -fsS http://10.77.42.1/eval-hub/api/workers
```

### Run the MetaCentrum side

1. On a MetaCentrum frontend (`skirit.metacentrum.cz` or `tarkil.metacentrum.cz`), run `bash scripts/metacentrum/setup_frontend.sh` once and copy `data/` into `~/second-foundation-quant/data/`.
2. Save the tunnel URL and `EVAL_WORKER_TOKEN` into `~/eval-hub-spool/worker.env` (`chmod 600`).
3. Inside `tmux` on the frontend, keep the lightweight syncer running:
   ```sh
   python3 ~/second-foundation-quant/scripts/metacentrum/frontend_sync.py
   ```
4. In a second `tmux` window, allocate a 64-core interactive node and start the compute worker (or submit `qsub ~/second-foundation-quant/scripts/metacentrum/worker.pbs` for unattended 24h runs):
   ```sh
   qsub -I -l select=1:ncpus=64:mem=64gb:scratch_local=20gb -l walltime=10:00:00
   bash /storage/brno2/home/<user>/second-foundation-quant/scripts/metacentrum/start_interactive.sh
   ```

### Submit evals as a teammate (over WireGuard)

```sh
python3 scripts/remote_eval.py status
python3 scripts/remote_eval.py eval --problem dayahead \
  --strategy sf_harness.strategies.spread_blend:SpreadBlend --params '{"w_trees":0.5}' --wait --pull
python3 scripts/remote_eval.py replay --end 2025-01-13 --days 7 --bots v2,v2rb,v3,v4 --wait
```

## Diagnose access and infrastructure

| Component | Address or configuration |
| --- | --- |
| MikroTik router | `192.168.1.1`. The existing WAN IPv4 rule forwards UDP `51820` to `192.168.1.9:51820`. |
| Proxmox | `192.168.1.9`. The owner can use the workstation's `proxmox` SSH alias or the Proxmox console. Team bundles grant guest access. |
| VM | `107`, `sf-hackathon`. Debian 13, 8 vCPUs, 16 GiB RAM, 200 GiB virtual disk on `ssd_4tb`. |
| Isolated bridge | `vmbrhack` with gateway `172.30.217.1/30`. The guest is `172.30.217.2/30`. |
| WireGuard | `wg0` inside the guest. Server `10.77.42.1`, peers `10.77.42.2` through `10.77.42.5` for `lufy`, `ramsay`, `metju`, `padi` in that order. |

External UDP probes from two networks reached VM 107 through the MikroTik and Proxmox forwarding rules. The `lufy` profile opened the health page through the public endpoint from inside the LAN, which also verified NAT loopback. If the public endpoint fails from the local LAN, test the same profile with `192.168.1.9:51820` as its endpoint. If the public endpoint fails off-LAN, check DNS, the MikroTik NAT counter, and then the Proxmox counters. Keep only a single router rule for the mapping. In RouterOS the relevant fields are `chain=dstnat protocol=udp dst-port=51820 action=dst-nat to-addresses=192.168.1.9 to-ports=51820`.

On Proxmox, `sf-hackathon-network.service` creates the bridge and loads `/etc/hackathon-vm/edge.nft`. The firewall blocks new guest connections to LAN, Proxmox management, Tailscale and IPv6. It also blocks the site's public IPv4 to prevent hairpin access to local services. `sf-hackathon-wan.timer` refreshes that public address block. The optional HTTP backend uses `sf-hackathon-proxy.socket`.

```sh
# On Proxmox as the infrastructure operator
qm status 107
qm agent 107 ping
nft list table inet sf_hackathon
systemctl status sf-hackathon-network.service sf-hackathon-wan.timer

# Inside the VM
sudo wg show wg0
sudo systemctl status wg-quick@wg0 ssh docker caddy sf-guest-firewall
sudo journalctl -u wg-quick@wg0 -u ssh -u caddy -n 50 --no-pager
```

To revoke an access profile, remove its public key from the running WireGuard interface with `sudo wg set wg0 peer <public-key> remove`, remove the matching `[Peer]` block from `/etc/wireguard/wg0.conf`, and remove the corresponding SSH public key from that user's `~/.ssh/authorized_keys`. Verify that the peer is absent from `sudo wg show wg0 peers`. If a profile needs to be reissued, create a new peer key and SSH key and distribute the replacement bundle privately.
