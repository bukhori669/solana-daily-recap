"""Minimal CoinGecko API client with file caching, pacing and 429 backoff.

Works with the public keyless API, a Demo key (x-cg-demo-api-key) or a
Pro/Analyst key (x-cg-pro-api-key on pro-api.coingecko.com).
"""
from __future__ import annotations

import hashlib
import json
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from .config import Config


class CoinGeckoError(RuntimeError):
    pass


class CoinGeckoClient:
    def __init__(self, cfg: Config, verbose: bool = True):
        self.cfg = cfg
        self.verbose = verbose
        self._last_call = 0.0
        cfg.cache_dir.mkdir(parents=True, exist_ok=True)
        self.calls_made = 0
        self.cache_hits = 0

    def _cache_path(self, url: str) -> Path:
        return self.cfg.cache_dir / (hashlib.sha1(url.encode()).hexdigest() + ".json")

    def get(self, path: str, params: dict | None = None, ttl: int = 300):
        qs = ("?" + urllib.parse.urlencode(params)) if params else ""
        url = f"{self.cfg.cg_base}{path}{qs}"
        cp = self._cache_path(url)
        if ttl > 0 and cp.exists() and time.time() - cp.stat().st_mtime < ttl:
            self.cache_hits += 1
            if self.verbose:
                print(f"  cache  {path}")
            return json.loads(cp.read_text())

        headers = {"accept": "application/json", "user-agent": "solana-daily-recap/0.1"}
        headers.update(self.cfg.key_header)
        delay = 10.0
        for attempt in range(6):
            wait = self.cfg.min_interval_s - (time.time() - self._last_call)
            if wait > 0:
                time.sleep(wait)
            self._last_call = time.time()
            req = urllib.request.Request(url, headers=headers)
            try:
                with urllib.request.urlopen(req, timeout=60) as r:
                    body = r.read()
                self.calls_made += 1
                if self.verbose:
                    print(f"  GET    {path}")
                data = json.loads(body)
                cp.write_bytes(body)
                return data
            except urllib.error.HTTPError as e:
                if e.code == 429 or e.code >= 500:
                    ra = e.headers.get("retry-after")
                    sleep_for = float(ra) if ra and ra.isdigit() else delay
                    if self.verbose:
                        print(f"  {e.code} on {path}, retrying in {sleep_for:.0f}s")
                    time.sleep(sleep_for)
                    delay = min(delay * 2, 90)
                    continue
                raise CoinGeckoError(f"{e.code} {path}: {e.read()[:300]!r}") from e
            except urllib.error.URLError as e:
                if attempt < 5:
                    time.sleep(delay)
                    continue
                raise CoinGeckoError(f"network error {path}: {e}") from e
        raise CoinGeckoError(f"gave up on {path} after retries")
