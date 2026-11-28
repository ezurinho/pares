"""HTTP client with retries and the venue-facing protocol."""

from __future__ import annotations

import time
from typing import Any, Protocol

import httpx

from pares.config.models import HttpSettings
from pares.domain.types import Bar, FundingRate, Instrument, Market


class VenueError(RuntimeError):
    def __init__(self, message: str, *, code: str | None = None) -> None:
        super().__init__(message)
        self.code = code


class HttpClient:
    """Thin synchronous wrapper: retries transient failures, never hides them."""

    RETRY_STATUS = frozenset({408, 425, 429, 500, 502, 503, 504})

    def __init__(self, settings: HttpSettings) -> None:
        self._retries = settings.max_retries
        self._client = httpx.Client(
            timeout=settings.timeout_s,
            headers={"User-Agent": settings.user_agent, "Accept": "application/json"},
            follow_redirects=True,
        )

    def close(self) -> None:
        self._client.close()

    def __enter__(self) -> "HttpClient":
        return self

    def __exit__(self, *exc_info: object) -> None:
        self.close()

    def get_json(self, url: str, params: dict[str, str] | None = None) -> Any:
        last_error: Exception | None = None
        for attempt in range(self._retries + 1):
            try:
                response = self._client.get(url, params=params)
                if response.status_code in self.RETRY_STATUS:
                    last_error = VenueError(
                        f"HTTP {response.status_code} from {url}", code=str(response.status_code)
                    )
                else:
                    response.raise_for_status()
                    return response.json()
            except httpx.HTTPStatusError as exc:
                # A 4xx is a bug in our request, not a transient failure: retrying
                # it five times only hides the venue's own error message.
                if exc.response.status_code not in self.RETRY_STATUS:
                    detail = exc.response.text[:200]
                    raise VenueError(
                        f"HTTP {exc.response.status_code} from {url}: {detail}",
                        code=str(exc.response.status_code),
                    ) from exc
                last_error = exc
            except (httpx.TransportError, ValueError) as exc:
                last_error = exc
            if attempt < self._retries:
                time.sleep(min(0.5 * 2**attempt, 8.0))
        raise VenueError(f"GET {url} failed after {self._retries + 1} attempts: {last_error}")


class Venue(Protocol):
    name: str

    def instruments(self, market: Market) -> list[Instrument]: ...

    def candles(
        self,
        *,
        inst_id: str,
        symbol: str,
        market: Market,
        timeframe: str,
        start_ms: int,
        end_ms: int,
    ) -> list[Bar]: ...

    def funding(
        self,
        *,
        inst_id: str,
        symbol: str,
        start_ms: int,
        end_ms: int,
    ) -> list[FundingRate]: ...


def last_closed_open(now_ms: int, timeframe_ms: int) -> int:
    """Open timestamp of the newest candle that is fully closed at ``now_ms``."""
    return (now_ms // timeframe_ms) * timeframe_ms - timeframe_ms
