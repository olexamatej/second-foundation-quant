"""Synchronous game API client with bounded retries and explicit order targets."""

from __future__ import annotations

import math
import random
import time
from dataclasses import dataclass, field
from datetime import date, datetime, timezone
from email.utils import parsedate_to_datetime
from numbers import Real
from typing import Any, Literal
from urllib.parse import urlsplit
from uuid import UUID, uuid4

import httpx

_RETRYABLE_STATUS = {429, 502, 503, 504}
_DATETIME_FIELDS = {
    "accepted_at",
    "as_of_simulated_at",
    "closed_at",
    "delivery_end",
    "delivery_start",
    "delivery_utc",
    "expires_at",
    "frozen_at",
    "heartbeat_at",
    "create_date_utc",
    "published_utc",
    "last_progress_at",
    "ready_at",
    "results_published_at",
    "scheduled_start_at",
    "scheduled_end_at",
    "opened_at",
    "server_time",
    "settled_at",
    "simulated_gate_at",
    "start_utc",
    "end_utc",
    "trade_date",
    "value_date_utc",
    "delivery_date",
    "starts_at",
    "started_at",
    "submission_deadline",
    "task_started_at",
}
_DATE_FIELDS = {"delivery_day", "delivery_from", "delivery_to", "history_start", "history_end_exclusive"}


def _finite_number(value: object, name: str, *, minimum: float | None = None) -> float:
    if isinstance(value, bool) or not isinstance(value, Real):
        raise TypeError(f"{name} must be a number")
    result = float(value)
    if not math.isfinite(result):
        raise ValueError(f"{name} must be finite")
    if minimum is not None and result < minimum:
        raise ValueError(f"{name} must be at least {minimum:g}")
    return result


def _aware(value: datetime, name: str) -> datetime:
    if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
        raise ValueError(f"{name} must include a timezone")
    return value


@dataclass(frozen=True, slots=True)
class Order:
    """One buy or sell limit order for a released delivery product."""

    delivery_utc: datetime
    side: Literal["buy", "sell"]
    price_eur_mwh: float
    volume_mw: float

    def __post_init__(self) -> None:
        object.__setattr__(self, "delivery_utc", _aware(self.delivery_utc, "delivery_utc"))
        if self.side not in {"buy", "sell"}:
            raise ValueError("side must be 'buy' or 'sell'")
        object.__setattr__(self, "price_eur_mwh", _finite_number(self.price_eur_mwh, "price_eur_mwh"))
        object.__setattr__(self, "volume_mw", _finite_number(self.volume_mw, "volume_mw", minimum=0))

    def to_json(self) -> dict[str, object]:
        return {
            "delivery_utc": self.delivery_utc.astimezone(timezone.utc).isoformat(),
            "side": self.side,
            "price_eur_mwh": self.price_eur_mwh,
            "volume_mw": self.volume_mw,
        }


@dataclass(frozen=True, slots=True)
class SubmissionRequest:
    """Replace all orders for a round; reuse this object when retrying."""

    expected_revision: int
    orders: tuple[Order, ...]
    submission_id: UUID = field(default_factory=uuid4)

    def __post_init__(self) -> None:
        if isinstance(self.expected_revision, bool) or not isinstance(self.expected_revision, int):
            raise TypeError("expected_revision must be an integer")
        if self.expected_revision < 0:
            raise ValueError("expected_revision must be non-negative")
        if not isinstance(self.submission_id, UUID):
            raise TypeError("submission_id must be a UUID")
        object.__setattr__(self, "orders", tuple(self.orders))
        if any(not isinstance(order, Order) for order in self.orders):
            raise TypeError("orders must contain Order objects")

    def to_json(self) -> dict[str, object]:
        return {
            "submission_id": str(self.submission_id),
            "expected_revision": self.expected_revision,
            "orders": [order.to_json() for order in self.orders],
        }


