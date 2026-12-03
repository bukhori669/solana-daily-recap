"""1080x1080 PNG card of the day's recap: the Solana Action / Blink icon."""
from __future__ import annotations

from datetime import datetime
from pathlib import Path

from PIL import Image, ImageDraw

from . import fmt
from .video import BG, CARD, GREEN, MUTED, PURPLE, RED, TXT, background, font

S = 1080


def render_card(recap: dict, out: Path, cfg, checks: str | None = None) -> Path:
    F = lambda s, w="Regular": font(cfg, s, w)  # noqa: E731
    img = background().resize((S * 16 // 9, S)).crop((S * 7 // 18, 0, S * 7 // 18 + S, S))
    d = ImageDraw.Draw(img)
    s, g, e = recap["sol"], recap["global"], recap["ecosystem"]
    col = lambda v: GREEN if round(v, 1) >= 0 else RED  # noqa: E731
    date = datetime.fromisoformat(recap["date"]).strftime("%b %-d, %Y")

    d.rounded_rectangle((70, 74, 96, 100), 6, fill=GREEN)
    d.text((112, 68), "SOLANA DAILY RECAP", font=F(34, "Bold"), fill=TXT)
    d.text((72, 128), date, font=F(30, "Medium"), fill=MUTED)

    d.text((70, 210), "SOL", font=F(44, "SemiBold"), fill=MUTED)
    d.text((70, 262), fmt.price(s["price"]), font=F(150, "Bold"), fill=TXT)
    d.text((76, 440), f"{fmt.pct(s['change_24h'])} 24h", font=F(54, "SemiBold"), fill=col(s["change_24h"]))
    d.text((76, 510), f"vs crypto market {fmt.pct(g['mcap_change_24h'])}", font=F(34), fill=MUTED)

    boxes = [
        ("Solana coins up", f"{e['up']} / {e['universe_count']}", f"median {fmt.pct(e['median_change'])}", col(e["median_change"])),
        ("Top gainer", recap["gainers"][0]["symbol"], fmt.pct(recap["gainers"][0]["change_24h"]), GREEN),
        ("Top loser", recap["losers"][0]["symbol"], fmt.pct(recap["losers"][0]["change_24h"]), RED),
    ]
    for i, (lab, val, sub, c) in enumerate(boxes):
        x = 70 + i * 320
        d.rounded_rectangle((x, 600, x + 300, 800), 26, fill=CARD)
        d.text((x + 26, 624), lab, font=F(26, "Medium"), fill=MUTED)
        d.text((x + 26, 668), val[:9], font=F(56, "Bold"), fill=TXT)
        d.text((x + 26, 742), sub, font=F(30, "SemiBold"), fill=c)

    d.rounded_rectangle((70, 836, 1010, 920), 22, fill=(27, 20, 48))
    d.rounded_rectangle((94, 864, 122, 892), 7, fill=PURPLE)
    stamp = f"Verified {checks} · SHA-256 stampable on Solana" if checks else "SHA-256 stampable on Solana"
    d.text((140, 858), stamp, font=F(32, "SemiBold"), fill=TXT)
    d.text((70, 960), "Data provided by CoinGecko · On-chain data by GeckoTerminal", font=F(28, "Medium"), fill=MUTED)
    out.parent.mkdir(parents=True, exist_ok=True)
    img.convert("RGB").save(out, optimize=True)
    return out
