#!/usr/bin/env bash
# GET-only fetch of the VM agent API round analysis (hourly), one month per call, into data/e180_datrend/.
set -euo pipefail
cd "$(dirname "$0")/../../data" && mkdir -p e180_datrend && cd e180_datrend
B=http://10.77.42.1/dashboard/api/agent/v1/rounds
F="delivery_utc,market.day_ahead_price_eur_mwh,market.spread_eur_mwh,forecasts.wind.forecasters_mw,team.net_energy_mwh"
for m in 2025-07 2025-08 2025-09 2025-10 2025-11 2025-12 2026-01 2026-02 2026-03 2026-04 2026-05 2026-06 2026-07 2026-08 2026-09 2026-10 2026-11; do
  s=$m-01; e=$(date -d "$s +1 month -1 day" +%F)
  [ $m = 2025-07 ] && s=2025-07-31; [ $m = 2026-11 ] && e=2026-11-22
  curl -s -m 180 "$B/r2/analysis?start=$s&end=$e&format=csv&fields=$F" -o r2_$m.csv
done
for r in "2026-11-23 2026-12-31" "2027-01-01 2027-01-31" "2027-02-01 2027-02-28" "2027-03-01 2027-03-31" "2027-04-01 2027-04-30"; do
  set -- $r; curl -s -m 180 "$B/r3/analysis?start=$1&end=$2&format=csv&fields=$F" -o r3_$1.csv
done
