# Solana Daily Recap

**Every day: a plain-English Solana market recap, an X thread draft, a 60 second video, and a recap of *your own wallet*. All of it is built from CoinGecko API data.**

Built for the CoinGecko API x Superteam Earn hackathon, Long Tail track (Analytics, Data & Media).

| Dashboard | Movers, breadth and onchain |
|---|---|
| ![Dashboard](docs/screenshots/01-dashboard.png) | ![Movers](docs/screenshots/02-movers-onchain.png) |
| **Wallet recap (Solana mainnet)** | **Thread draft + video** |
| ![Wallet](docs/screenshots/03-wallet-recap.png) | ![Thread and video](docs/screenshots/04-thread-video.png) |

The sample in `web/data/2026-12-03/` was generated from live CoinGecko data (public keyless API) on Dec 3, 2026 at 01:35 UTC.

## What it does

1. **Fetches** the day's Solana picture from CoinGecko: Solana ecosystem markets, global market, SOL 24h OHLC, and GeckoTerminal trending and new pools on the `solana` network.
2. **Explains it**: a deterministic, rule-based "what it means" layer turns the numbers into sentences, for example "SOL fell, but 2.0 points less than the whole crypto market", "43 of 110 liquid Solana coins rose", or "19 of the 20 newest pools hold under $10K of liquidity". Every insight is computed from the data and nothing is made up. An optional LLM pass may rephrase the text, but any new number makes it fall back to the original.
3. **Publishes drafts** (it never posts for you):
   * an **X thread** of 7 posts, each under 280 characters, with copy buttons;
   * a **60 second 1280x720 video** with animated charts and an original synth soundtrack at -14 LUFS, rendered with Python (Pillow) and ffmpeg;
   * a **dashboard** with an archive of past days stored as JSON.
4. **Personalises it for any Solana wallet**: paste an address or connect Phantom, Solflare or Backpack. Balances are read from Solana mainnet, priced with CoinGecko, and compared with today's market: value weighted 24h move vs SOL, best and worst holding, which holdings are in today's movers, and how much is SOL or stablecoins. It also gives you a ready-to-share post.
5. **Verifies itself**: `python -m recap verify <date>` re-derives every number from the saved raw API responses. That includes the headline facts, each mover row and its ranking, and the pool aggregates, and every number printed in the thread has to trace back to one of them. The sample passes 69 of 69 checks ([`web/data/2026-12-03/verification.txt`](web/data/2026-12-03/verification.txt)).

## Quick start (about 2 minutes)

Requirements: Python 3.10+, ffmpeg, Node 18+.

```bash
git clone <this repo> && cd solana-daily-recap
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt          # Pillow + numpy
cp .env.example .env                      # optional: add a CoinGecko Demo/Pro key
python -m recap generate                  # live data -> web/data/<today>/ (recap.json, thread.txt, recap.mp4)
python -m recap verify "$(date -u +%F)"   # check every number against the raw responses in raw/<today>/
npm run dev                               # dashboard + wallet API on http://localhost:8787
```

Options: `--no-video` (data and thread only, about 1 minute keyless), `--no-audio`, `--seconds 45`, `python -m recap video <date>` to re-render a video.
Screenshots: `npm install && node scripts/screenshots.mjs http://localhost:8787 <wallet>` (uses your local Chrome/Chromium through `playwright-core`).

### API keys

| Setup | `.env` | Notes |
|---|---|---|
| Keyless public API | leave `CG_API_KEY` empty | Works for the whole daily recap. Paced at 6.5 s per call. Wallet pricing outside the top 250 list is capped at 5 tokens, one contract per call. |
| Demo key | `CG_API_KEY=CG-...` | Sent as `x-cg-demo-api-key` to `api.coingecko.com`. |
| Pro / Analyst key | `CG_API_KEY=CG-...` and `CG_API_KEY_TYPE=pro` | Sent as `x-cg-pro-api-key` to `pro-api.coingecko.com`. Pools also request `include=base_token,dex`. |

Keys stay on the server side. The browser only talks to `/api/rpc` and `/api/prices`, and `.env` is gitignored.

## How the CoinGecko API is used

CoinGecko data drives the whole product. Without it there is no recap, no thread, no video and no wallet pricing.

| Endpoint | Used for |
|---|---|
| `GET /coins/markets?category=solana-ecosystem&per_page=250&price_change_percentage=24h,7d` | The Solana universe: top gainers and losers, breadth (up vs down, median move), SOL price, 24h and 7d change, volume and rank. It also prices wallet tokens. |
| `GET /global` | Total crypto market cap and its 24h change (the "SOL vs the market" insight), BTC and SOL dominance |
| `GET /coins/solana/ohlc?vs_currency=usd&days=1` | SOL 24h chart (30 minute candles), intraday high, low and range |
| `GET /onchain/networks/solana/trending_pools` | Onchain attention: pools under 3 days old, DEX share, buy vs sell share, top pools by 24h volume |
| `GET /onchain/networks/solana/new_pools` | How fast new pools appear and how thin their liquidity is |
| `GET /coins/list?include_platform=true` | Maps CoinGecko ids to Solana mint addresses, so wallet tokens match today's market rows (cached 24h) |
| `GET /simple/token_price/solana?contract_addresses=...` | Wallet tokens that are not in the top 250 list are priced by contract address (via `/api/prices`) |

