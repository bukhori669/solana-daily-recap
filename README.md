# Solana Daily Recap

**Every day: a plain-English Solana market recap, an X thread draft, a 60 second video, a recap of *your own wallet*, and a Solana Blink that stamps the verified recap onchain. All of it is built from CoinGecko API data.**

Built for the CoinGecko API x Superteam Earn hackathon, Long Tail track (Analytics, Data & Media).

| Dashboard | Wallet recap (Solana mainnet) |
|---|---|
| ![Dashboard](docs/screenshots/01-dashboard.png) | ![Wallet](docs/screenshots/03-wallet-recap.png) |
| **Onchain proof: Solana Action / Blink** | **Thread draft + video** |
| ![Onchain proof](docs/screenshots/05-onchain-proof.png) | ![Thread and video](docs/screenshots/04-thread-video.png) |

More: [movers, breadth and pools](docs/screenshots/02-movers-onchain.png) · [Blink card (Action icon)](web/data/2026-12-03/card.png)

The sample in `web/data/2026-12-03/` was generated from live CoinGecko data (public keyless API) on Dec 3, 2026 at 01:35 UTC.

## What it does

1. **Fetches** the day's Solana picture from CoinGecko: Solana ecosystem markets, global market, SOL 24h OHLC, and GeckoTerminal trending and new pools on the `solana` network.
2. **Explains it**: a deterministic, rule-based "what it means" layer turns the numbers into sentences, for example "SOL fell, but 2.0 points less than the whole crypto market", "43 of 110 liquid Solana coins rose", or "19 of the 20 newest pools hold under $10K of liquidity". Every insight is computed from the data and nothing is made up. An optional LLM pass may rephrase the text, but any new number makes it fall back to the original.
3. **Publishes drafts** (it never posts for you):
   * an **X thread** of 7 posts, each under 280 characters, with copy buttons;
   * a **60 second 1280x720 video** with animated charts and an original synth soundtrack at -14 LUFS, rendered with Python (Pillow) and ffmpeg;
   * a **dashboard** with an archive of past days stored as JSON.
4. **Personalises it for any Solana wallet**: paste an address or connect Phantom, Solflare or Backpack. Balances are read from Solana mainnet, priced with CoinGecko, and compared with today's market: value weighted 24h move vs SOL, best and worst holding, which holdings are in today's movers, and how much is SOL or stablecoins. It also gives you a ready-to-share post.
5. **Stamps itself onchain with a Solana Action/Blink**: one click on X (or dial.to) signs a Memo transaction that records the recap date and the SHA-256 of the published `recap.json`. Anyone can later prove that the numbers were not edited after the fact, and a SOL tip to the creator is optional.
6. **Verifies itself**: `python -m recap verify <date>` re-derives every number from the saved raw API responses. That includes the headline facts, each mover row and its ranking, and the pool aggregates, and every number printed in the thread has to trace back to one of them. The sample passes 69 of 69 checks ([`web/data/2026-12-03/verification.txt`](web/data/2026-12-03/verification.txt)).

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

### 1. Wallet recap (read from Solana mainnet)
* `api/rpc.js` calls `getBalance` plus `getTokenAccountsByOwner` for both the SPL Token program (`Tokenkeg...`) and Token-2022 (`Tokenz...`) through `jsonParsed`, and sums balances per mint.
* Each token is priced with CoinGecko: the mint is matched to its `/coins/markets` row through `/coins/list` platforms, or looked up with `/simple/token_price/solana`. The recap then sets the holdings against today's market: value weighted 24h move vs SOL, best and worst holding, holdings in today's movers, and how much is SOL or stablecoins.
* It is read only: no transaction, no signature, and the address is never stored. Phantom, Solflare and Backpack injected providers are supported (`connect()` only reads the public key), or you can paste any address. `?wallet=<address>` deep links straight to a recap.
* Public RPCs answer `403` to `getTokenAccountsByOwner` from browser origins, so the static site calls a small serverless function. Set `SOLANA_RPC_URL` to a private RPC for production.

