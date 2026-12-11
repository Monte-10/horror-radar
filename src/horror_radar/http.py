"""A polite HTTP client: one User-Agent, a minimum gap per host, retries with backoff."""

from __future__ import annotations

import random
import threading
import time
from urllib.parse import urlsplit

import httpx

USER_AGENT = "horror-radar/0.1 (+https://github.com/Monte-10/horror-radar)"

# Seconds between two requests to the same host. SteamSpy asks for at most 1 request per
# second; the store has no published limit, so we stay well under anything a person would do.
MIN_INTERVAL = {
    "steamspy.com": 1.1,
    "steamcharts.com": 2.0,
    "store.steampowered.com": 1.5,
    "api.steampowered.com": 0.05,
    "www.googleapis.com": 0.2,
}

RETRY_STATUS = {429, 500, 502, 503, 504}


class FetchError(RuntimeError):
    pass


class Client:
    def __init__(self, timeout: float = 30.0, retries: int = 4, backoff: float = 2.0):
        self._http = httpx.Client(
            headers={"User-Agent": USER_AGENT},
            timeout=timeout,
            follow_redirects=False,
        )
        self._retries = retries
        self._backoff = backoff
        self._lock = threading.Lock()
        self._next_slot: dict[str, float] = {}

    def close(self) -> None:
        self._http.close()

    def __enter__(self) -> Client:
        return self

    def __exit__(self, *exc) -> None:
        self.close()

    def _wait_turn(self, host: str) -> None:
        gap = MIN_INTERVAL.get(host, 1.0)
        with self._lock:
            now = time.monotonic()
            slot = max(now, self._next_slot.get(host, now))
            self._next_slot[host] = slot + gap
        if slot > now:
            time.sleep(slot - now)

    def get_json(
        self, url: str, params: dict | None = None, accept=(200,), headers: dict | None = None
    ) -> object:
        """GET and decode JSON. `accept` lists statuses whose body is a real answer (the
        players endpoint says "no data" with a 404 and a JSON body). Secrets go in `headers`,
        never in `params`, so they can't end up in a URL or an error message."""
        host = urlsplit(url).hostname or ""
        last: Exception | None = None
        for attempt in range(self._retries + 1):
            self._wait_turn(host)
            try:
                resp = self._http.get(url, params=params, headers=headers)
            except httpx.TransportError as e:
                last = e
            else:
                if resp.status_code in accept:
                    try:
                        return resp.json()
                    except ValueError as e:
                        last = FetchError(f"{url}: body is not JSON ({e})")
                elif resp.status_code in RETRY_STATUS:
                    last = FetchError(f"{url}: HTTP {resp.status_code}")
                else:
                    # 3xx/4xx other than 429 will not get better by retrying.
                    raise FetchError(f"{url}: HTTP {resp.status_code}")
            if attempt < self._retries:
                time.sleep(self._backoff * 2**attempt + random.uniform(0, 1))
        raise FetchError(f"{url}: gave up after {self._retries + 1} attempts: {last}")
