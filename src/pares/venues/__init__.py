"""Venue factory: one place that knows how to build an adapter with its limits."""

from __future__ import annotations

from pares.config.models import RateLimitSpec, Settings
from pares.venues.base import HttpClient, Venue
from pares.venues.gate import GateVenue
from pares.venues.okx import OKXVenue
from pares.venues.ratelimit import TokenBucket


KNOWN_VENUES: tuple[str, ...] = ("okx", "gate")


def _bucket(settings: Settings, key: str, default: tuple[int, float]) -> TokenBucket:
    spec = settings.rate_limits.get(key) or RateLimitSpec(
        capacity=default[0], period_s=default[1]
    )
    return TokenBucket(spec.capacity, spec.period_s)


def build_venue(name: str, settings: Settings, http: HttpClient | None = None) -> Venue:
    client = http or HttpClient(settings.http)
    if name == "okx":
        return OKXVenue(
            client,
            _bucket(settings, "okx_candles", (20, 2.0)),
            _bucket(settings, "okx_funding", (10, 2.0)),
            _bucket(settings, "okx_instruments", (20, 2.0)),
        )
    if name == "gate":
        return GateVenue(client, _bucket(settings, "gate", (8, 1.0)))
    raise ValueError(f"unknown venue: {name}")
