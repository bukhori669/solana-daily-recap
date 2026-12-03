"""Render a ~60 second 1280x720 recap video with animated charts (Pillow + ffmpeg).

Every number drawn here comes from recap.json, which comes from CoinGecko.
"""
from __future__ import annotations

import math
import subprocess
import tempfile
import wave
from datetime import datetime
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

from . import fmt

W, H, FPS = 1280, 720, 30
BG = (9, 11, 20)
CARD = (20, 24, 38)
LINE = (40, 46, 66)
TXT = (236, 239, 247)
MUTED = (140, 148, 172)
GREEN = (20, 241, 149)
RED = (255, 92, 112)
PURPLE = (153, 69, 255)

_fonts: dict = {}


def font(cfg, size: int, weight: str = "Regular"):
    key = (size, weight)
    if key not in _fonts:
        try:
            f = ImageFont.truetype(str(cfg.font_path), size)
            try:
                f.set_variation_by_name(weight)
            except Exception:
                pass
        except OSError:
            f = ImageFont.truetype("DejaVuSans.ttf", size)
        _fonts[key] = f
    return _fonts[key]


def ease(x: float) -> float:
    x = max(0.0, min(1.0, x))
    return 1 - (1 - x) ** 3


def background() -> Image.Image:
    img = Image.new("RGB", (W, H), BG)
    glow = Image.new("RGB", (W, H), (0, 0, 0))
    d = ImageDraw.Draw(glow)
    d.ellipse((-300, -380, 520, 300), fill=(60, 26, 110))
    d.ellipse((900, 420, 1600, 1000), fill=(6, 80, 60))
    glow = glow.filter(ImageFilter.GaussianBlur(160))
    img = Image.blend(img, glow, 0.55)
    return img


class Scene:
    def __init__(self, dur, draw_fn):
        self.dur, self.draw = dur, draw_fn


