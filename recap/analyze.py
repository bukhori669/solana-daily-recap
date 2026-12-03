"""Turn raw CoinGecko responses into facts and rule-based plain-English insights.

Everything here is deterministic: the same raw files always give the same recap.
"""
from __future__ import annotations

import re
import statistics
from datetime import datetime, timezone

from . import fmt

STABLE_RE = re.compile(r"usd|eur|stable|dai$|^syrup", re.I)


def _f(x):
    try:
        return float(x) if x is not None else None
    except (TypeError, ValueError):
        return None


def classify_excluded(c: dict, sol_price: float) -> str | None:
    """Why a coin is excluded from breadth/movers, or None if it counts."""
    p = c.get("current_price") or 0
    sym, name = (c.get("symbol") or ""), (c.get("name") or "")
    if STABLE_RE.search(sym) or STABLE_RE.search(name) or 0.97 <= p <= 1.03:
        return "stablecoin or dollar-pegged"
    if "btc" in sym.lower() and p > 1000:
        return "wrapped BTC"
    if sym.lower().endswith("sol") and sol_price and 0.9 <= p / sol_price <= 1.6:
        return "SOL wrapper or liquid-staking token"
    return None


def parse_ts(s: str | None):
    if not s:
        return None
    return datetime.fromisoformat(s.replace("Z", "+00:00"))


def pool_row(p: dict, now: datetime) -> dict:
    a = p["attributes"]
    created = parse_ts(a.get("pool_created_at"))
    tx = (a.get("transactions") or {}).get("h24") or {}
    dex = (((p.get("relationships") or {}).get("dex") or {}).get("data") or {}).get("id")
    return {
        "name": a.get("name"),
        "address": a.get("address"),
        "dex": dex,
        "base_symbol": (a.get("name") or "").split(" / ")[0].strip(),
        "price_usd": _f(a.get("base_token_price_usd")),
        "price_change_h24": _f((a.get("price_change_percentage") or {}).get("h24")),
        "volume_h24": _f((a.get("volume_usd") or {}).get("h24")),
        "reserve_usd": _f(a.get("reserve_in_usd")),
        "fdv_usd": _f(a.get("fdv_usd")),
        "created_at": a.get("pool_created_at"),
        "age_hours": round((now - created).total_seconds() / 3600, 2) if created else None,
        "buys_h24": tx.get("buys"),
        "sells_h24": tx.get("sells"),
        "url": f"https://www.geckoterminal.com/solana/pools/{a.get('address')}",
    }


