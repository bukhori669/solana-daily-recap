"""CLI: python -m recap generate | verify | video"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
from datetime import datetime, timezone

from .config import get_config

ATTRIBUTION = {
    "text": "Data provided by CoinGecko",
    "url": "https://www.coingecko.com/en/api?utm_source=solana-daily-recap&utm_medium=referral",
    "onchain_text": "On-chain data provided by GeckoTerminal",
    "onchain_url": "https://www.geckoterminal.com/solana/pools?utm_source=solana-daily-recap&utm_medium=referral",
}


def cmd_generate(args):
    from .analyze import build_facts, build_insights
    from .fetch import fetch_all
    from .llm import polish
    from .thread import build_thread

    cfg = get_config()
    now = datetime.now(timezone.utc)
    date = args.date or now.strftime("%Y-%m-%d")
    day_dir = cfg.web_data_dir / date
    raw_dir = cfg.raw_dir / date
    day_dir.mkdir(parents=True, exist_ok=True)
    print(f"[1/4] Fetching CoinGecko data ({cfg.plan_label}, {cfg.cg_base})")
    raw = fetch_all(cfg, raw_dir)

    print("[2/4] Computing facts and insights")
    facts = build_facts(raw, cfg.min_volume_usd)
    insights = build_insights(facts)
    thread = build_thread(facts, insights, date, os.environ.get("SITE_URL", ""))
    thread, llm_status = polish(thread, cfg)

    recap = {
        "date": date,
        "generated_at": now.isoformat(timespec="seconds"),
        "api_plan": cfg.plan_label,
        "llm": llm_status,
        "attribution": ATTRIBUTION,
        "sources": {k: {"endpoint": v["endpoint"], "fetched_at": v["fetched_at"]} for k, v in raw.items()},
        **{k: v for k, v in facts.items() if k != "excluded"},
        "insights": insights,
        "thread": thread,
        "video": None,
    }
    (day_dir / "thread.txt").write_text("\n\n---\n\n".join(thread) + "\n")
    from .thread import xlen
    print(f"  thread: {len(thread)} posts, max {max(xlen(p) for p in thread)} chars (as X counts)")

    if not args.no_video:
        print("[3/4] Rendering video")
        from .video import render
        render(recap, day_dir / "recap.mp4", cfg, seconds=args.seconds, audio=not args.no_audio)
        recap["video"] = "recap.mp4"
    else:
        print("[3/4] Video skipped (--no-video)")

    (day_dir / "recap.json").write_text(json.dumps(recap, indent=1))
    from .card import render_card
    render_card(recap, day_dir / "card.png", cfg)
    print("[4/4] Updating archive index")
    update_index(cfg)
    print(f"Done: {day_dir}")


def update_index(cfg):
    days = []
    for d in sorted(cfg.web_data_dir.iterdir(), reverse=True):
        f = d / "recap.json"
        if d.is_dir() and f.exists():
            r = json.loads(f.read_text())
            v = d / "verification.txt"
            vm = re.search(r"(\d+) checks passed, (\d+) failed", v.read_text()) if v.exists() else None
            days.append({"sha256": hashlib.sha256(f.read_bytes()).hexdigest(),
                         "verified": bool(vm and vm.group(2) == "0"),"date": r["date"], "generated_at": r["generated_at"],
                         "sol_price": r["sol"]["price"], "sol_change_24h": r["sol"]["change_24h"],
                         "has_video": bool(r.get("video"))})
    (cfg.web_data_dir / "index.json").write_text(json.dumps({"days": days}, indent=1))


def cmd_video(args):
    from .video import render
    cfg = get_config()
    day_dir = cfg.web_data_dir / args.date
    recap = json.loads((day_dir / "recap.json").read_text())
    render(recap, day_dir / "recap.mp4", cfg, seconds=args.seconds, audio=not args.no_audio)
    recap["video"] = "recap.mp4"
    (day_dir / "recap.json").write_text(json.dumps(recap, indent=1))
    update_index(cfg)


def cmd_verify(args):
    import re
    from .card import render_card
    from .verify import verify
    cfg = get_config()
    ok = verify(cfg, args.date)
    day_dir = cfg.web_data_dir / args.date
    m = re.search(r"(\d+) checks passed, (\d+) failed", (day_dir / "verification.txt").read_text())
    if m:  # refresh the Blink card with the check result (recap.json itself is untouched)
        total = int(m.group(1)) + int(m.group(2))
        render_card(json.loads((day_dir / "recap.json").read_text()), day_dir / "card.png", cfg,
                    checks=f"{m.group(1)}/{total} checks" if ok else None)
    update_index(cfg)
    sys.exit(0 if ok else 1)


def main():
    ap = argparse.ArgumentParser(prog="recap")
    sub = ap.add_subparsers(dest="cmd", required=True)
    g = sub.add_parser("generate", help="fetch live data and build today's recap")
    g.add_argument("--date", help="recap date YYYY-MM-DD (default: today UTC)")
    g.add_argument("--no-video", action="store_true")
    g.add_argument("--no-audio", action="store_true")
    g.add_argument("--seconds", type=float, default=60)
    g.set_defaults(fn=cmd_generate)
    v = sub.add_parser("video", help="re-render the video for an existing recap")
    v.add_argument("date")
    v.add_argument("--no-audio", action="store_true")
    v.add_argument("--seconds", type=float, default=60)
    v.set_defaults(fn=cmd_video)
    k = sub.add_parser("card", help="re-render the Blink icon card for a recap")
    k.add_argument("date")
    k.set_defaults(fn=lambda a: __import__("recap.card", fromlist=["render_card"]).render_card(
        json.loads((get_config().web_data_dir / a.date / "recap.json").read_text()),
        get_config().web_data_dir / a.date / "card.png", get_config()))
    c = sub.add_parser("verify", help="check a recap's numbers against its raw API responses")
    c.add_argument("date")
    c.set_defaults(fn=cmd_verify)
    a = ap.parse_args()
    a.fn(a)


if __name__ == "__main__":
    main()
