// Shared helpers for the serverless proxies (Vercel functions + local dev server).
// Keys stay server side: the browser never sees CG_API_KEY or a private RPC URL.

export function cgConfig() {
  const key = (process.env.CG_API_KEY || "").trim();
  let type = (process.env.CG_API_KEY_TYPE || "").trim().toLowerCase();
  let base = (process.env.CG_API_BASE || "").trim();
  if (!type && key) type = base.includes("pro-api") ? "pro" : "demo";
  if (!base) base = type === "pro" ? "https://pro-api.coingecko.com/api/v3" : "https://api.coingecko.com/api/v3";
  const headers = { accept: "application/json", "user-agent": "solana-daily-recap/0.1" };
  if (key) headers[type === "pro" ? "x-cg-pro-api-key" : "x-cg-demo-api-key"] = key;
  // Keyless allows 1 contract address per token_price call; Demo/Pro allow batches.
  const batch = key ? (type === "pro" ? 100 : 30) : 1;
  const maxUnmapped = Number(process.env.WALLET_MAX_UNMAPPED || (key ? 100 : 5));
  return { base: base.replace(/\/$/, ""), headers, batch, maxUnmapped, keyed: !!key, plan: key ? type : "public" };
}

const cache = new Map();
export async function cachedJson(url, init, ttlMs) {
  const k = url + (init?.body || "");
  const hit = cache.get(k);
  if (hit && Date.now() - hit.t < ttlMs) return hit.v;
  const r = await fetch(url, init);
  const text = await r.text();
  let v;
  try { v = JSON.parse(text); } catch { v = { error: text.slice(0, 200) }; }
  if (!r.ok) {
    const err = new Error(`upstream ${r.status}`);
    err.status = r.status; err.body = v;
    throw err;
  }
  cache.set(k, { t: Date.now(), v });
  return v;
}

export function query(req) {
  if (req.query) return req.query;
  const u = new URL(req.url, "http://localhost");
  return Object.fromEntries(u.searchParams.entries());
}

export async function body(req) {
  if (req.body !== undefined) return typeof req.body === "string" ? JSON.parse(req.body) : req.body;
  const chunks = [];
  for await (const c of req) chunks.push(c);
  return JSON.parse(Buffer.concat(chunks).toString() || "{}");
}

export function send(res, status, obj) {
  res.statusCode = status;
  res.setHeader("content-type", "application/json");
  res.setHeader("cache-control", "no-store");
  res.end(JSON.stringify(obj));
}

export const BASE58 = /^[1-9A-HJ-NP-Za-km-z]{32,44}$/;