def build_facts(raw: dict, min_volume_usd: float) -> dict:
    now = datetime.now(timezone.utc)
    g = raw["global"]["data"]["data"]
    markets = raw["markets"]["data"]
    sol = next(c for c in markets if c["id"] == "solana")
    sol_price = sol["current_price"]

    # ---- SOL ----
    ohlc = raw["sol_ohlc"]["data"]
    hi = max(r[2] for r in ohlc)
    lo = min(r[3] for r in ohlc)
    sol_f = {
        "price": sol_price,
        "change_24h": sol["price_change_percentage_24h"],
        "change_7d": sol.get("price_change_percentage_7d_in_currency"),
        "volume_24h": sol["total_volume"],
        "market_cap": sol["market_cap"],
        "market_cap_rank": sol.get("market_cap_rank"),
        "ohlc": ohlc,
        "ohlc_high": hi,
        "ohlc_low": lo,
        "ohlc_range_pct": (hi - lo) / lo * 100,
        "ohlc_open": ohlc[0][1],
        "ohlc_close": ohlc[-1][4],
        "ohlc_from": ohlc[0][0],
        "ohlc_to": ohlc[-1][0],
    }

    # ---- global ----
    glob = {
        "total_mcap_usd": g["total_market_cap"]["usd"],
        "total_volume_usd": g["total_volume"]["usd"],
        "mcap_change_24h": g["market_cap_change_percentage_24h_usd"],
        "btc_dominance": g["market_cap_percentage"].get("btc"),
        "sol_dominance": g["market_cap_percentage"].get("sol"),
        "updated_at": g.get("updated_at"),
    }

    # ---- ecosystem universe ----
    excluded, universe = {}, []
    for c in markets:
        why = classify_excluded(c, sol_price)
        if why:
            excluded[c["id"]] = why
            continue
        if c.get("price_change_percentage_24h") is None:
            continue
        if (c.get("total_volume") or 0) < min_volume_usd:
            continue
        universe.append(c)
    changes = [c["price_change_percentage_24h"] for c in universe]
    up = sum(1 for x in changes if x > 0)
    down = sum(1 for x in changes if x < 0)

    def mover(c):
        return {
            "id": c["id"], "symbol": c["symbol"].upper(), "name": c["name"],
            "image": c.get("image"), "price": c["current_price"],
            "change_24h": c["price_change_percentage_24h"],
            "change_7d": c.get("price_change_percentage_7d_in_currency"),
            "volume_24h": c["total_volume"], "market_cap": c["market_cap"],
            "market_cap_rank": c.get("market_cap_rank"),
        }

    srt = sorted(universe, key=lambda c: c["price_change_percentage_24h"], reverse=True)
    gainers = [mover(c) for c in srt[:5]]
    losers = [mover(c) for c in srt[::-1][:5]]

    eco = {
        "listed": len(markets),
        "universe_count": len(universe),
        "up": up,
        "down": down,
        "pct_up": up / len(universe) * 100 if universe else 0,
        "median_change": statistics.median(changes) if changes else 0,
        "volume_sum": sum(c["total_volume"] or 0 for c in markets),
        "mcap_sum": sum(c["market_cap"] or 0 for c in markets),
        "excluded_count": len(excluded),
        "min_volume_usd": min_volume_usd,
        "filters": (f"CoinGecko solana-ecosystem category, top {len(markets)} by market cap, "
                    f"24h volume of at least {fmt.usd(min_volume_usd)}, excluding stablecoins, "
                    f"wrapped BTC and SOL liquid-staking tokens"),
    }

    # ---- onchain pools ----
    tp = [pool_row(p, now) for p in raw["trending_pools"]["data"]["data"]]
    npools = [pool_row(p, now) for p in raw["new_pools"]["data"]["data"]]
    dex_counts: dict[str, int] = {}
    for p in tp:
        dex_counts[p["dex"]] = dex_counts.get(p["dex"], 0) + 1
    buys = sum(p["buys_h24"] or 0 for p in tp)
    sells = sum(p["sells_h24"] or 0 for p in tp)
    trending = {
        "count": len(tp),
        "volume_h24_sum": sum(p["volume_h24"] or 0 for p in tp),
        "under_72h": sum(1 for p in tp if p["age_hours"] is not None and p["age_hours"] < 72),
        "buys_h24": buys,
        "sells_h24": sells,
        "buy_share": buys / (buys + sells) * 100 if buys + sells else None,
        "dex_counts": dict(sorted(dex_counts.items(), key=lambda kv: -kv[1])),
        "top_by_volume": sorted(tp, key=lambda p: p["volume_h24"] or 0, reverse=True)[:5],
    }
    created = sorted(parse_ts(p["created_at"]) for p in npools if p["created_at"])
    reserves = [p["reserve_usd"] or 0 for p in npools]
    new = {
        "count": len(npools),
        "window_minutes": round((created[-1] - created[0]).total_seconds() / 60, 1) if len(created) > 1 else None,
        "newest_at": created[-1].isoformat() if created else None,
        "oldest_at": created[0].isoformat() if created else None,
        "median_reserve": statistics.median(reserves) if reserves else None,
        "under_10k": sum(1 for r in reserves if r < 10_000),
        "dex_counts": {},
        "deepest": sorted(npools, key=lambda p: p["reserve_usd"] or 0, reverse=True)[:3],
    }
    for p in npools:
        new["dex_counts"][p["dex"]] = new["dex_counts"].get(p["dex"], 0) + 1

    # ---- mint map for wallet personalisation ----
    plat = {c["id"]: (c.get("platforms") or {}).get("solana") for c in raw["coins_list"]["data"]}
    mint_map = {}
    for c in markets:
        mint = plat.get(c["id"])
        if mint:
            mint_map[mint] = {"id": c["id"], "symbol": c["symbol"].upper(), "name": c["name"],
                              "price": c["current_price"], "change_24h": c["price_change_percentage_24h"],
                              "image": c.get("image")}
    # Native SOL (wrapped SOL mint) always maps to SOL's market row.
    mint_map["So11111111111111111111111111111111111111112"] = {
        "id": "solana", "symbol": "SOL", "name": "Solana", "price": sol_price,
        "change_24h": sol["price_change_percentage_24h"], "image": sol.get("image")}

    return {"sol": sol_f, "global": glob, "ecosystem": eco, "gainers": gainers, "losers": losers,
            "trending": trending, "trending_pools": tp, "new_pools": new, "mint_map": mint_map,
            "excluded": excluded}


DEX_NAMES = {"pumpswap": "PumpSwap", "raydium": "Raydium", "meteora": "Meteora", "orca": "Orca",
             "raydium-clmm": "Raydium CLMM", "meteora-dbc": "Meteora DBC", "pump-fun": "Pump.fun"}


def _minutes(m: float) -> str:
    if m < 1:
        return "under a minute"
    if m < 1.5:
        return "about 1 minute"
    if m < 120:
        return f"{m:.0f} minutes"
    return f"{m/60:.1f} hours"


