import httpx
import pytest

from pares.config.models import HttpSettings
from pares.venues.base import HttpClient, VenueError


class _FakeClient:
    def __init__(self, status: int) -> None:
        self.status = status
        self.calls = 0

    def get(self, url: str, params: dict[str, str] | None = None) -> httpx.Response:
        self.calls += 1
        return httpx.Response(
            self.status,
            json={"message": "from time exceeds 180-day limit"},
            request=httpx.Request("GET", url),
        )


def test_client_errors_are_not_retried_and_the_message_survives() -> None:
    client = HttpClient(HttpSettings(max_retries=4))
    fake = _FakeClient(400)
    client._client = fake  # type: ignore[assignment]

    with pytest.raises(VenueError) as error:
        client.get_json("https://example.test/funding")

    assert fake.calls == 1, "a 400 is a request bug, not a transient failure"
    assert "180-day limit" in str(error.value)


def test_transient_errors_are_retried(monkeypatch: pytest.MonkeyPatch) -> None:
    client = HttpClient(HttpSettings(max_retries=2))
    fake = _FakeClient(503)
    client._client = fake  # type: ignore[assignment]
    monkeypatch.setattr("pares.venues.base.time.sleep", lambda _: None)

    with pytest.raises(VenueError):
        client.get_json("https://example.test/candles")

    assert fake.calls == 3
