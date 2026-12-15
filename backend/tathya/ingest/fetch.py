# TATHYA (c) 2026 Yugh Juneja. All rights reserved. Source: https://github.com/yugh88/tathya
"""Automated download of public exchange/SEBI filings. OFF by default.

The 14-Dec session was unclear on scraping (23:05 "If API is not, then yes", 23:16 "Is it allowed to scrape
data?" → "No…"), and NSE's terms of use prohibit automated access. So this stays off until AU confirms in writing
(docs/DECISIONS.md #27). Manual deal-pack import (ingest/dealpack.py) is the supported path.

Turning it on needs BOTH `fetch.exchange_auto: true` in config/tathya.yaml AND TATHYA_EXCHANGE_FETCH=on. Even then:
  * only hosts in `fetch.allow_hosts` (default: sebi.gov.in, bseindia.com; NSE is not listed);
  * robots.txt is read for every host and obeyed; unreadable robots.txt means no fetch;
  * HTTPS only, one request per `min_interval_s` per host, a size cap, and a generic User-Agent with no user data.
Fetched files land in a folder that is then imported as a deal pack, with URL and retrieval time recorded.
"""
from __future__ import annotations

import os
import pathlib
import time
import urllib.request
import urllib.robotparser
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import urlparse

USER_AGENT = "TATHYA-filings-fetcher/1.0"
DEFAULT_HOSTS = ("sebi.gov.in", "bseindia.com")
MAX_BYTES = 64 * 1024 * 1024


class FetchDisabled(RuntimeError):
    pass


class FetchRefused(RuntimeError):
    pass


def _host(url: str) -> str:
    return (urlparse(url).hostname or "").lower().removeprefix("www.")


@dataclass
class ExchangeFetcher:
    cfg: dict[str, Any] = field(default_factory=dict)
    robots_loader: Any = None   # injectable for tests: host -> RobotFileParser
    opener: Any = None          # injectable for tests: (url) -> bytes
    _last: dict[str, float] = field(default_factory=dict)
    _robots: dict[str, urllib.robotparser.RobotFileParser] = field(default_factory=dict)

    @property
    def enabled(self) -> bool:
        return bool(self.cfg.get("exchange_auto", False)) and os.environ.get("TATHYA_EXCHANGE_FETCH") == "on"

    @property
    def allow_hosts(self) -> tuple[str, ...]:
        return tuple(self.cfg.get("allow_hosts") or DEFAULT_HOSTS)

    def _robots_for(self, host: str) -> urllib.robotparser.RobotFileParser:
        if host not in self._robots:
            if self.robots_loader:
                self._robots[host] = self.robots_loader(host)
            else:
                rp = urllib.robotparser.RobotFileParser(f"https://{host}/robots.txt")
                rp.read()  # network errors raise: no robots.txt read → no fetch
                self._robots[host] = rp
        return self._robots[host]

    def check(self, url: str) -> None:
        """Raise unless this URL may be fetched now."""
        if not self.enabled:
            raise FetchDisabled("automated exchange fetching is OFF (config fetch.exchange_auto and "
                                "TATHYA_EXCHANGE_FETCH=on are both required); import the documents as a deal pack")
        u = urlparse(url)
        host = _host(url)
        if u.scheme != "https":
            raise FetchRefused("HTTPS only")
        if not any(host == h or host.endswith("." + h) for h in self.allow_hosts):
            raise FetchRefused(f"host {host} not in fetch.allow_hosts {list(self.allow_hosts)}")
        try:
            rp = self._robots_for(host)
        except Exception as e:  # noqa: BLE001
            raise FetchRefused(f"robots.txt for {host} could not be read ({e}); not fetching") from e
        if not rp.can_fetch(USER_AGENT, url):
            raise FetchRefused(f"robots.txt of {host} disallows {u.path}")

    def fetch(self, url: str, dest: pathlib.Path) -> pathlib.Path:
        self.check(url)
        host = _host(url)
        wait = float(self.cfg.get("min_interval_s", 5)) - (time.monotonic() - self._last.get(host, -1e9))
        if wait > 0:
            time.sleep(wait)
        self._last[host] = time.monotonic()
        if self.opener:
            data = self.opener(url)
        else:
            req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})  # noqa: S310 - https enforced in check()
            with urllib.request.urlopen(req, timeout=60) as r:  # noqa: S310 - https enforced above
                data = r.read(MAX_BYTES + 1)
        if len(data) > MAX_BYTES:
            raise FetchRefused("file larger than the size cap")
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(data)
        return dest
