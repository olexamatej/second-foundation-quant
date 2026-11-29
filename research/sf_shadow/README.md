# sf_shadow: offline forward-shadow logger for C6 / F20 / E_nlrw_w90_c10

This logger is offline only. It never sends orders, makes only GET calls on the game API, and never touches `bot/` or the
sf-bot / sf-pnl / sf-watch units. Each forward delivery day it rebuilds the live book
(v2rs-kguard-nosolar-thermal-nuc-h13-nonight, with hours 00-05 UTC dropped) and three frozen candidates from gate-legal
inputs. It logs their per-hour side, MW and limits, and scores them once the day settles.

**START = 2026-05-06**: the first unsettled delivery day when the logger first ran (2026-11-29). The value is also in
`data/sf_shadow/START`. Days before START are history and are never logged here.

## Run / stop

```bash
uv run python research/sf_shadow/run.py            # one idempotent pass: extend caches, log decisions, settle
uv run python research/sf_shadow/run.py --offline  # no API calls, uses caches only
uv run python research/sf_shadow/report.py         # Δ vs live, t, z, Tier B verdict
```

Scheduled through a systemd --user timer that runs every 10 min (linger is on, so no sudo is needed). The units live
outside the repo:
`~/.config/systemd/user/sf-shadow.{service,timer}`. The log goes to `data/sf_shadow/run.log`.

```bash
systemctl --user status sf-shadow.timer
systemctl --user disable --now sf-shadow.timer     # STOP
systemctl --user enable --now sf-shadow.timer      # (re)start
```

A flock prevents overlapping runs. Because the run is idempotent, a second pass appends nothing that is already logged.

## Outputs (data/sf_shadow/, never committed)

- `decisions.jsonl`: one row per delivery day ≥ START. It holds, per hour, the live, C6, F20 and E side, MW and
  tranches (limit, MW), plus inputs (on, th, sstr, d_hat, drift, bias, c6_edge28, e_adj, spreads_max_utc,
  `settled_at_log`).
- `settled.jsonl`: one row per settled day, with:
  - the realised spread;
  - the proxy PnL `q·spread − 0.02q²` per book;
  - the DA-curve re-clear PnL per book at K ∈ {0.0087, 0.0195, 0.028}, following the research/shadow_eval method;
  - the bot's actual PnL from `runs/live/pnl.jsonl` (read-only);
  - a parity check of the rebuilt Ŝ against `runs/live/v2rb_shat.jsonl`.
- Caches: `feats.parquet`, `limits.json`, `curves/`, plus the rebuilt brief caches in /tmp/sfrefit and /tmp/sfrefit2.

## Candidates (frozen, no re-tuning)

- **C6**: m = 0.5 on hours where sign(sstr) ≠ sign(Ŝ′), applied only while the trailing 28-day settled edge of the
  disagreeing hours is < 1.8.
- **F20**: the full book at +20 when |Ŝ′| ≥ 20. Its proxy Δ is 0 by construction, so the proxy is an **upper bound**.
  Only the re-clear on GET DA curves counts.
- **E_nlrw_w90_c10**: an additive shift of Ŝ for evening hours 16-23, from a ridge on nl_ev, ramp (18h − 14h) and
  wind_ev. It uses a 90-day window, λ 50, cap 10 and no intercept.

## Gate legality

Every input is masked to what was known at the gate (D−1 12:00 UTC), and asserts check this:
- spreads max timestamp < gate;
- DA products ended by the gate;
- history only from complete settled days ≤ D−2;
- drift taken from the bot's own Ŝ store before D−1.

The game runs about 2 delivery days per minute, so most days have already settled by the time a 10-min job logs them
(`settled_at_log`). Legality therefore rests on the masking and asserts, not on wall-clock order.

Feeds are refetched if they were cached before that day's round opened, or if they have an empty forecast. Days with
stale feeds are skipped until refetched. This happened when another fetcher cached days early.

## Verification (2026-11-29)

- Ŝ parity against `runs/live/v2rb_shat.jsonl` over the last 10 days (2026-06-04..06-13, 240 h): corr 1.000000,
  max|Δ| 1.4e-14.
- Book parity against the bot's actual tranches: 180/180 sides, max|ΔMW| 0, limit max|Δ| 0.
- The rebuilt-live re-clear (K 0.0195) equals the bot's actual PnL on 38/38 settled days.
- Running twice appends no duplicate rows. An `--offline` pass leaves decisions and settled md5-identical.

## API etiquette

This job shares the API key with the live bot, which has hit 429s before. The client therefore:
- makes GET calls only, with no retries;
- waits at least 2 s between calls;
- calls only in seconds 12–26 of each 30 s round slot;
- backs off 20·(k+1) s on a 429.

## Tier B (report.py)

A candidate passes when all three hold:
1. sign(t_hist) = sign(t_live).
2. z = (t_hist + t_live)/√2 ≥ 2.
3. No 7-day block has mean Δ < −2000 €/d.

t_live uses the re-clear at K 0.0195.

t_hist values: C6 0.38 and F20 2.12 (sf_conf_size README); E −0.31 (sf_search_level README). Because E's t_hist is
negative, E cannot pass Tier B on a gain as specified.