def render(recap: dict, out: Path, cfg, seconds: float = 60, audio: bool = True):
    F = lambda s, w="Regular": font(cfg, s, w)  # noqa: E731
    bg = background()
    date_label = datetime.fromisoformat(recap["date"]).strftime("%b %-d, %Y")
    gen = datetime.fromisoformat(recap["generated_at"]).strftime("%H:%M UTC")
    s, g, e = recap["sol"], recap["global"], recap["ecosystem"]
    ins = {i["id"]: i for i in recap["insights"]}

    def chrome(d: ImageDraw.ImageDraw):
        # top-left brand + bottom attribution, on every frame
        d.rounded_rectangle((40, 34, 52, 46), 3, fill=GREEN)
        d.text((62, 30), "SOLANA DAILY RECAP", font=F(18, "Bold"), fill=TXT)
        d.text((272, 31), f"·  {date_label}", font=F(18), fill=MUTED)
        d.line((40, H - 52, W - 40, H - 52), fill=LINE, width=1)
        d.text((40, H - 40), "Data provided by CoinGecko  ·  On-chain data provided by GeckoTerminal",
               font=F(16, "Medium"), fill=MUTED)
        d.text((W - 40, H - 40), "coingecko.com/en/api", font=F(16), fill=MUTED, anchor="ra")

    def title(d, text, sub=None, p=1.0):
        a = ease(p * 3)
        col = tuple(int(c * a + BG[i] * (1 - a)) for i, c in enumerate(TXT))
        d.text((80, 92), text, font=F(44, "Bold"), fill=col)
        if sub:
            d.text((80, 148), sub, font=F(22), fill=MUTED)

    def colour(v):
        return GREEN if v >= 0 else RED

    # ---------- scenes ----------
    def s_intro(d, t, dur):
        p = ease(t / 1.2)
        d.text((W / 2, 250 - 20 * (1 - p)), "Solana Daily Recap", font=F(76, "Bold"), fill=TXT, anchor="mm")
        d.text((W / 2, 330), date_label, font=F(34, "Medium"), fill=GREEN, anchor="mm")
        if t > 1.0:
            q = ease((t - 1.0) / 1.0)
            w = int(560 * q)
            d.rounded_rectangle((W / 2 - 280, 390, W / 2 - 280 + w, 396), 3, fill=PURPLE)
            d.text((W / 2, 440), f"SOL {fmt.price(s['price'])}   {fmt.pct(s['change_24h'])} 24h",
                   font=F(30, "SemiBold"), fill=colour(s["change_24h"]), anchor="mm")
            d.text((W / 2, 492), f"Live CoinGecko data as of {gen}", font=F(20), fill=MUTED, anchor="mm")

    def s_sol(d, t, dur):
        title(d, f"SOL {fmt.price(s['price'])}", "Last 24 hours, 30 minute candles", t)
        d.text((80 + d.textlength(f"SOL {fmt.price(s['price'])}", font=F(44, "Bold")) + 24, 104),
               f"{fmt.pct(s['change_24h'])}", font=F(32, "SemiBold"), fill=colour(s["change_24h"]))
        x0, y0, x1, y1 = 100, 210, 1180, 600
        d.rounded_rectangle((x0 - 20, y0 - 20, x1 + 20, y1 + 20), 18, fill=CARD)
        closes = [r[4] for r in s["ohlc"]]
        lo, hi = s["ohlc_low"], s["ohlc_high"]
        pad = (hi - lo) * 0.12 or 1
        lo_, hi_ = lo - pad, hi + pad
        pts = [(x0 + i / (len(closes) - 1) * (x1 - x0), y1 - (c - lo_) / (hi_ - lo_) * (y1 - y0))
               for i, c in enumerate(closes)]
        for k in range(5):
            yy = y0 + k * (y1 - y0) / 4
            d.line((x0, yy, x1, yy), fill=LINE)
            val = hi_ - k * (hi_ - lo_) / 4
            d.text((x0 + 4, yy + 4), fmt.price(val), font=F(15), fill=MUTED)
        prog = ease((t - 0.3) / 4.5)
        n = max(2, int(prog * len(pts)))
        col = colour(s["change_24h"])
        poly = pts[:n] + [(pts[n - 1][0], y1), (pts[0][0], y1)]
        layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        ImageDraw.Draw(layer).polygon(poly, fill=col + (38,))
        d._image.paste(Image.alpha_composite(d._image.convert("RGBA"), layer).convert("RGB"))
        d.line(pts[:n], fill=col, width=4, joint="curve")
        d.ellipse((pts[n - 1][0] - 7, pts[n - 1][1] - 7, pts[n - 1][0] + 7, pts[n - 1][1] + 7), fill=col)
        if t > 5:
            q = ease((t - 5) / 0.8)
            ih = max(range(len(s["ohlc"])), key=lambda i: s["ohlc"][i][2])
            il = min(range(len(s["ohlc"])), key=lambda i: s["ohlc"][i][3])
            for i, lab, v in ((ih, "High", hi), (il, "Low", lo)):
                xx = x0 + i / (len(closes) - 1) * (x1 - x0)
                yy = y1 - (v - lo_) / (hi_ - lo_) * (y1 - y0)
                d.ellipse((xx - 5, yy - 5, xx + 5, yy + 5), outline=TXT, width=2)
                anc = "ra" if xx > x1 - 120 else ("la" if xx < x0 + 120 else "ma")
                d.text((xx + (-10 if anc == "ra" else 0), yy + (-28 if lab == "High" else 10)), f"{lab} {fmt.price(v)}",
                       font=F(18, "SemiBold"), fill=tuple(int(c * q) for c in TXT), anchor=anc)
            d.text((1200, 112), f"{s['ohlc_range_pct']:.1f}% range high to low", font=F(24, "SemiBold"),
                   fill=tuple(int(c * q) for c in TXT), anchor="ra")

    def stat_card(d, box, label, value, sub, subcol, p):
        x0, y0, x1, y1 = box
        d.rounded_rectangle(box, 18, fill=CARD)
        a = ease(p)
        fade = lambda c: tuple(int(v * a + CARD[i] * (1 - a)) for i, v in enumerate(c))  # noqa: E731
        d.text((x0 + 28, y0 + 26), label, font=F(20, "Medium"), fill=fade(MUTED))
        d.text((x0 + 28, y0 + 64), value, font=F(48, "Bold"), fill=fade(TXT))
        d.text((x0 + 28, y0 + 132), sub, font=F(22, "SemiBold"), fill=fade(subcol))

    def s_market(d, t, dur):
        title(d, "The backdrop", "SOL vs the whole crypto market, 24h", t)
        stat_card(d, (80, 200, 440, 380), "Total crypto market cap", fmt.usd(g["total_mcap_usd"]),
                  f"{fmt.pct(g['mcap_change_24h'])} 24h", colour(g["mcap_change_24h"]), t / 0.8)
        stat_card(d, (460, 200, 820, 380), "SOL 24h", fmt.pct(s["change_24h"]),
                  f"rank #{s['market_cap_rank']} by market cap", MUTED, (t - 0.4) / 0.8)
        stat_card(d, (840, 200, 1200, 380), "BTC dominance", f"{g['btc_dominance']:.1f}%",
                  f"SOL share {g['sol_dominance']:.2f}%", MUTED, (t - 0.8) / 0.8)
        if t > 2.0:
            q = ease((t - 2.0) / 1.0)
            vals = [("Crypto market", g["mcap_change_24h"]), ("SOL", s["change_24h"])]
            mx = max(abs(v) for _, v in vals) or 1
            cx = 640
            for k, (lab, v) in enumerate(vals):
                y = 430 + k * 58
                d.text((cx - 300, y + 6), lab, font=F(20, "Medium"), fill=MUTED, anchor="ra")
                w = 400 * abs(v) / mx * q
                if v >= 0:
                    d.rounded_rectangle((cx - 280, y, cx - 280 + w, y + 36), 8, fill=GREEN)
                else:
                    d.rounded_rectangle((cx - 280, y, cx - 280 + w, y + 36), 8, fill=RED)
                d.text((cx - 270 + w, y + 6), fmt.pct(v), font=F(20, "SemiBold"), fill=TXT)
        if t > 3.2:
            q = ease((t - 3.2) / 0.8)
            d.text((W / 2, 580), ins["sol_vs_market"]["short"] + ".", font=F(26, "SemiBold"),
                   fill=tuple(int(c * q) for c in GREEN), anchor="mm")

    def s_breadth(d, t, dur):
        title(d, f"{e['up']} up, {e['down']} down", f"{e['universe_count']} liquid Solana ecosystem coins, 24h", t)
        n = e["universe_count"]
        cols, size, gap = 22, 30, 8
        rows = math.ceil(n / cols)
        gx = (W - cols * (size + gap)) / 2
        gy = 210
        shown = int(ease((t - 0.3) / 2.5) * n)
        for i in range(n):
            r, c = divmod(i, cols)
            x, y = gx + c * (size + gap), gy + r * (size + gap)
            fill = (GREEN if i < e["up"] else (RED if i < e["up"] + e["down"] else MUTED)) if i < shown else LINE
            d.rounded_rectangle((x, y, x + size, y + size), 7, fill=fill)
        yb = gy + rows * (size + gap) + 30
        if t > 3.0:
            q = ease((t - 3.0) / 0.8)
            d.text((W / 2, yb + 20), f"Median move {fmt.pct(e['median_change'])}  ·  {e['pct_up']:.0f}% of coins rose",
                   font=F(28, "SemiBold"), fill=tuple(int(c * q) for c in TXT), anchor="mm")
            d.text((W / 2, yb + 70), ins["breadth"]["text"].split(". ", 1)[-1], font=F(21),
                   fill=tuple(int(c * q) for c in MUTED), anchor="mm")

    def bars(d, t, items, heading, sub, positive):
        title(d, heading, sub, t)
        mx = max(abs(x["change_24h"]) for x in items) or 1
        for k, x in enumerate(items):
            y = 210 + k * 78
            p = ease((t - 0.3 - k * 0.25) / 1.2)
            d.text((80, y + 8), x["symbol"], font=F(28, "Bold"), fill=TXT)
            d.text((80, y + 44), x["name"][:22], font=F(16), fill=MUTED)
            w = 640 * abs(x["change_24h"]) / mx * p
            d.rounded_rectangle((330, y + 8, 330 + max(w, 4), y + 52), 10, fill=GREEN if positive else RED)
            d.text((345 + w, y + 14), fmt.pct(x["change_24h"]), font=F(26, "SemiBold"), fill=TXT)
            d.text((1200, y + 8), fmt.price(x["price"]), font=F(22, "Medium"), fill=TXT, anchor="ra")
            d.text((1200, y + 40), f"mcap {fmt.usd(x['market_cap'])}", font=F(16), fill=MUTED, anchor="ra")

    def s_gainers(d, t, dur):
        bars(d, t, recap["gainers"], "Top gainers", "Solana ecosystem, 24h, coins with $1M+ volume", True)

    def s_losers(d, t, dur):
        bars(d, t, recap["losers"], "Biggest losers", "Solana ecosystem, 24h, coins with $1M+ volume", False)

    def s_onchain(d, t, dur):
        tr, npl = recap["trending"], recap["new_pools"]
        title(d, "Onchain right now", "GeckoTerminal trending and new pools on Solana", t)
        d.rounded_rectangle((80, 200, 760, 600), 18, fill=CARD)
        d.text((108, 222), "Trending pools by 24h volume", font=F(20, "Medium"), fill=MUTED)
        top = tr["top_by_volume"]
        mx = max((p["volume_h24"] or 0) for p in top) or 1
        for k, p in enumerate(top):
            y = 270 + k * 62
            q = ease((t - 0.4 - 0.2 * k) / 1.0)
            d.text((108, y + 4), p["name"][:20], font=F(20, "SemiBold"), fill=TXT)
            w = 260 * (p["volume_h24"] or 0) / mx * q
            d.rounded_rectangle((350, y + 4, 350 + max(w, 3), y + 34), 7, fill=PURPLE)
            d.text((360 + w, y + 6), fmt.usd(p["volume_h24"]), font=F(18, "SemiBold"), fill=TXT)
        d.rounded_rectangle((790, 200, 1200, 390), 18, fill=CARD)
        d.rounded_rectangle((790, 410, 1200, 600), 18, fill=CARD)
        if t > 1.5:
            q = ease((t - 1.5) / 0.8)
            c = lambda col: tuple(int(v * q + CARD[i] * (1 - q)) for i, v in enumerate(col))  # noqa: E731
            d.text((818, 222), "Trending pools under 3 days old", font=F(19, "Medium"), fill=c(MUTED))
            d.text((818, 262), f"{tr['under_72h']} of {tr['count']}", font=F(54, "Bold"), fill=c(TXT))
            tdx = ins.get("trending", {})
            if tdx.get("top_dex"):
                d.text((818, 336), f"{tdx['top_dex_count']} of {tr['count']} trade on {tdx['top_dex']}",
                       font=F(19, "SemiBold"), fill=c(GREEN))
        if t > 3.0 and npl["count"]:
            from .analyze import _minutes
            q = ease((t - 3.0) / 0.8)
            c = lambda col: tuple(int(v * q + CARD[i] * (1 - q)) for i, v in enumerate(col))  # noqa: E731
            d.text((818, 432), f"{npl['count']} newest pools appeared in", font=F(19, "Medium"), fill=c(MUTED))
            d.text((818, 470), _minutes(npl["window_minutes"]), font=F(40, "Bold"), fill=c(TXT))
            d.text((818, 532), f"{npl['under_10k']} of {npl['count']} hold under $10K liquidity",
                   font=F(19, "SemiBold"), fill=c(RED))

    def s_meaning(d, t, dur):
        title(d, "What it means", None, t)
        keys = [k for k in ("sol_vs_market", "breadth", "gainer_quality", "new_pools") if k in ins]
        for k, key in enumerate(keys):
            q = ease((t - 0.4 - 0.7 * k) / 0.7)
            y = 190 + k * 100
            d.rounded_rectangle((80, y, 80 + int(1120 * q), y + 80), 16, fill=CARD)
            if q > 0.5:
                d.rounded_rectangle((100, y + 28, 124, y + 52), 6, fill=[GREEN, PURPLE, GREEN, PURPLE][k])
                d.text((146, y + 24), ins[key]["short"] + ".", font=F(26, "SemiBold"), fill=TXT)

    def s_outro(d, t, dur):
        d.text((W / 2, 270), "Data provided by CoinGecko", font=F(48, "Bold"), fill=TXT, anchor="mm")
        d.text((W / 2, 330), "On-chain data provided by GeckoTerminal", font=F(28, "Medium"), fill=GREEN, anchor="mm")
        d.text((W / 2, 400), "coingecko.com/en/api", font=F(24), fill=MUTED, anchor="mm")
        d.text((W / 2, 470), "Not financial advice", font=F(20), fill=MUTED, anchor="mm")

    scenes = [Scene(5, s_intro), Scene(9, s_sol), Scene(7, s_market), Scene(7, s_breadth),
              Scene(8, s_gainers), Scene(8, s_losers), Scene(9, s_onchain), Scene(5, s_meaning),
              Scene(2, s_outro)]
    scale = seconds / sum(sc.dur for sc in scenes)
    for sc in scenes:
        sc.dur *= scale
    total = sum(sc.dur for sc in scenes)
    nframes = int(round(total * FPS))

    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as td:
        wav = Path(td) / "music.wav"
        if audio:
            make_music(wav, total)
        cmd = ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
               "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-"]
        if audio:
            cmd += ["-i", str(wav), "-c:a", "aac", "-b:a", "128k",
                    "-af", "loudnorm=I=-14:TP=-1.5:LRA=11"]
        cmd += ["-c:v", "libx264", "-preset", "medium", "-crf", "23", "-pix_fmt", "yuv420p",
                "-movflags", "+faststart", "-shortest", str(out)]
        proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
        fi = 0
        start = 0.0
        for sc in scenes:
            n = int(round((start + sc.dur) * FPS)) - int(round(start * FPS))
            for k in range(n):
                t = k / FPS
                img = bg.copy()
                d = ImageDraw.Draw(img)
                sc.draw(d, t, sc.dur)
                chrome(d)
                # fade in/out at scene edges
                fade = min(1.0, t / 0.35, (sc.dur - t) / 0.3)
                if fade < 1:
                    img = Image.blend(bg, img, max(0.0, fade))
                    chrome(ImageDraw.Draw(img))
                proc.stdin.write(img.tobytes())
                fi += 1
            start += sc.dur
        proc.stdin.close()
        if proc.wait() != 0:
            raise RuntimeError("ffmpeg failed")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-ss", "3.5", "-i", str(out), "-frames:v", "1",
                    "-q:v", "3", str(out.with_name("poster.jpg"))], check=True)
    print(f"  video: {out} ({fi} frames, {total:.1f}s, {out.stat().st_size/1e6:.2f} MB)")


