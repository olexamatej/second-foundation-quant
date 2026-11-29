"""Descriptive solar release forensics. No market replay or trading evaluation."""

import argparse
import json
from pathlib import Path

import matplotlib
import numpy as np
import pandas as pd
from scipy import optimize, stats

matplotlib.use("Agg")
import matplotlib.pyplot as plt

from bot.solar_geometry import elevation_sine, solar_minutes
from dashboard.weather import DA_WEIGHTS

SITES = {
    "central": ("Prague", "central Germany", "Vienna", "Berlin", "Stuttgart",
                "Budapest", "Hamburg", "Warsaw", "Krakow", "Düsseldorf", "Utrecht", "Zurich"),
    "west": ("Somerset", "London", "Birmingham", "Lincolnshire", "Cumbria", "Ireland",
             "Paris", "Rennes", "Normandy", "Lille", "Nantes", "Lyon", "Bordeaux",
             "Poitou", "Brussels", "Luxembourg"),
}
PROVIDERS = ["p1", "p2", "p3", "p4"]


def load_game(files):
    records = []
    for path in files:
        payload = json.loads(path.read_text())
        for hour in payload["hours"]:
            solar = hour["solar"]
            records.append([hour["delivery_utc"], solar["realised"], *solar["forecasters"]])
    frame = pd.DataFrame(records, columns=["utc", "actual", *PROVIDERS])
    frame["utc"] = pd.to_datetime(frame["utc"], utc=True)
    if frame["utc"].duplicated().any():
        raise ValueError("Overlapping game release windows")
    return frame.set_index("utc").sort_index().assign(blend=lambda f: f[PROVIDERS].mean(axis=1))


def load_weather(cache):
    regions = {}
    for region, names in SITES.items():
        prefix = "sf-solar-era5-" if region == "central" else "sf-solar-era5-west-"
        periods = []
        for period in ("archive", "full"):
            sites = json.loads((cache / (prefix + period + ".json")).read_text())
            if len(sites) != len(names):
                raise ValueError("Unexpected site count")
            columns = {}
            for name, site in zip(names, sites, strict=True):
                hourly = site["hourly"]
                # The API labels each preceding-hour mean by its interval end.
                stamp = pd.to_datetime(hourly["time"], utc=True) - pd.Timedelta(hours=1)
                columns[name] = pd.Series(hourly["shortwave_radiation"], index=stamp)
            periods.append(pd.DataFrame(columns))
        regions[region] = pd.concat(periods).sort_index().loc[lambda f: ~f.index.duplicated()]
    return pd.concat(regions.values(), axis=1)


def day_profile(x):
    return x.div(x.sum(axis=1), axis=0)


def fit_geometry(game, complete):
    angles = solar_minutes(game.index, (30,))
    quarter = solar_minutes(complete.index, (7.5, 22.5, 37.5, 52.5))
    y = game.actual.to_numpy()
    year = game.index.year
    train = year == 2023

    def mask_loss(site):
        lat, lon, h0 = site
        excess = (elevation_sine(angles, lat, lon).ravel() - np.sin(np.deg2rad(h0)))[train]
        # Smoothed classification loss allows a stable fit with hourly labels.
        signed = np.where(y[train] > 0, 1, -1) * excess
        return np.logaddexp(0, -signed / 0.001).mean()

    lat, lon, h0 = optimize.differential_evolution(
        mask_loss, [(35, 65), (-20, 30), (-12, 4)], seed=17, tol=1e-8
    ).x
    mask = elevation_sine(angles, lat, lon).ravel() > np.sin(np.deg2rad(h0))
    shape = np.maximum(elevation_sine(quarter, lat, lon) - np.sin(np.deg2rad(h0)), 0)
    dates = complete.index[::24].normalize()
    early = dates.year == 2023
    obs = {name: day_profile(pd.DataFrame(complete[name].to_numpy().reshape(-1, 24), index=dates))
           for name in ["actual", *PROVIDERS, "blend"]}

    def model(power):
        return day_profile(pd.DataFrame((shape ** power).mean(axis=1).reshape(-1, 24), index=dates))

    def r2_profile(actual, pred):
        return 1 - np.square(actual - pred).to_numpy().sum() / np.square(actual - 1 / 24).to_numpy().sum()

    shapes = {}
    for name, profile in obs.items():
        fit = optimize.minimize_scalar(
            lambda power: -r2_profile(profile.loc[early], model(power).loc[early]),
            bounds=(0.5, 3), method="bounded",
        )
        shapes[name] = [float(fit.x), float(r2_profile(profile.loc[~early], model(fit.x).loc[~early]))]
    actual_shape = model(shapes["actual"][0])
    energy = complete.actual.groupby(complete.index.normalize()).sum()
    relative_brightness = energy.groupby(energy.index.strftime("%Y-%m")).rank(pct=True)
    bright = (~early) & relative_brightness.gt(.8)
    result = {
        "site": [lat, lon, h0],
        "errors_by_year": {int(i): int((mask[year == i] != (y[year == i] > 0)).sum())
                            for i in sorted(set(year))},
        "max_error_hour_MW": float(y[mask != (y > 0)].max()),
        "shapes": shapes,
        "bright_days_profile_r2": float(r2_profile(obs["actual"].loc[bright], actual_shape.loc[bright])),
    }
    envelope = pd.Series((shape ** shapes["actual"][0]).mean(axis=1), index=complete.index)
    return result, envelope, obs, actual_shape