Rate limits: there is a file cache (`.cache/cg`, TTL 5 to 10 minutes, 24h for `/coins/list`), a minimum interval between calls, and exponential backoff on 429 or 5xx (honouring `Retry-After`). A full daily run makes 6 calls. The serverless price proxy caches for 5 minutes and batches by plan: 1 contract keyless, 30 with Demo, 100 with Pro.

**Attribution** follows the [CoinGecko attribution guide](https://brand.coingecko.com/resources/attribution-guide). "Data provided by CoinGecko" links to `coingecko.com/en/api`, and "On-chain data provided by GeckoTerminal" links to GeckoTerminal. Both sit next to every dataset on the dashboard, on every video frame, in the thread and in the wallet recap. Raw API responses stay local (`raw/` is gitignored) and are not redistributed. Only the derived recap is published.

## How Solana is used

* **Wallet recap from Solana mainnet.** `api/rpc.js` calls `getBalance` plus `getTokenAccountsByOwner` for both the SPL Token program (`Tokenkeg...`) and Token-2022 (`Tokenz...`) through `jsonParsed`. It sums balances per mint and returns them to the dashboard. Each token is priced with CoinGecko: the mint is matched to the `/coins/markets` row through `/coins/list` platforms, or looked up with `/simple/token_price/solana`. The recap then sets your bag against today's Solana market. It is read only: no transaction and no signature, and the address is never stored.
* **Wallet connect**: Phantom, Solflare and Backpack injected providers (`connect()` only reads the public key), or paste any address. `?wallet=<address>` deep links straight to a wallet recap.
* **Why a proxy?** Public Solana RPCs answer `403 Access forbidden` to `getTokenAccountsByOwner` from browser origins, so the static site calls a tiny serverless function. Set `SOLANA_RPC_URL` to Helius, Triton or any other private RPC for production traffic.
* **Solana onchain market data**: trending and new pools on the `solana` network, through CoinGecko's onchain (GeckoTerminal) endpoints.

## Architecture

```
recap/            Python generator (stdlib + Pillow + numpy)
  cg_client.py    CoinGecko client: base URL/key from .env, cache, pacing, backoff
  fetch.py        the 6 API calls -> raw/<date>/*.json
  analyze.py      facts + rule-based insights (deterministic)
  thread.py       7 post X thread (280 char aware)
  video.py        60s 1280x720 animated video + original music -> ffmpeg
  llm.py          optional rephrase-only LLM pass with a number guard
  verify.py       re-derive every number from raw responses
api/              serverless functions (Vercel format, also used by the local dev server)
  rpc.js          Solana wallet balances (read only)
  prices.js       CoinGecko token prices by contract (key stays server side)
web/              static dashboard (no build step) + data/<date>/ archive
scripts/          dev server, screenshot script
.github/workflows/daily-recap.yml   daily cron: generate, verify, commit
```

### Insight rules (all deterministic)

| Insight | Rule |
|---|---|
| SOL vs market | SOL 24h % minus total market cap 24h %. More than 1 point either way counts as out or underperformance, with the wording adjusted for the sign of SOL's own move. Otherwise "in line". |
| Breadth | Share of liquid Solana coins up: 60% or more is a broad rally, 40% or less means more losers than winners, otherwise mixed. Liquid means CoinGecko `solana-ecosystem` top 250 with 24h volume of at least $1M, excluding stablecoins, wrapped BTC and SOL liquid-staking tokens. |
| Who is leading | How many of the 5 top gainers are under $100M market cap: 3 or more means small-cap driven. |
| SOL range | Intraday high to low from OHLC: under 3% is calm, 3 to 7% is normal, above 7% is volatile. |
| Onchain attention | Trending pools under 72h old (half or more means "fresh launches"), the top DEX, and the buy share of 24h trades (55% or more buyers, 45% or less sellers). |
| New pool flood | The time span covered by the 20 newest pools, and how many hold under $10K of liquidity. |

## Deploy (free)

* **Vercel** (recommended, since it runs `/api` for the wallet recap): import the repo. `vercel.json` serves `web/` and the functions in `api/`. Set `CG_API_KEY`, `CG_API_KEY_TYPE` and `SOLANA_RPC_URL` as environment variables.
* **GitHub Pages**: also works for the dashboard, thread and video, but there is no `/api`, so the wallet recap needs a host with functions.
* **Daily refresh**: `.github/workflows/daily-recap.yml` runs at 00:15 UTC. It generates, verifies and commits `web/data/<date>/`. Add `CG_API_KEY` as a repo secret.

## Known limitations

* The keyless API has no `include=` on pool endpoints and returns only the 20 newest pools, so "new pool pace" describes that sample, not a full day count.
* Wallet tokens outside the top 250 Solana ecosystem coins are priced only by contract lookup, which is capped at 5 keyless. NFTs (amount 1, decimals 0) are skipped.
* "Liquid" filters are heuristics (price peg, symbol patterns), and the excluded ids are listed in the code.
* The video design is the same template every day. Only the data changes.
* Daily videos are about 2.3 MB each, so a long-running archive should move videos to object storage.

Not financial advice.

## License

MIT. Inter font (bundled in `assets/fonts/` and `web/fonts/`) © The Inter Project Authors, SIL OFL 1.1 (`assets/fonts/Inter-LICENSE.txt`).