def make_music(path: Path, seconds: float, sr: int = 44100):
    """Original, gentle synth pad + soft arpeggio (Am F C G), generated from scratch."""
    t = np.arange(int(seconds * sr)) / sr
    notes = {"A2": 110.0, "F2": 87.31, "C3": 130.81, "G2": 98.0}
    chords = [("A2", [0, 3, 7, 12]), ("F2", [0, 4, 7, 12]), ("C3", [0, 4, 7, 12]), ("G2", [0, 4, 7, 12])]
    bar = 4.0
    out = np.zeros_like(t)
    for i in range(int(math.ceil(seconds / bar))):
        root, iv = chords[i % 4]
        f0 = notes[root]
        s0, s1 = int(i * bar * sr), min(len(t), int((i + 1) * bar * sr + 0.5 * sr))
        seg = t[s0:s1] - i * bar
        env = np.minimum(1, seg / 0.8) * np.exp(-np.maximum(0, seg - bar) * 6)
        for semis in iv:
            f = f0 * 2 ** (semis / 12) * 2
            out[s0:s1] += 0.06 * env * (np.sin(2 * np.pi * f * seg) + 0.3 * np.sin(2 * np.pi * f * 2.003 * seg))
        # arpeggio: 8 plucks per bar
        for k in range(8):
            ps = s0 + int(k * bar / 8 * sr)
            pe = min(len(t), ps + int(0.45 * sr))
            if ps >= len(t):
                break
            st = t[ps:pe] - t[ps]
            f = f0 * 4 * 2 ** (iv[k % 4] / 12)
            out[ps:pe] += 0.05 * np.exp(-st * 7) * np.sin(2 * np.pi * f * st)
    fade = np.minimum(1, np.minimum(t / 1.5, (seconds - t) / 2.0))
    out *= np.clip(fade, 0, 1)
    out = out / (np.max(np.abs(out)) + 1e-9) * 0.6
    pcm = (out * 32767).astype(np.int16)
    stereo = np.stack([pcm, pcm], axis=1)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(stereo.tobytes())
