// POST /api/rpc  { address }  ->  SOL balance + SPL / Token-2022 balances for a wallet.
// Read-only: only getBalance and getTokenAccountsByOwner are ever called.
// Proxied because public Solana RPCs reject these calls from browser origins.
import { BASE58, body, send } from "./_lib.js";

const TOKEN = "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA";
const TOKEN22 = "TokenzQdBNbLqP5VEhdkAS6EPFLC1PHnBqCXEpPxuEb";

async function rpc(url, method, params) {
  const r = await fetch(url, {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify({ jsonrpc: "2.0", id: 1, method, params }),
  });
  const j = await r.json();
  if (j.error) throw Object.assign(new Error(j.error.message), { status: 502 });
  return j.result;
}

export default async function handler(req, res) {
  if (req.method !== "POST") return send(res, 405, { error: "POST only" });
  let address;
  try { ({ address } = await body(req)); } catch { return send(res, 400, { error: "bad JSON" }); }
  if (!BASE58.test(address || "")) return send(res, 400, { error: "not a Solana address" });
  const url = process.env.SOLANA_RPC_URL || "https://api.mainnet-beta.solana.com";
  try {
    const [bal, t1, t2] = await Promise.all([
      rpc(url, "getBalance", [address]),
      rpc(url, "getTokenAccountsByOwner", [address, { programId: TOKEN }, { encoding: "jsonParsed" }]),
      rpc(url, "getTokenAccountsByOwner", [address, { programId: TOKEN22 }, { encoding: "jsonParsed" }]),
    ]);
    const byMint = {};
    for (const a of [...t1.value, ...t2.value]) {
      const info = a.account.data.parsed.info;
      const amt = info.tokenAmount;
      if (!amt.uiAmount) continue;
      const m = (byMint[info.mint] ||= { mint: info.mint, amount: 0, decimals: amt.decimals });
      m.amount += amt.uiAmount;
    }
    send(res, 200, {
      address,
      slot: t1.context?.slot,
      sol: bal.value / 1e9,
      tokens: Object.values(byMint),
      token_accounts: t1.value.length + t2.value.length,
    });
  } catch (e) {
    send(res, e.status || 502, { error: String(e.message || e) });
  }
}