### 2. "Stamp today's recap" Solana Action / Blink
A [Solana Action](https://solana.com/docs/advanced/actions) at `/api/actions/stamp`, built with `@solana/web3.js` (the few Actions helpers it needs, CORS headers and blockchain IDs, are inlined so the serverless function stays light; `@solana/actions` is used by the local dev server). It makes each day's recap provable and shareable as a Blink on X.

| Request | Response |
|---|---|
| `GET /api/actions/stamp?date=YYYY-MM-DD` | `ActionGetResponse`: `icon` is the generated 1080x1080 card of the day (`data/<date>/card.png`, with key numbers and CoinGecko attribution). It also has a title, a description with the day's numbers and verification result, and `links.actions`: **Stamp it**, plus **Stamp + tip 0.01 SOL**, **Stamp + tip 0.05 SOL** and a custom `{amount}` tip when `RECAP_TIP_ADDRESS` is set. |
| `POST /api/actions/stamp?date=..&tip=..` with body `{ "account": "<wallet>" }` | `{ type: "transaction", transaction: <base64 unsigned v0 tx>, message, links.next }`. The tx has a fresh blockhash and the user's wallet as fee payer. `links.next` is an inline `completed` action that points to the verify panel. |
| `OPTIONS` | CORS preflight |
| `GET /actions.json` | `{"rules":[{"pathPattern":"/stamp","apiPath":"/api/actions/stamp"},{"pathPattern":"/api/actions/**","apiPath":"/api/actions/**"}]}` served with CORS |

Every Action response carries the spec's CORS headers, `X-Action-Version: 2.4`, and `X-Blockchain-Ids` (`solana:5eykt4UsFv8P8NJdTREpY1vzqKqZKvdp` for mainnet, or the devnet id with `&cluster=devnet`).

**The transaction** (3 instructions, about 52K compute units):
1. `ComputeBudget.setComputeUnitLimit(80000)`, which keeps the fee minimal.
2. `SystemProgram.transfer`: the tip to `RECAP_TIP_ADDRESS`, or 0 lamports to self. It carries two read-only reference keys, `sha256("solana-daily-recap:<date>")` and `sha256("solana-daily-recap")`, so stamps can be found with `getSignaturesForAddress`. (SPL Memo v2 rejects non-signer accounts, so the references ride on the transfer, Solana Pay style.)
3. SPL Memo v2, signed by the user: `solana-daily-recap|v1|<date>|sha256=<SHA-256 of the published recap.json>`.

The Action only offers stamps for recaps whose `verification.txt` shows 0 failed checks, and it hashes `recap.json` exactly as the site serves it.

**Verify panel** (dashboard, `#verify`): it computes the SHA-256 of `recap.json` in your browser and checks it in three ways:
* **Find stamps for this day**: `GET /api/stamps?date=` looks up the date's reference key, oldest first, with signer, time and a link to Solana Explorer.
* **Check a signature**: `GET /api/stamps?signature=`.
* **Preview the transaction** a Blink would ask a wallet to sign: `POST /api/stamps {transaction}` decodes the unsigned tx.

Each result reports ✔ or ✘ for "memo hash equals the published recap". Pick mainnet or devnet.

**Trust model.** Anyone can stamp, so a stamp is a public, timestamped attestation. The proof that the published numbers were not changed later is the earliest stamp whose hash matches, ideally signed by the creator's wallet.

**Blink URLs after deploy** (replace the domain):
* dial.to preview and interstitial: `https://dial.to/?action=solana-action:https://<your-domain>/api/actions/stamp`. URL-encode the `solana-action:` part when sharing; the thread does this automatically when `SITE_URL` is set. Add `&cluster=devnet` to test with devnet SOL.
* Website URL that X unfurls through `actions.json`: `https://<your-domain>/stamp`
* Raw Action endpoint: `https://<your-domain>/api/actions/stamp?date=YYYY-MM-DD`

**Test it locally** (no funds move; transactions are only simulated):
```bash
RECAP_TIP_ADDRESS=<any address> npm run dev
npm run test:action        # 130 checks: spec fields, headers, CORS, tx decode, mainnet + devnet simulation
```
The test validates `actions.json`, OPTIONS, the GET metadata and headers, and the icon. For every linked action it then POSTs, deserializes the tx, and checks the fee payer, blockhash, the `[ComputeBudget, System.transfer, Memo]` layout, the reference key, the tip lamports and that the memo hash matches the served file. Finally it simulates the tx on mainnet with a funded public account (success, and the Memo program logs the stamp) and with random unfunded keys on mainnet and devnet (fails only with `AccountNotFound` or `InvalidAccountForFee`). Sample output: [`docs/action-test-output.txt`](docs/action-test-output.txt).

### 3. Solana onchain market data
Trending and new pools on the `solana` network, through CoinGecko's onchain (GeckoTerminal) endpoints.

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
  card.py         1080x1080 PNG card (Blink icon)
api/              serverless functions (Vercel format, also used by the local dev server)
  rpc.js          Solana wallet balances (read only)
  prices.js       CoinGecko token prices by contract (key stays server side)
  actions/stamp.js  Solana Action: GET metadata / POST unsigned stamp tx / OPTIONS
  stamps.js       stamp verifier (by date reference, signature, or unsigned tx)
  _stamp.js       shared tx building / decoding, reference keys, memo format
web/actions.json  Actions rules for Blink clients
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

* **Vercel** (recommended, since it runs `/api` for the wallet recap and the Action): import the repo. `vercel.json` serves `web/` and the functions in `api/`. Live demo: https://solana-daily-recap.vercel.app (Blink preview: [dial.to](https://dial.to/?action=solana-action%3Ahttps%3A%2F%2Fsolana-daily-recap.vercel.app%2Fapi%2Factions%2Fstamp)). Set `CG_API_KEY`, `CG_API_KEY_TYPE`, `SOLANA_RPC_URL`, `SOLANA_CLUSTER`, `RECAP_TIP_ADDRESS` and `PUBLIC_BASE_URL` as environment variables.
* **Blink on X**: X only unfurls Blinks for Actions that are in Dialect's registry. After deploying, submit `https://<your-domain>/api/actions/stamp` at the Dialect Actions registry (dial.to) and wait for approval. Until then the dial.to link still works as a normal link.
* **GitHub Pages**: also works for the dashboard, thread and video, but there is no `/api`, so the wallet recap needs a host with functions.
* **Daily refresh**: `.github/workflows/daily-recap.yml` runs at 00:15 UTC. It generates, verifies and commits `web/data/<date>/`. Add `CG_API_KEY` as a repo secret.

## Known limitations

* The keyless API has no `include=` on pool endpoints and returns only the 20 newest pools, so "new pool pace" describes that sample, not a full day count.
* Wallet tokens outside the top 250 Solana ecosystem coins are priced only by contract lookup, which is capped at 5 keyless. NFTs (amount 1, decimals 0) are skipped.
* "Liquid" filters are heuristics (price peg, symbol patterns), and the excluded ids are listed in the code.
* The video design is the same template every day. Only the data changes.
* The Action has been simulated only (mainnet and devnet). No stamp transaction has been sent yet, so the "Find stamps" lookup returns an empty list until someone stamps.
* Daily videos are about 2.3 MB each, so a long-running archive should move videos to object storage.

Not financial advice.

## License

MIT. Inter font (bundled in `assets/fonts/` and `web/fonts/`) © The Inter Project Authors, SIL OFL 1.1 (`assets/fonts/Inter-LICENSE.txt`).
