"""Is a returning NUC outage's post-gate extension predictable from gate-known notice history? (descriptive, dev only)

One row per (NUC event, delivery day D): the version known at the gate (D-12h) announces an end in (gate, D+24h], the set
`bot.thermal_merit.returning_nuc_gw` counts. y = the final published end is >= the gate-known end + 1 h. Sources: archive
`thermal_notices` and the retrospective 2025+ notice pulls in `_thermal_live_feeds`. No PnL; scores are Brier gains vs the
train base rate, one period per row.
"""

from __future__ import annotations

from datetime import date
import hashlib

import numpy as np
import pandas as pd

from bot import _v2_core as v2
from bot.features import load_category
from sf_harness.core import DatasetSplit, EvaluationOutput, compute_data_fingerprint

NAME = "notice_delay_audit"
TRAIN_STOP = pd.Timestamp("2024-07-01", tz="UTC")
SOURCES = (("archive", date(2023, 7, 1), date(2024, 12, 23)), ("live", date(2025, 1, 1), date(2026, 2, 2)))
HOUR = pd.Timedelta(hours=1)
FEATURES = ["n_versions", "since_last_pub_h", "since_first_pub_h", "lead_h", "duration_h", "extended_before_h",
            "mw_gw", "unit_prev_ext_share", "started", "gate_ns"]
MODEL_FEATURES = FEATURES[:-1]