class APIError(RuntimeError):
    """API failure with status, code, retry delay and sanitized server details."""

    def __init__(
        self,
        message: str,
        *,
        status_code: int | None = None,
        code: str | None = None,
        retry_after: float | None = None,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.retry_after = retry_after
        self.details = details


class GameClient:
    """Synchronous client whose writes always target an explicit round."""

    def __init__(
        self,
        base_url: str,
        api_key: str,
        *,
        timeout: float | httpx.Timeout = 10.0,
        max_retries: int = 2,
        retry_backoff: float = 0.25,
        max_retry_delay: float = 3.0,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        split = urlsplit(base_url)
        if split.scheme not in {"http", "https"} or not split.hostname:
            raise ValueError("base_url must be an absolute HTTP(S) URL")
        if split.username is not None or split.password is not None or split.query or split.fragment:
            raise ValueError("base_url cannot contain credentials, a query, or a fragment")
        if not api_key or "\r" in api_key or "\n" in api_key:
            raise ValueError("api_key must be a non-empty single-line value")
        if isinstance(max_retries, bool) or not isinstance(max_retries, int) or max_retries < 0:
            raise ValueError("max_retries must be a non-negative integer")
        self._api_key = api_key
        self._max_retries = max_retries
        self._retry_backoff = _finite_number(retry_backoff, "retry_backoff", minimum=0)
        self._max_retry_delay = _finite_number(max_retry_delay, "max_retry_delay", minimum=0)
        self._client = httpx.Client(
            base_url=base_url.rstrip("/") + "/",
            headers={"X-API-Key": api_key, "User-Agent": "sf-hackathon-client/0.4.9"},
            timeout=timeout,
            follow_redirects=False,
            transport=transport,
        )

    def __enter__(self) -> GameClient:
        return self

    def __exit__(self, *_: object) -> None:
        self.close()

    def close(self) -> None:
        self._client.close()

    def get_team(self) -> dict[str, Any]:
        """Read your team identity and read-only status."""
        return self._request("GET", "api/team")

    def get_game_status(self) -> dict[str, Any]:
        """Read the active game, current round, server time and deadline."""
        return self._request("GET", "api/game/status")

    def get_round_brief(self, round_id: UUID | str) -> dict[str, Any]:
        """Read a released brief, retrying briefly while it is being prepared."""
        return self._request(
            "GET", "api/game/brief", params=_round_params(round_id), retry_not_ready=True
        )

    def get_results(self, round_id: UUID | str) -> dict[str, Any]:
        """Read released market results for a round."""
        return self._request("GET", "api/game/results", params=_round_params(round_id))

    def get_leaderboard(
        self, *, limit: int = 100, offset: int = 0, reference_round_id: UUID | str | None = None
    ) -> dict[str, Any]:
        """Read public PnL standings, including the frozen snapshot near the end."""
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 100:
            raise ValueError("limit must be an integer between 1 and 100")
        if isinstance(offset, bool) or not isinstance(offset, int) or offset < 0:
            raise ValueError("offset must be a non-negative integer")
        params = {"limit": limit, "offset": offset}
        if reference_round_id is not None:
            params["reference_round_id"] = _id(reference_round_id, "reference_round_id")
        return self._request("GET", "api/game/leaderboard", params=params)

    def get_score(self, *, reference_round_id: UUID | str | None = None) -> dict[str, Any]:
        """Read your released PnL and rank. Rank is null during the scoreboard freeze."""
        params = None
        if reference_round_id is not None:
            params = {"reference_round_id": _id(reference_round_id, "reference_round_id")}
        return self._request("GET", "api/game/score", params=params)

    def get_round_data(
        self,
        *,
        delivery_from: date | None = None,
        delivery_to: date | None = None,
    ) -> dict[str, Any]:
        """Read the active game's latest released data for at most three dates.

        ``delivery_from`` is inclusive and ``delivery_to`` is exclusive. Supply
        both bounds or neither. Pending outcomes remain null; a finished game
        automatically returns its final released view.
        """
        if (delivery_from is None) != (delivery_to is None):
            raise ValueError("delivery_from and delivery_to must be supplied together")
        params = {}
        if delivery_from is not None and delivery_to is not None:
            params["delivery_from"] = _date_value(delivery_from, "delivery_from")
            params["delivery_to"] = _date_value(delivery_to, "delivery_to")
        return self._request("GET", "api/game/data", params=params, retry_not_ready=True)

    def get_day_ahead_curves(
        self,
        *,
        delivery_from: date | None = None,
        delivery_to: date | None = None,
    ) -> dict[str, Any]:
        """Read one day's released day-ahead supply and demand curves for the active game.

        Supply both half-open date bounds or neither. Defaults to the latest
        published round's day once settled, otherwise the preceding day.
        Products contain parallel price, cumulative supply and demand lists,
        including every team's orders. Final views are selected automatically.
        """
        return self._get_feed("day-ahead-curves", delivery_from=delivery_from, delivery_to=delivery_to)

    def get_forecasts(
        self,
        *,
        delivery_from: date | None = None,
        delivery_to: date | None = None,
    ) -> dict[str, Any]:
        """Read generation and inflexible-load runs released for the active game.

        ``technology`` distinguishes solar, wind and load. All retain their
        provider and issue timestamps; values are MW at the delivery resolution.
        """
        return self._get_feed("forecasts", delivery_from=delivery_from, delivery_to=delivery_to)

    def get_outage_notices(
        self,
        *,
        delivery_from: date | None = None,
        delivery_to: date | None = None,
    ) -> dict[str, Any]:
        """Read every published revision of outage events affecting the date window."""
        return self._get_feed("outage-notices", delivery_from=delivery_from, delivery_to=delivery_to)

    def get_commodity_quotes(
        self,
        *,
        delivery_from: date | None = None,
        delivery_to: date | None = None,
    ) -> dict[str, Any]:
        """Read released commodity quotes for the active game, filtered by maturity date."""
        return self._get_feed("commodity-quotes", delivery_from=delivery_from, delivery_to=delivery_to)

    def get_commodity_curve(
        self,
        commodity: str,
        *,
        delivery_from: date | None = None,
        delivery_to: date | None = None,
    ) -> dict[str, Any]:
        """Read one commodity's latest released curve for the active game.

        Use gas, coal or co2. By default the maturity window covers 365 UTC
        dates from the latest released delivery day. Supply both bounds for a shorter
        window. Only one quote run is returned; missing maturities stay absent.
        """
        if commodity not in ("gas", "coal", "co2"):
            raise ValueError("commodity must be gas, coal or co2")
        return self._get_feed(
            "commodity-curves",
            commodity=commodity,
            delivery_from=delivery_from,
            delivery_to=delivery_to,
        )

    def _get_feed(
        self,
        feed: str,
        *,
        delivery_from: date | None,
        delivery_to: date | None,
        commodity: str | None = None,
    ) -> dict[str, Any]:
        if (delivery_from is None) != (delivery_to is None):
            raise ValueError("delivery_from and delivery_to must be supplied together")
        params = {}
        if delivery_from is not None and delivery_to is not None:
            params = {
                "delivery_from": _date_value(delivery_from, "delivery_from"),
                "delivery_to": _date_value(delivery_to, "delivery_to"),
            }
        if commodity is not None:
            params["commodity"] = commodity
        return self._request("GET", f"api/game/{feed}", params=params, retry_not_ready=True)

    def get_datasets(self) -> dict[str, Any]:
        """Read the active game's released historical archive link.

        Fetch the archive with a separate HTTP client without the game API key.
        A refresh refers to whichever game is active; callers must check its game
        identity and archive checksum before using a renewed link.
        """
        return self._request("GET", "api/datasets")

    def get_orders(self, round_id: UUID | str) -> dict[str, Any]:
        """Read your accepted order book and revision for this round."""
        return self._request("GET", "api/game/orders", params=_round_params(round_id))

    def submit_orders(
        self,
        round_id: UUID | str,
        submission: SubmissionRequest,
    ) -> dict[str, Any]:
        """Replace your entire book; an empty order tuple withdraws all orders."""
        if not isinstance(submission, SubmissionRequest):
            raise TypeError("submission must be a SubmissionRequest")
        return self._request(
            "PUT", "api/game/orders", params=_round_params(round_id), json=submission.to_json()
        )

    def get_team_results(self, round_id: UUID | str) -> dict[str, Any]:
        """Read your round results; unreleased prices and PnL remain null."""
        return self._request("GET", "api/game/team-results", params=_round_params(round_id))

    def get_recoveries(self, *, reference_round_id: UUID | str | None = None) -> dict[str, Any]:
        """Read voided ranges; optionally pin a previous game by one of its rounds."""
        params = None
        if reference_round_id is not None:
            params = {"reference_round_id": _id(reference_round_id, "reference_round_id")}
        return self._request("GET", "api/game/recoveries", params=params)

    def _request(
        self,
        method: Literal["GET", "PUT"],
        path: str,
        *,
        json: dict[str, object] | None = None,
        params: dict[str, str] | None = None,
        retry_not_ready: bool = False,
    ) -> dict[str, Any]:
        last_transport_error: httpx.TransportError | None = None
        for attempt in range(self._max_retries + 1):
            try:
                response = self._client.request(method, path, json=json, params=params)
            except httpx.TransportError as error:
                last_transport_error = error
                if attempt >= self._max_retries:
                    break
                time.sleep(self._backoff(attempt, None))
                continue

            retry_after = _retry_after(response)
            code, detail, details = _error_detail(response)
            retryable = (response.status_code in _RETRYABLE_STATUS and code != "submission_limit_reached") or (
                retry_not_ready and response.status_code == 409 and code in {"round_not_ready", "feed_not_ready"}
            )
            if retryable and attempt < self._max_retries:
                time.sleep(self._backoff(attempt, retry_after))
                continue
            if response.is_redirect:
                raise APIError(
                    "Game API returned a redirect; credentials were not forwarded",
                    status_code=response.status_code,
                )
            if response.is_error:
                safe_detail = detail.replace(self._api_key, "<redacted>") if detail else "request failed"
                raise APIError(
                    f"Game API returned {response.status_code}: {safe_detail}",
                    status_code=response.status_code,
                    code=code,
                    retry_after=retry_after,
                    details=_redact(details, self._api_key),
                )
            try:
                payload = response.json()
            except ValueError as error:
                raise APIError("Game API returned invalid JSON", status_code=response.status_code) from error
            if not isinstance(payload, dict):
                raise APIError(
                    "Game API returned a JSON response that is not an object", status_code=response.status_code
                )
            return _decode(payload)
        raise APIError("Game API could not be reached after retries") from last_transport_error

    def _backoff(self, attempt: int, retry_after: float | None) -> float:
        if retry_after is not None:
            return min(retry_after, self._max_retry_delay)
        base = min(self._retry_backoff * (2**attempt), self._max_retry_delay)
        return min(random.uniform(base * 0.75, base * 1.25), self._max_retry_delay) if base else 0


def _id(value: UUID | str, name: str) -> str:
    try:
        return str(value if isinstance(value, UUID) else UUID(value))
    except (TypeError, ValueError, AttributeError) as error:
        raise ValueError(f"{name} must be a UUID") from error


def _round_params(round_id: UUID | str) -> dict[str, str]:
    return {"round_id": _id(round_id, "round_id")}


def _date_value(value: date, name: str) -> str:
    if not isinstance(value, date) or isinstance(value, datetime):
        raise TypeError(f"{name} must be a date")
    return value.isoformat()


def _retry_after(response: httpx.Response) -> float | None:
    value = response.headers.get("Retry-After")
    if not value:
        return None
    try:
        return max(0.0, float(value))
    except ValueError:
        try:
            parsed = parsedate_to_datetime(value)
            if parsed.tzinfo is None:
                parsed = parsed.replace(tzinfo=timezone.utc)
            return max(0.0, (parsed - datetime.now(timezone.utc)).total_seconds())
        except (TypeError, ValueError, OverflowError):
            return None


def _error_detail(response: httpx.Response) -> tuple[str | None, str | None, dict[str, Any] | None]:
    if not response.is_error:
        return None, None, None
    try:
        body = response.json()
    except ValueError:
        return None, response.reason_phrase, None
    detail = body.get("detail") if isinstance(body, dict) else None
    if isinstance(detail, dict):
        code = detail.get("code") if isinstance(detail.get("code"), str) else None
        message = detail.get("message") if isinstance(detail.get("message"), str) else code
        return code, message, detail
    if isinstance(detail, list):
        messages = []
        for item in detail[:3]:
            if not isinstance(item, dict) or not isinstance(item.get("msg"), str):
                continue
            location = item.get("loc")
            prefix = ".".join(str(part) for part in location) if isinstance(location, list) else "request"
            messages.append(f"{prefix}: {item['msg']}")
        return "validation_error", "; ".join(messages) or "request validation failed", None
    return None, detail if isinstance(detail, str) else response.reason_phrase, None


def _redact(value: Any, secret: str) -> Any:
    if isinstance(value, str):
        return value.replace(secret, "<redacted>")
    if isinstance(value, dict):
        return {_redact(key, secret): _redact(item, secret) for key, item in value.items()}
    if isinstance(value, list):
        return [_redact(item, secret) for item in value]
    return value


def _decode(value: Any, key: str | None = None) -> Any:
    if value is None:
        return None
    if isinstance(value, dict):
        # Unit metadata deliberately uses public field names as keys. Those
        # values are descriptions, not data values to parse as timestamps.
        if key == "units":
            return dict(value)
        return {name: _decode(item, name) for name, item in value.items()}
    if isinstance(value, list):
        if key == "products" and all(isinstance(item, dict) for item in value):
            return [_decode(item) for item in value]
        if key in {"products", "product_ends"}:
            return [_parse_datetime(item, key) for item in value]
        return [_decode(item, key) for item in value]
    if isinstance(value, str) and key in _DATETIME_FIELDS:
        return _parse_datetime(value, key)
    if isinstance(value, str) and key in _DATE_FIELDS:
        try:
            return date.fromisoformat(value)
        except ValueError as error:
            raise APIError(f"Game API returned an invalid {key}") from error
    return value


def _parse_datetime(value: Any, field_name: str) -> datetime:
    if not isinstance(value, str):
        raise APIError(f"Game API returned an invalid {field_name}")
    try:
        result = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as error:
        raise APIError(f"Game API returned an invalid {field_name}") from error
    if result.tzinfo is None or result.utcoffset() is None:
        raise APIError(f"Game API returned {field_name} without a timezone")
    return result