def build_insights(f: dict) -> list[dict]:
    """Rule-based 'what it means' layer. Each insight cites the facts it uses."""
    s, g, e, t, n = f["sol"], f["global"], f["ecosystem"], f["trending"], f["new_pools"]
    out = []

    diff = s["change_24h"] - g["mcap_change_24h"]
    both = f"({fmt.pct(s['change_24h'])} vs {fmt.pct(g['mcap_change_24h'])} for total crypto market cap)"
    if diff > 1 and s["change_24h"] < 0:
        tone = (f"SOL fell, but {fmt.pts(diff)} points less than the whole crypto market {both}. "
                "Solana is holding up better than the market today.")
    elif diff > 1:
        tone = (f"SOL beat the whole crypto market by {fmt.pts(diff)} points in 24h {both}. "
                "Money is leaning toward Solana today.")
    elif diff < -1 and s["change_24h"] > 0:
        tone = (f"SOL rose, but {fmt.pts(diff)} points less than the whole crypto market {both}. "
                "Solana is trailing the market today.")
    elif diff < -1:
        tone = (f"SOL lagged the whole crypto market by {fmt.pts(diff)} points in 24h {both}. "
                "Solana is weaker than the market today, not just moving with it.")
    else:
        tone = (f"SOL moved in line with the whole crypto market {both}. "
                "Today's move is market wide, not a Solana specific story.")
    out.append({"id": "sol_vs_market", "title": "SOL vs the market", "text": tone,
                "short": tone.split(". ")[-1].rstrip(".")})

    pu = e["pct_up"]
    if pu >= 60:
        b = "Broad rally: the strength is spread out, not one lucky token."
    elif pu <= 40:
        b = "More losers than winners, so even good picks had a headwind today."
    else:
        b = "Mixed day: close to half up, half down. Picking matters more than the trend today."
    out.append({"id": "breadth", "title": "How wide was the move",
                "text": f"{e['up']} of {e['universe_count']} liquid Solana coins rose ({pu:.0f}%), "
                        f"median move {fmt.pct(e['median_change'])}. {b}",
                "short": ("Breadth is strong" if pu >= 60 else ("Breadth is weak: " + f"{e['down']} of {e['universe_count']} liquid coins fell" if pu <= 40 else "Breadth is mixed"))})

    small = [x for x in f["gainers"] if (x["market_cap"] or 0) < 100e6]
    if f["gainers"]:
        top = f["gainers"][0]
        if len(small) >= 3:
            gt = (("All 5" if len(small) == 5 else f"{len(small)} of the 5") + " top gainers are under $100M market cap. "
                  "Small caps swing hard both ways, so treat big green numbers with care.")
        else:
            gt = (f"{5 - len(small)} of the 5 top gainers are $100M+ market cap. "
                  "Gains are showing up in larger, more liquid names.")
        out.append({"id": "gainer_quality", "title": "Who is leading",
                    "text": f"Top gainer {top['symbol']} {fmt.pct(top['change_24h'])}. {gt}",
                    "short": ("The biggest pumps are small caps, so size positions with care" if len(small) >= 3
                              else "Leadership comes from larger, more liquid names")})

    r = s["ohlc_range_pct"]
    mood = "a calm session" if r < 3 else ("a normal session" if r < 7 else "a volatile session")
    out.append({"id": "sol_range", "title": "SOL intraday range",
                "text": f"SOL traded between {fmt.price(s['ohlc_low'])} and {fmt.price(s['ohlc_high'])}, "
                        f"a {r:.1f}% range: {mood}.",
                "short": f"SOL had {mood} ({r:.1f}% high to low)"})

    if t["count"]:
        fresh = t["under_72h"]
        lean = ("Attention is on brand new launches, which carry the most risk."
                if fresh >= t["count"] / 2 else
                "Most of the attention is on pools that have been around for a while.")
        bs = t["buy_share"]
        side = ""
        if bs is not None:
            side = (f" Buys made up {bs:.0f}% of their 24h trades"
                    + (", so buyers are in control." if bs >= 55 else
                       (", so sellers are in control." if bs <= 45 else ", fairly balanced.")))
        top_dex, top_n = next(iter(t["dex_counts"].items()))
        out.append({"id": "trending", "title": "Onchain attention",
                    "text": f"{fresh} of the {t['count']} trending Solana pools are under 3 days old. {lean}"
                            f" {DEX_NAMES.get(top_dex, top_dex)} hosts {top_n} of the {t['count']}.{side}",
                    "short": ("Onchain attention is on fresh launches" if fresh >= t["count"] / 2
                              else "Onchain attention is on established pools"),
                    "top_dex": DEX_NAMES.get(top_dex, top_dex), "top_dex_count": top_n})

    if n["count"] and n["window_minutes"] is not None:
        thin = n["under_10k"]
        out.append({"id": "new_pools", "title": "New pool flood",
                    "text": f"The {n['count']} newest Solana pools appeared in {_minutes(n['window_minutes'])}, "
                            f"and {thin} of them hold under $10K of liquidity. "
                            "Thin pools are easy to push around, so most fresh launches are lottery tickets.",
                    "short": f"New pools keep coming fast and {thin} of {n['count']} are thin, so be picky"})
    return out