def analyze_weather(frame, weather):
    frame = frame.join(weather, how="inner")
    sites = list(weather.columns)
    year = frame.index.year
    month = frame.index.strftime("%Y-%m")
    core = frame.loc[frame.index.hour.isin(range(8, 15))]
    hourly = core[["actual", "blend", *sites]].groupby(
        [core.index.strftime("%Y-%m"), core.index.hour]
    ).transform(lambda s: s - s.mean())
    daily = core[["actual", "blend", *sites]].resample("1D").mean().dropna()
    # Standardize each calendar month within each year to compare weather anomalies
    # across different seasonal ranges and fleet sizes. This is retrospective.
    anomaly = daily.groupby(daily.index.strftime("%Y-%m")).transform(
        lambda s: (s - s.mean()) / s.std()
    ).dropna()
    fit = anomaly.index.year < 2025
    target = anomaly.actual
    exposures = anomaly[sites].to_numpy()
    region_names = {"central": list(SITES["central"]), "west": list(SITES["west"]), "all": sites}
    groups = {region: anomaly[names].mean(axis=1) for region, names in region_names.items()}
    years = sorted(set(anomaly.index.year))
    per_year = {}
    for yr in years:
        ix = anomaly.index.year == yr
        h = hourly.loc[hourly.index.year == yr]
        per_year[int(yr)] = {
            "days": int(ix.sum()),
            "all_hours_raw_best": float(frame.loc[year == yr, ["actual", *sites]].corr()["actual"][sites].max()),
            "hour_anomaly_avg_site_r": float(h.actual.corr(h[sites].mean(axis=1))),
            "daily_blend_r": float(target[ix].corr(anomaly.blend[ix])),
            "daily_regional_r": {name: float(target[ix].corr(series[ix])) for name, series in groups.items()},
            "daily_sites": {name: float(target[ix].corr(anomaly.loc[ix, name])) for name in sites},
        }
    # One fixed archive-trained multivariate ridge, using only contemporaneous reanalysis.
    ridge = np.linalg.solve(exposures[fit].T @ exposures[fit] + fit.sum() * .25 * np.eye(len(sites)),
                            exposures[fit].T @ target[fit])
    predicted = pd.Series(exposures @ ridge, index=anomaly.index)
    for yr in years:
        ix = anomaly.index.year == yr
        per_year[int(yr)]["ridge_r"] = float(predicted[ix].corr(target[ix]))
        per_year[int(yr)]["ridge_r2_vs_month_mean"] = float(
            1 - np.square(predicted[ix] - target[ix]).sum() / np.square(target[ix]).sum()
        )
    # Search placebo chronology with within-year circular shifts and control for the 28-site scan.
    # Shift a whole weather year as one block to preserve autocorrelation and cross-site covariance.
    rng = np.random.default_rng(71)
    indices = [np.flatnonzero(anomaly.index.year == yr) for yr in years]
    values = np.column_stack([exposures, groups["all"]])
    yz = (target.to_numpy() - target.mean()) / target.std(ddof=0)
    xz = (values - values.mean(axis=0)) / values.std(axis=0)
    observed = yz @ xz / len(yz)
    null = []
    for _ in range(3000):
        shifted = np.concatenate([np.roll(xz[ix], int(rng.integers(7, len(ix) - 6)), axis=0)
                                  for ix in indices])
        null.append(yz @ shifted / len(yz))
    null = np.abs(np.asarray(null))
    best = int(np.argmax(np.abs(observed[:-1])))
    recent = anomaly.index.year >= 2025
    recent_pair = np.column_stack([target[recent], groups["all"][recent]])
    boot = []
    for _ in range(2000):
        starts = rng.integers(0, len(recent_pair) - 6, size=(len(recent_pair) + 6) // 7)
        sample = recent_pair[(starts[:, None] + np.arange(7)).ravel()[:len(recent_pair)]]
        boot.append(np.corrcoef(sample.T)[0, 1])

    # Repeat the anomaly comparison on full solar days, without the core-hour restriction.
    full_day = frame[["actual", "blend", *sites]].resample("1D").mean().dropna()
    full_anomaly = full_day.groupby(full_day.index.strftime("%Y-%m")).transform(
        lambda s: (s - s.mean()) / s.std()
    ).dropna()
    recent_full = full_anomaly.loc["2025":]
    # Replication of same date versus offset timestamps for all 28 locations.
    core_lag_r = {}
    for lag in (-2, -1, 0, 1, 2):
        offset = weather.shift(lag, freq="h").reindex(core.index)
        x = offset.groupby([core.index.strftime("%Y-%m"), core.index.hour]).transform(lambda s: s - s.mean())
        r = x.corrwith(hourly.actual)
        core_lag_r[lag] = [str(r.abs().idxmax()), float(r.loc[r.abs().idxmax()]), float(hourly.actual.corr(x.mean(axis=1)))]
    return {
        "years": per_year,
        "pooled_r": {name: float(target.corr(series)) for name, series in groups.items()},
        "best_site": [sites[best], float(observed[best])],
        "site_scan_placebo_p": float((1 + (null[:, :-1].max(axis=1) >= abs(observed[best])).sum()) / (1 + len(null))),
        "regional_placebo_p": float((1 + (null[:, -1] >= abs(observed[-1])).sum()) / (1 + len(null))),
        "live_regional_r": float(target[recent].corr(groups["all"][recent])),
        "live_regional_ci95_block7": np.quantile(boot, [.025, .975]).tolist(),
        "live_full_day_regional_r": float(recent_full.actual.corr(recent_full[sites].mean(axis=1))),
        "live_full_day_blend_r": float(recent_full.actual.corr(recent_full.blend)),
        "hour_offsets": core_lag_r,
    }, anomaly, groups


def dynamics(frame, envelope):
    forecasts = frame[PROVIDERS]
    actual = frame.actual
    daily = frame[["actual", *PROVIDERS, "blend"]].resample("1D").sum(min_count=24).dropna()
    sun_daily = envelope.groupby(envelope.index.normalize()).sum()
    log_factor = np.log(daily.actual / sun_daily)
    log_factor = (log_factor - log_factor.rolling(45, center=True, min_periods=20).median()).dropna()
    daily_miss = daily.actual / daily.blend - 1
    daylight = frame.blend.gt(1000)
    rel = (actual / frame.blend - 1).where(daylight)
    daily_avg = rel.groupby(rel.index.normalize()).transform("mean")
    within = rel - daily_avg
    # Lag correlation uses exact UTC interval differences rather than condensed daylight row order.
    def acf(series, lag, unit="h"):
        return float(series.corr(series.shift(lag, freq=unit)))

    distributions = {}
    laws = [stats.norm, stats.t, stats.skewnorm, stats.gennorm, stats.laplace]
    for name, data in [("log_actual_attenuation", log_factor), ("daily_relative_forecast_error", daily_miss)]:
        train, later = data.loc[:"2024"], data.loc["2025":]
        distributions[name] = {
            law.name: float(law.logpdf(later, *law.fit(train)).mean()) for law in laws
        }
        distributions[name].update(skew=float(stats.skew(data)), excess_kurtosis=float(stats.kurtosis(data)),
                                   quantiles=data.quantile([.01, .1, .5, .9, .99]).to_list())
    errors = forecasts.sub(actual, axis=0).div(frame.blend, axis=0).loc[daylight]
    eigenvalues = np.linalg.eigvalsh(errors.corr())
    previous = within.shift(1, freq="h")
    pairs = pd.concat([within.rename("current"), previous.rename("previous")], axis=1)
    pairs = pairs.dropna().loc[lambda f: f.index.normalize() == (f.index - pd.Timedelta(hours=1)).normalize()]
    train_pairs = pairs.loc[:"2024"]
    slope, intercept = np.polyfit(train_pairs.previous, train_pairs.current, 1)
    innovations = (pairs.current - intercept - slope * pairs.previous).loc["2025":]
    bins = pd.cut(frame.blend, [1000, 2500, 5000, 7500, 10000, 15000, np.inf])
    reference = log_factor.quantile(.2)
    is_low = log_factor.lt(reference)
    prior_low = is_low.shift(1, freq="D").reindex(is_low.index)
    return {
        "negative": int(actual.lt(0).sum()),
        "zeros": int(actual.eq(0).sum()),
        "spike_rule_threshold_MW": float(actual.quantile(.95) + 1.5 * (actual.quantile(.95) - actual.median())),
        "max_MW": float(actual.max()),
        "mask_disagreement": {col: int((actual.gt(0) != forecasts[col].gt(0)).sum()) for col in PROVIDERS},
        "raw_acf": {lag: acf(actual, lag) for lag in [1, 24, 168]},
        "relative_hourly_acf": {lag: acf(rel, lag) for lag in [1, 2, 6, 24, 168]},
        "log_amplitude_daily_acf": {lag: acf(log_factor, lag, "D") for lag in [1, 2, 7]},
        "low_amplitude_rate_after_low": float(is_low.loc[prior_low.eq(True)].mean()),
        "low_amplitude_rate_after_other": float(is_low.loc[prior_low.eq(False)].mean()),
        "fraction_relative_sq_variation_between_days": float(1 - within.var() / rel.var()),
        "provider_error_pc1_share": float(eigenvalues[-1] / eigenvalues.sum()),
        "provider_daily_r": {name: float(daily.actual.corr(daily[name])) for name in [*PROVIDERS, "blend"]},
        "forecast_bin_errors": [
            [str(key), int(value.count()), float(value.std()), float(np.sqrt(np.mean((value * frame.blend.reindex(value.index)) ** 2)))]
            for key, value in rel.groupby(bins, observed=True) if value.count() > 1
        ],
        "forecast_daily_error_by_year": {
            int(year): [float(values.mean()), float(values.std())]
            for year, values in daily_miss.groupby(daily_miss.index.year)
        },
        "acf_daily_forecast_error": acf(daily_miss, 1, "D"),
        "innovation_ar": float(slope),
        "innovation_skew_kurtosis": [float(stats.skew(innovations)), float(stats.kurtosis(innovations))],
        "innovation_lag1": acf(innovations, 1),
        "density_fits": distributions,
    }, log_factor


def gate_correlations(frame):
    gate = frame[["actual", *PROVIDERS]].copy()
    gate["da"] = gate[PROVIDERS].to_numpy() @ DA_WEIGHTS["solar"]
    day = gate.index.normalize()
    energy = gate.groupby(day).transform("sum")
    profile = gate / energy
    hours = gate.assign(shape_error=profile.actual - profile.da,
                        p4_shape=profile.p4 - profile.da,
                        dispersion=gate[PROVIDERS].std(axis=1) / gate.da,
                        relative_error=gate.actual / gate.da - 1)
    hours = hours.loc[hours.da.gt(1000)]

    daily = gate[["actual", "da"]].resample("1D").sum(min_count=24)
    daily["miss"] = daily.actual / daily.da - 1
    morning = gate.loc[gate.index.hour.isin([8, 9, 10]), ["actual", "da"]].resample("1D").sum(min_count=3)
    daily["previous_morning"] = (morning.actual / morning.da - 1).shift(1)
    daily["two_days_ago"] = daily.miss.shift(2)

    results = {}
    for year in (2024, 2025, 2026):
        h = hours.loc[str(year)]
        d = daily.loc[str(year)].dropna()
        low, high = hours.loc[:str(year - 1), "dispersion"].quantile([.2, .8])
        provider_min, provider_max = h[PROVIDERS].min(axis=1), h[PROVIDERS].max(axis=1)
        outside = (h.actual < provider_min) | (h.actual > provider_max)
        results[year] = {
            "days_with_both_lags": len(d),
            "hours_over_1_GW": len(h),
            "D_minus_1_morning_r": float(d.miss.corr(d.previous_morning)),
            "D_minus_2_daily_r": float(d.miss.corr(d.two_days_ago)),
            "provider_4_shape_r": float(h.shape_error.corr(h.p4_shape)),
            "low_disagreement_abs_relative_error": float(h.loc[h.dispersion.le(low), "relative_error"].abs().mean()),
            "high_disagreement_abs_relative_error": float(h.loc[h.dispersion.ge(high), "relative_error"].abs().mean()),
            "outside_provider_range_share": float(outside.mean()),
        }
    return results


def plot(output, anomaly, groups, log_factor, profiles, shape):
    fig, axes = plt.subplots(2, 2, figsize=(11, 7), layout="constrained")
    subset = profiles["actual"].loc["2025-08-01":"2025-09-15"]
    for row in subset.to_numpy():
        axes[0, 0].plot(range(24), row * 100, color="#18897d", alpha=.18, lw=1)
    axes[0, 0].plot(shape.reindex(subset.index).mean() * 100, color="#153753", lw=2.5, label="Fitted sun profile")
    axes[0, 0].set(title="A. Daylight shape repeats while cloud-like variation changes", xlabel="UTC hour", ylabel="% of that day’s solar energy")
    axes[0, 0].legend(frameon=False)
    later = anomaly.index.year >= 2025
    for col, i, label, color in [(groups["all"], 0, "ERA5 regional irradiance", "#aa6542"),
                                  (anomaly.blend, 1, "Game’s four opening forecasts", "#18897d")]:
        ax = axes[1, i]
        ax.scatter(col[later], anomaly.actual[later], s=13, alpha=.35, color=color, edgecolors="none")
        r = col[later].corr(anomaly.actual[later])
        ax.set(title=f"{'C' if i == 0 else 'D'}. {label}  ·  r = {r:.2f}",
               xlabel="Daily anomaly (within-month standard deviations)", ylabel="Reported solar anomaly")
        ax.axhline(0, color="gray", lw=.5)
        ax.axvline(0, color="gray", lw=.5)
    ax = axes[0, 1]
    ax.hist(log_factor, bins=44, density=True, color="#18897d", alpha=.68, label="Observed")
    x = np.linspace(log_factor.min(), log_factor.max(), 300)
    train = log_factor.loc[:"2024"]
    ax.plot(x, stats.norm.pdf(x, *stats.norm.fit(train)), color="#aa6542", label="Gaussian fit")
    ax.plot(x, stats.skewnorm.pdf(x, *stats.skewnorm.fit(train)), color="#153753", label="Skew-normal fit")
    ax.set(title="B. Daily output has a long low-generation tail",
           xlabel="Log amplitude after removing the seasonal median", ylabel="Density")
    ax.legend(frameon=False)
    for ax in axes.flat:
        ax.spines[["top", "right"]].set_visible(False)
    fig.savefig(output / "solar-forensics.png", dpi=175)
    plt.close(fig)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache", type=Path, default=Path("/tmp"))
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    game = load_game(sorted((args.cache / "sf-solar-cohort").glob("*.json")))
    available = game.dropna()
    counts = available.groupby(available.index.normalize()).actual.count()
    complete = available.loc[available.index.normalize().isin(counts[counts == 24].index)]
    if not np.array_equal(complete.index.hour, np.tile(np.arange(24), len(complete) // 24)):
        raise ValueError("Expected one record per UTC hour on every included day")
    args.output.mkdir(parents=True, exist_ok=True)
    geo, envelope, profiles, shape = fit_geometry(available, complete)
    sea, anomaly, groups = analyze_weather(complete, load_weather(args.cache))
    random, log_factor = dynamics(complete, envelope)
    results = {
        "coverage": {"hours": len(available), "complete_hours": len(complete),
                     "excluded_incomplete_rows": len(game) - len(available),
                     "first_hour": str(available.index.min()), "last_hour": str(available.index.max()),
                     "partial_days": {str(k.date()): int(v) for k, v in counts[counts != 24].items()}},
        "geometry": geo, "era5": sea, "dynamics": random,
        "gate_correlations": gate_correlations(complete),
    }
    (args.output / "metrics.json").write_text(json.dumps(results, indent=2, allow_nan=False) + "\n")
    plot(args.output, anomaly, groups, log_factor, profiles, shape)


if __name__ == "__main__":
    main()