def _prep(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    for c in ("published_utc", "start_utc", "end_utc"):
        df[c] = pd.to_datetime(df[c], utc=True)
    df = df[df["unit_id"].astype(str).str.startswith("NUC")]
    return df.drop_duplicates(["event_id", "version"]).sort_values(["event_id", "version"])


def archive_notices() -> pd.DataFrame:
    return _prep(load_category(v2._archive(), "thermal_notices"))


def live_notices() -> pd.DataFrame:
    from sf_harness.problems import _thermal_live_feeds as data

    rows = [n for day in data.load().values() for n in day["notices"]]
    return _prep(pd.DataFrame(rows))


def build_pairs(nt: pd.DataFrame, first: date, last: date, source: str) -> pd.DataFrame:
    events = {eid: g for eid, g in nt.groupby("event_id", sort=False)}
    by_unit: dict[str, list[str]] = {}
    for eid, g in events.items():
        by_unit.setdefault(str(g["unit_id"].iloc[0]), []).append(eid)
    out = []
    for D in pd.date_range(first, last, freq="D", tz="UTC"):
        gate, cut = D - pd.Timedelta(hours=12), D + pd.Timedelta(hours=24)
        for eid, g in events.items():
            known = g[g["published_utc"] <= gate]
            if known.empty:
                continue
            last_v, first_v = known.iloc[-1], known.iloc[0]
            if not (gate < last_v["end_utc"] <= cut and last_v["start_utc"] <= cut - HOUR):
                continue
            final = g.iloc[-1]
            hist = []
            for other in by_unit[str(last_v["unit_id"])]:
                if other == eid:
                    continue
                og = events[other]
                ok = og[og["published_utc"] <= gate]
                if len(ok) and ok.iloc[-1]["end_utc"] < gate:
                    hist.append(float((ok.iloc[-1]["end_utc"] - ok.iloc[0]["end_utc"]) >= HOUR))
            out.append({
                "gate": gate, "event_id": eid, "source": source, "live": float(source == "live"),
                "n_versions": float(len(known)),
                "since_last_pub_h": (gate - last_v["published_utc"]) / HOUR,
                "since_first_pub_h": (gate - first_v["published_utc"]) / HOUR,
                "lead_h": (last_v["end_utc"] - gate) / HOUR,
                "duration_h": (last_v["end_utc"] - last_v["start_utc"]) / HOUR,
                "extended_before_h": (last_v["end_utc"] - first_v["end_utc"]) / HOUR,
                "mw_gw": float(last_v["unavailable_mw"]) / 1000.0,
                "unit_prev_ext_share": (sum(hist) + 1.0) / (len(hist) + 2.0),
                "started": float(last_v["start_utc"] <= gate),
                "gate_ns": float(gate.value),
                "y": float((final["end_utc"] - last_v["end_utc"]) >= HOUR),
                "resolved_ns": float(max(final["end_utc"], final["published_utc"]).value),
            })
    return pd.DataFrame(out)


def auc(score: np.ndarray, y: np.ndarray) -> float:
    pos, neg = score[y == 1], score[y == 0]
    if len(pos) == 0 or len(neg) == 0:
        return float("nan")
    ranks = pd.Series(np.concatenate([pos, neg])).rank().to_numpy()
    return float((ranks[:len(pos)].sum() - len(pos) * (len(pos) + 1) / 2) / (len(pos) * len(neg)))


class NoticeDelayAudit:
    name = NAME
    metric_name = "brier_gain_vs_train_base_rate"
    higher_is_better = True

    def load_split(self, zone):
        if zone != "dev":
            raise ValueError("The notice delay audit is dev only")
        pairs = pd.concat([build_pairs(archive_notices(), *SOURCES[0][1:], "archive"),
                           build_pairs(live_notices(), *SOURCES[1][1:], "live")], ignore_index=True)
        pairs = pairs.sort_values(["gate", "event_id"]).reset_index(drop=True)
        train = pairs[pairs["gate"] < TRAIN_STOP].reset_index(drop=True)
        test = pairs[pairs["gate"] >= TRAIN_STOP].reset_index(drop=True)
        return DatasetSplit("dev", train, test, "y", "gate", list(FEATURES), rows_per_period=1)

    def load_full_data(self, allow_holdout=False):
        if allow_holdout:
            raise ValueError("The notice delay audit is dev only")
        split = self.load_split("dev")
        return pd.concat([split.train_df, split.test_df], ignore_index=True)

    def selfcheck(self):
        s = np.array([0.1, 0.4, 0.35, 0.8]); y = np.array([0, 0, 1, 1])
        return [("auc matches a hand count", abs(auc(s, y) - 0.75) < 1e-12, str(auc(s, y)))]

    def score(self, split, y_pred):
        te, p = split.test_df, np.asarray(y_pred, float)
        if p.shape != (len(te),) or not np.isfinite(p).all() or ((p < 0) | (p > 1)).any():
            raise ValueError("Expected one finite probability per test row")
        y = te["y"].to_numpy(float)
        p0 = float(split.train_df["y"].mean())
        gain = (y - p0) ** 2 - (y - p) ** 2
        rng = np.random.default_rng(0)
        groups = [np.flatnonzero(te["event_id"].to_numpy() == e) for e in te["event_id"].unique()]
        boots = []
        for _ in range(2000):
            idx = np.concatenate([groups[i] for i in rng.integers(0, len(groups), len(groups))])
            boots.append(auc(p[idx], y[idx]))
        boots = np.array([b for b in boots if np.isfinite(b)])
        live = te["live"].to_numpy() == 1
        metrics = {
            "auc_all": auc(p, y), "auc_boot_lo": float(np.percentile(boots, 2.5)), "auc_boot_hi": float(np.percentile(boots, 97.5)),
            "auc_archive_h2": auc(p[~live], y[~live]), "auc_live": auc(p[live], y[live]),
            "rows_test": float(len(te)), "rows_archive_h2": float((~live).sum()), "rows_live": float(live.sum()),
            "events_test": float(te["event_id"].nunique()), "events_archive_h2": float(te.loc[~live, "event_id"].nunique()),
            "events_live": float(te.loc[live, "event_id"].nunique()), "positives_test": float(y.sum()),
            "base_rate_train": p0, "base_rate_test": float(y.mean()), "base_rate_archive_h2": float(y[~live].mean()),
            "base_rate_live": float(y[live].mean()), "rows_train": float(len(split.train_df)),
            "events_train": float(split.train_df["event_id"].nunique()), "brier_gain_mean": float(gain.mean()),
        }
        for c in MODEL_FEATURES:
            metrics[f"auc_uni_{c}"] = auc(te[c].to_numpy(float), y)
        periods = [f"{g:%Y-%m-%d}|{e}" for g, e in zip(te["gate"], te["event_id"])]
        config = {"train_stop": str(TRAIN_STOP), "sources": [str(s) for s in SOURCES]}
        fp = compute_data_fingerprint(self.name, split.zone, periods, np.column_stack((y, te["gate_ns"].to_numpy(float))), config)
        return EvaluationOutput(self.metric_name, True, periods, gain, fp, extra_metrics=metrics)
