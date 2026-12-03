"""Build a 5 to 7 post X thread from facts + insights (deterministic)."""
from __future__ import annotations

import re
import urllib.parse
from datetime import datetime

from . import fmt

LIMIT = 280
URL = re.compile(r"https?://\S+")


def xlen(text: str) -> int:
    """Length as X counts it: every link is shortened to 23 characters (t.co)."""
    return len(URL.sub("x" * 23, text))


def blink_url(site_url: str, date: str) -> str:
    """dial.to Blink link for the 'Stamp today's recap' Solana Action."""
    action = f"{site_url.rstrip('/')}/api/actions/stamp?date={date}"
    return "https://dial.to/?action=" + urllib.parse.quote("solana-action:" + action, safe="")


def _fit(lines: list[str], head: str = "", tail: str = "") -> str:
    """Join lines, dropping trailing list lines until the post fits 280 chars."""
    body = list(lines)
    while True:
        txt = "\n".join(([head] if head else []) + body + ([tail] if tail else []))
        if xlen(txt) <= LIMIT or len(body) <= 1:
            return txt
        body.pop()


def build_thread(f: dict, insights: list[dict], date_str: str, site_url: str = "") -> list[str]:
    s, g, e, t, n = f["sol"], f["global"], f["ecosystem"], f["trending"], f["new_pools"]
    ins = {i["id"]: i["text"] for i in insights}
    d = datetime.fromisoformat(date_str).strftime("%b %-d, %Y")
    posts = []

    posts.append(
        f"Solana daily recap, {d} 🧵\n\n"
        f"SOL {fmt.price(s['price'])} ({fmt.pct(s['change_24h'])} 24h)\n"
        f"Crypto market cap {fmt.usd(g['total_mcap_usd'])} ({fmt.pct(g['mcap_change_24h'])})\n"
        f"{e['up']} of {e['universe_count']} liquid Solana coins finished green\n\n"
        "What the numbers say 👇")

    posts.append(_fit([
        "1/ The backdrop",
        "",
        ins["sol_vs_market"],
        "",
        f"BTC dominance sits at {g['btc_dominance']:.1f}%.",
    ]))

    posts.append(_fit([
        "2/ Breadth",
        "",
        ins["breadth"],
    ]))

    lines = ["3/ Top Solana gainers (24h)", ""]
    lines += [f"{x['symbol']} {fmt.pct(x['change_24h'])} at {fmt.price(x['price'])}" for x in f["gainers"]]
    posts.append(_fit(lines, tail="\n" + ins.get("gainer_quality", "").split(". ", 1)[-1]))

    lines = ["4/ Biggest Solana losers (24h)", ""]
    lines += [f"{x['symbol']} {fmt.pct(x['change_24h'])} at {fmt.price(x['price'])}" for x in f["losers"]]
    posts.append(_fit(lines))

    by = {i["id"]: i for i in insights}
    on = ["5/ Onchain (GeckoTerminal data)", ""]
    if t["count"]:
        on.append(f"Trending pools: {t['under_72h']} of {t['count']} are under 3 days old, "
                  f"{by['trending']['top_dex_count']} trade on {by['trending']['top_dex']}.")
    if n["count"] and n["window_minutes"] is not None:
        from .analyze import _minutes
        on.append("")
        on.append(f"New pools: the {n['count']} newest appeared in {_minutes(n['window_minutes'])}, "
                  f"and {n['under_10k']} hold under $10K of liquidity. Most fresh launches are lottery tickets.")
    posts.append(_fit(on))

    take = ["6/ What it means", ""]
    for k in ("sol_vs_market", "breadth", "gainer_quality", "sol_range"):
        if k in by:
            take.append(f"• {by[k]['short']}")
    tail = "Not financial advice. Data provided by CoinGecko, on-chain data by GeckoTerminal."
    if site_url:
        tail = (f"Dashboard + your wallet recap: {site_url}\n"
                f"Stamp today's recap onchain (Blink): {blink_url(site_url, date_str)}\n\n" + tail)
    posts.append(_fit(take, tail="\n" + tail))
    return posts
