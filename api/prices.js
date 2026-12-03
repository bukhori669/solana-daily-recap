// GET /api/prices?mints=a,b,c  ->  CoinGecko /simple/token_price/solana for mints
// that are not already in today's recap. Batches per plan, caches 5 minutes.
import { BASE58, cachedJson, cgConfig, query, send } from "./_lib.js";

export default async function handler(req, res) {
  const cfg = cgConfig();
  const mints = String(query(req).mints || "").split(",").filter((m) => BASE58.test(m));
  const wanted = mints.slice(0, cfg.maxUnmapped);
  const out = {};
  try {
    for (let i = 0; i < wanted.length; i += cfg.batch) {
      const chunk = wanted.slice(i, i + cfg.batch);
      const url = `${cfg.base}/simple/token_price/solana?contract_addresses=${chunk.join(",")}` +
        `&vs_currencies=usd&include_24hr_change=true&include_market_cap=true`;
      const j = await cachedJson(url, { headers: cfg.headers }, 300_000);
      Object.assign(out, j);
    }
    send(res, 200, { plan: cfg.plan, requested: mints.length, looked_up: wanted.length, prices: out,
      endpoint: "/simple/token_price/solana" });
  } catch (e) {
    send(res, e.status === 429 ? 429 : 502, { error: String(e.message), prices: out, plan: cfg.plan });
  }
}
