"""Cut accepted exposure when the estimated improvement in settlement PnL is positive."""

from __future__ import annotations

import numpy as np
import pandas as pd

from bot._v1_core import ridge_fit, ridge_predict
from bot.features import da_blend
from research.scripts.high_cap_eval import REPLAY_START, SPREAD, AcceptedBook, book_array, hourly_score
from sf_harness.problems.market import DA, TIME

DAILY_PENALTY = 12.0
HOURLY_PENALTY = 50.0
PAYOFF_PENALTY = 12.0


def _ridge(train_x, train_y, test_x, penalty):
    # Only center the outcome here. The existing fit handles feature scaling.
    center = train_y.mean()
    model = ridge_fit(train_x.to_numpy(float), train_y.to_numpy(float) - center, penalty)
    return center + ridge_predict(model, test_x.to_numpy(float))


def _forecasts(frame):
    features = da_blend(frame)
    features["residual_load"] = features["load_da"] - features["solar_da"] - features["wind_da"]
    features["thermal"] = frame["thermal_announced_mw"]
    return features


def _daily_design(frame):
    features = _forecasts(frame)
    columns = ["prior_morning_spread", "residual_load", "wind_da", "wind_rev", "thermal"]
    return features.assign(
        prior_morning_spread=frame["prior_morning_spread"], wind_rev=frame["wind_rev"],
    )[columns].groupby(frame[TIME].dt.normalize()).mean()


def _hourly_design(frame):
    features = _forecasts(frame)
    angle = frame[TIME].dt.hour * (2 * np.pi / 24)
    return features.assign(
        sin_hour=np.sin(angle), cos_hour=np.cos(angle), sin_twice_hour=np.sin(2 * angle),
        cos_twice_hour=np.cos(2 * angle), residual_squared=(features["residual_load"] / 1000) ** 2,
    )


def _upstream_rows(train):
    first_gate = REPLAY_START - pd.Timedelta(hours=12)
    day = train[TIME].dt.normalize()
    return train.loc[day + pd.Timedelta(days=1) <= first_gate]


def _day_forecast(upstream, frame):
    train_design = _daily_design(upstream)
    test_design = _daily_design(frame)
    daily_spread = upstream.groupby(upstream[TIME].dt.normalize())[SPREAD].mean()
    estimate = _ridge(train_design, daily_spread, test_design, DAILY_PENALTY)
    return frame[TIME].dt.normalize().map(pd.Series(estimate, index=test_design.index)).to_numpy()


def _size_features(frame, book, forecast, da):
    prices, signed_mw = book.transpose(2, 0, 1)
    absolute_mw = np.abs(signed_mw)
    offered = absolute_mw.sum(axis=1)
    side = np.sign(signed_mw.sum(axis=1))
    aggressiveness = np.divide(
        (absolute_mw * (prices - da[:, None])).sum(axis=1), offered,
        out=np.zeros_like(offered), where=offered > 0,
    )
    hour = frame[TIME].dt.hour.to_numpy() * (2 * np.pi / 24)
    return pd.DataFrame({
        "side": side,
        "offered_mw": offered,
        "aggressiveness": side * aggressiveness,
        "forecast_gap": -side * forecast,
        "prior_morning_alignment": side * frame["prior_morning_spread"].to_numpy(),
        "sin_hour": np.sin(hour),
        "cos_hour": np.cos(hour),
    })


def _disagrees(book, forecast):
    return book[:, :, 1].sum(axis=1) * forecast < 0


def _half_size(book, hours):
    result = book.copy()
    mw = result[:, :, 1]
    side = np.sign(mw.sum(axis=1))
    affected = hours[:, None] & (mw * side[:, None] > 0)
    thousandths = np.rint(np.abs(mw[affected]) * 1000).astype(int)
    mw[affected] = np.sign(mw[affected]) * (thousandths // 2) / 1000
    result[:, :, 0][affected & (mw == 0)] = 0
    return result


def _payoff_labels(frame, book):
    reduced = _half_size(book, np.ones(len(book), dtype=bool))
    reduced_pnl, _ = hourly_score(frame, reduced)
    offered = np.abs(book[:, :, 1]).sum(axis=1)
    return (reduced_pnl - frame["pnl_eur"].to_numpy()) / offered


class HighCapRiskCalibration(AcceptedBook):
    name = "high_cap_risk_calibration"
    DEFAULTS = {"risk_calibration": False}

    def fit_predict(self, split, params):
        book = super().fit_predict(split, params)
        if not params["risk_calibration"]:
            return book

        train = split.train_df
        test = split.test_df
        upstream = _upstream_rows(train)
        first_gate = test["gate_utc"].iloc[0]
        day = train[TIME].dt.normalize()
        labels = train.loc[day.ge(REPLAY_START) & (day + pd.Timedelta(days=1) <= first_gate)]
        if labels.empty:
            return book
        labels = labels.reset_index(drop=True)
        label_book = book_array(labels)
        train_forecast = _day_forecast(upstream, labels)
        eligible = _disagrees(label_book, train_forecast)
        if not eligible.any():
            return book

        train_da = _ridge(_hourly_design(upstream), upstream[DA], _hourly_design(labels), HOURLY_PENALTY)
        train_x = _size_features(labels, label_book, train_forecast, train_da)
        payoff = pd.Series(_payoff_labels(labels.loc[eligible], label_book[eligible]), index=train_x.index[eligible])

        test_forecast = _day_forecast(upstream, test)
        test_da = _ridge(_hourly_design(upstream), upstream[DA], _hourly_design(test), HOURLY_PENALTY)
        test_x = _size_features(test, book, test_forecast, test_da)
        cut_value = _ridge(train_x.loc[eligible], payoff, test_x, PAYOFF_PENALTY)
        return _half_size(book, _disagrees(book, test_forecast) & (cut_value > 0))


class UnconditionalDisagreementCut(AcceptedBook):
    name = "high_cap_unconditional_cut"

    def fit_predict(self, split, params):
        book = super().fit_predict(split, params)
        forecast = _day_forecast(_upstream_rows(split.train_df), split.test_df)
        return _half_size(book, _disagrees(book, forecast))


class PerfectDisagreementCut(UnconditionalDisagreementCut):
    name = "high_cap_risk_perfect_cut"
    ORACLE = True

    def fit_predict(self, split, params):
        book = book_array(split.test_df)
        reduced = super().fit_predict(split, params)
        reduced_pnl, _ = hourly_score(split.test_df, reduced)
        improve = reduced_pnl > split.test_df["pnl_eur"].to_numpy()
        return np.where(improve[:, None, None], reduced, book)
