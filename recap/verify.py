"""Re-derive the recap's numbers straight from the saved raw API responses.

Checks (1) every headline fact, (2) every mover row and its ranking, (3) the pool
aggregates, and (4) that every number printed in thread.txt is explained by a
value re-computed here from raw data. Writes verification.txt next to the raw files.
"""
from __future__ import annotations

import json
import re
import statistics
from datetime import datetime

from . import fmt
from .analyze import classify_excluded, parse_ts


def verify(cfg, date: str) -> bool:
    day = cfg.web_data_dir / date
    raw_dir = cfg.raw_dir / date
    recap = json.loads((day / "recap.json").read_text())
    thread = (day / "thread.txt").read_text()
    raw = {p.stem: json.loads(p.read_text()) for p in raw_dir.glob("*.json")}
    lines, fails = [], 0

    def check(label, ours, theirs, tol=1e-9):
        nonlocal fails
        ok = (ours == theirs) if not isinstance(ours, float) else abs(ours - theirs) <= tol * max(1, abs(theirs))
        fails += 0 if ok else 1
        lines.append(f"[{'OK ' if ok else 'BAD'}] {label}: recap={ours!r} raw={theirs!r}")
        return ok

    allowed: set[str] = set()

    def allow(*vals):
        for v in vals:
            allowed.add(v)

    mk = raw["markets"]["data"]
    sol = next(c for c in mk if c["id"] == "solana")
    g = raw["global"]["data"]["data"]
    ohlc = raw["sol_ohlc"]["data"]

    check("SOL price (markets.current_price)", recap["sol"]["price"], sol["current_price"])
    check("SOL 24h % (markets.price_change_percentage_24h)", recap["sol"]["change_24h"], sol["price_change_percentage_24h"])
    check("Total market cap USD (global.total_market_cap.usd)", recap["global"]["total_mcap_usd"], g["total_market_cap"]["usd"])
    check("Market cap 24h % (global.market_cap_change_percentage_24h_usd)", recap["global"]["mcap_change_24h"], g["market_cap_change_percentage_24h_usd"])
    check("BTC dominance (global.market_cap_percentage.btc)", recap["global"]["btc_dominance"], g["market_cap_percentage"]["btc"])
    hi, lo = max(r[2] for r in ohlc), min(r[3] for r in ohlc)
    check("SOL 24h high (max OHLC high)", recap["sol"]["ohlc_high"], hi)
    check("SOL 24h low (min OHLC low)", recap["sol"]["ohlc_low"], lo)
    rng = (hi - lo) / lo * 100
    allow(fmt.price(sol["current_price"]), fmt.pct(sol["price_change_percentage_24h"]),
          fmt.usd(g["total_market_cap"]["usd"]), fmt.pct(g["market_cap_change_percentage_24h_usd"]),
          f"{g['market_cap_percentage']['btc']:.1f}%", fmt.price(hi), fmt.price(lo), f"{rng:.1f}%",
          fmt.pts(sol["price_change_percentage_24h"] - g["market_cap_change_percentage_24h_usd"]))

    # breadth, recomputed with the documented filter
    uni = [c for c in mk if not classify_excluded(c, sol["current_price"])
           and c.get("price_change_percentage_24h") is not None and (c.get("total_volume") or 0) >= cfg.min_volume_usd]
    up = sum(1 for c in uni if c["price_change_percentage_24h"] > 0)
    down = sum(1 for c in uni if c["price_change_percentage_24h"] < 0)
    med = statistics.median(c["price_change_percentage_24h"] for c in uni)
    check("Liquid Solana coins counted", recap["ecosystem"]["universe_count"], len(uni))
    check("Coins up 24h", recap["ecosystem"]["up"], up)
    check("Coins down 24h", recap["ecosystem"]["down"], down)
    check("Median 24h move", recap["ecosystem"]["median_change"], med)
    allow(str(up), str(down), str(len(uni)), fmt.pct(med), f"({up/len(uni)*100:.0f}%)", f"{up/len(uni)*100:.0f}%")

    by_id = {c["id"]: c for c in mk}
    for side, rows in (("gainer", recap["gainers"]), ("loser", recap["losers"])):
        for x in rows:
            c = by_id[x["id"]]
            check(f"{side} {x['symbol']} price", x["price"], c["current_price"])
            check(f"{side} {x['symbol']} 24h %", x["change_24h"], c["price_change_percentage_24h"])
            check(f"{side} {x['symbol']} 24h volume >= min", (c["total_volume"] or 0) >= cfg.min_volume_usd, True)
            allow(fmt.pct(c["price_change_percentage_24h"]), fmt.price(c["current_price"]))
    ranked = sorted(uni, key=lambda c: c["price_change_percentage_24h"], reverse=True)
    check("Top 5 gainers are the 5 highest 24h moves", [x["id"] for x in recap["gainers"]], [c["id"] for c in ranked[:5]])
    check("Top 5 losers are the 5 lowest 24h moves", [x["id"] for x in recap["losers"]], [c["id"] for c in ranked[::-1][:5]])

    # pools
    gen = datetime.fromisoformat(recap["generated_at"])
    tp = raw["trending_pools"]["data"]["data"]
    check("Trending pools count", recap["trending"]["count"], len(tp))
    young = sum(1 for p in tp if (gen - parse_ts(p["attributes"]["pool_created_at"])).total_seconds() < 72 * 3600)
    check("Trending pools under 72h old", recap["trending"]["under_72h"], young)
    raw_pools = {p["attributes"]["address"]: p["attributes"] for p in tp}
    for p in recap["trending_pools"]:
        a = raw_pools[p["address"]]
        check(f"pool {p['name']} 24h volume", p["volume_h24"], float(a["volume_usd"]["h24"]))
    dexes: dict[str, int] = {}
    for p in tp:
        k = p["relationships"]["dex"]["data"]["id"]
        dexes[k] = dexes.get(k, 0) + 1
    check("Trending pools per DEX", recap["trending"]["dex_counts"], dict(sorted(dexes.items(), key=lambda kv: -kv[1])))
    np_ = raw["new_pools"]["data"]["data"]
    ts = sorted(parse_ts(p["attributes"]["pool_created_at"]) for p in np_)
    win = round((ts[-1] - ts[0]).total_seconds() / 60, 1)
    thin = sum(1 for p in np_ if float(p["attributes"]["reserve_in_usd"] or 0) < 10_000)
    check("New pools window (minutes)", recap["new_pools"]["window_minutes"], win)
    check("New pools under $10K liquidity", recap["new_pools"]["under_10k"], thin)
    allow(str(len(tp)), str(young), str(len(np_)), str(thin), str(max(dexes.values())))
    allow(str(round(win)), f"{win:.0f}")
    # gainer quality count
    small = sum(1 for x in recap["gainers"] if (by_id[x["id"]]["market_cap"] or 0) < 100e6)
    allow(str(small), str(5 - small))

    # every number in the thread must be explained
    static = {"3", "24h", "$10K", "$100M", "$100M+", "1", "5", "7d"}
    date_bits = set(re.findall(r"\d+", datetime.fromisoformat(date).strftime("%b %-d, %Y")))
    unexplained = []
    for post in thread.split("\n\n---\n\n"):
        body = re.sub(r"^\d+/ ", "", post.strip())  # thread markers like "3/"
        body = re.sub(r"https?://\S+", "", body)  # links (dashboard / Blink) carry no data
        for tok in re.findall(r"[(]?[+-]?[$]?\d[\d,]*(?:\.\d+)?[%KMBThd]?\+?[)]?", body):
            t = tok.strip("()").rstrip(",.")
            if t in allowed or t in static or t in date_bits:
                continue
            if t.endswith("h") or t.endswith("d"):
                continue
            unexplained.append(t)
    fails += len(unexplained)
    lines.append(f"[{'OK ' if not unexplained else 'BAD'}] thread numbers explained by raw data: "
                 f"{'all' if not unexplained else 'unexplained ' + ', '.join(unexplained)}")

    summary = f"{len(lines) - fails} checks passed, {fails} failed"
    report = "\n".join([f"Verification of {date} recap against raw CoinGecko responses in raw/{date}/",
                        f"generated_at {recap['generated_at']} · api plan {recap['api_plan']}", "", *lines, "", summary])
    (raw_dir / "verification.txt").write_text(report + "\n")
    (day / "verification.txt").write_text(report + "\n")
    print(report)
    return fails == 0
