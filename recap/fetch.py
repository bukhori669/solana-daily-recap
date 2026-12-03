"""Fetch every CoinGecko dataset the recap needs and save the raw responses."""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from .cg_client import CoinGeckoClient
from .config import Config

CATEGORY = "solana-ecosystem"
NETWORK = "solana"


def fetch_all(cfg: Config, raw_dir: Path, verbose: bool = True) -> dict:
    """Returns {name: {"endpoint": str, "fetched_at": iso, "data": json}}."""
    cg = CoinGeckoClient(cfg, verbose=verbose)
    keyed = bool(cfg.cg_key)
    jobs = [
        ("global", "/global", None, 300),
        ("markets", "/coins/markets", {
            "vs_currency": "usd", "category": CATEGORY, "order": "market_cap_desc",
            "per_page": 250, "page": 1, "sparkline": "false",
            "price_change_percentage": "24h,7d"}, 300),
        ("sol_ohlc", "/coins/solana/ohlc", {"vs_currency": "usd", "days": 1}, 600),
        # include= is only allowed with a key; keyless still returns pools + dex ids.
        ("trending_pools", f"/onchain/networks/{NETWORK}/trending_pools",
         {"include": "base_token,dex", "duration": "24h"} if keyed else None, 300),
        ("new_pools", f"/onchain/networks/{NETWORK}/new_pools",
         {"include": "base_token,dex"} if keyed else None, 300),
        ("coins_list", "/coins/list", {"include_platform": "true"}, 86400),
    ]
    out = {}
    raw_dir.mkdir(parents=True, exist_ok=True)
    for name, path, params, ttl in jobs:
        data = cg.get(path, params, ttl=ttl)
        fetched = datetime.now(timezone.utc).isoformat(timespec="seconds")
        endpoint = path + (("?" + "&".join(f"{k}={v}" for k, v in params.items())) if params else "")
        out[name] = {"endpoint": endpoint, "fetched_at": fetched, "data": data}

    # coins_list is ~4 MB; keep only the rows for coins in today's markets list.
    ids = {c["id"] for c in out["markets"]["data"]}
    out["coins_list"]["data"] = [c for c in out["coins_list"]["data"] if c["id"] in ids]
    out["coins_list"]["note"] = "filtered to ids present in raw/markets.json"

    for name, payload in out.items():
        (raw_dir / f"{name}.json").write_text(json.dumps(payload, indent=1))
    if verbose:
        print(f"  {cg.calls_made} API calls, {cg.cache_hits} cache hits ({cfg.plan_label})")
    return out
