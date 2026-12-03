// Solana Action: "Stamp today's recap onchain" (+ optional SOL tip to the creator).
//   GET     /api/actions/stamp[?date=YYYY-MM-DD]   -> ActionGetResponse (icon, title, links.actions)
//   POST    /api/actions/stamp?date=..&tip=..      -> { type: "transaction", transaction: base64 }
//   OPTIONS                                        -> CORS preflight
// Spec: https://solana.com/docs/advanced/actions
import { PublicKey } from "@solana/web3.js";
import { MAX_TIP_SOL, actionHeaders, baseUrl, buildStampTransaction, cluster, latestDate, loadRecap, queryOf,
  readJsonBody, send, tipAddress } from "../_stamp.js";

const pct = (v) => (v >= 0 ? "+" : "") + v.toFixed(1) + "%";
const price = (v) => "$" + (v >= 1 ? v.toFixed(2) : v.toPrecision(3));

export default async function handler(req, res) {
  const q = queryOf(req);
  const c = cluster(q.cluster);
  const headers = actionHeaders(c);
  if (req.method === "OPTIONS") return send(res, 200, headers, {});
  try {
    const date = q.date || (await latestDate(req));
    const r = await loadRecap(req, date);
    const base = baseUrl(req);
    const href = (extra) => `/api/actions/stamp?date=${date}${c === "devnet" ? "&cluster=devnet" : ""}${extra}`;

    if (req.method === "GET") {
      const s = r.recap.sol, e = r.recap.ecosystem, g = r.recap.global;
      const tip = tipAddress();
      const actions = [{ type: "transaction", label: "Stamp it", href: href("&tip=0") }];
      if (tip) {
        actions.push({ type: "transaction", label: "Stamp + tip 0.01 SOL", href: href("&tip=0.01") },
          { type: "transaction", label: "Stamp + tip 0.05 SOL", href: href("&tip=0.05") },
          { type: "transaction", label: "Stamp + tip", href: href("&tip={amount}"),
            parameters: [{ type: "number", name: "amount", label: "Custom tip in SOL", required: true, min: 0.001, max: MAX_TIP_SOL }] });
      }
      return send(res, 200, headers, {
        type: "action",
        icon: `${base}/data/${date}/card.png`,
        title: `Solana Daily Recap · ${date}`,
        description:
          `SOL ${price(s.price)} (${pct(s.change_24h)} 24h) vs crypto market ${pct(g.mcap_change_24h)}. ` +
          `${e.up} of ${e.universe_count} liquid Solana coins rose. ` +
          `Stamp the SHA-256 of this verified recap (${r.checks ? `${r.checks.passed}/${r.checks.passed + r.checks.failed} checks` : "unverified"}) ` +
          `on Solana so anyone can prove the numbers were not changed later` + (tip ? ", and optionally tip the creator." : ".") +
          ` Data provided by CoinGecko.`,
        label: "Stamp it",
        disabled: !r.verified,
        ...(r.verified ? {} : { error: { message: "This recap has not passed verification yet." } }),
        links: { actions },
      });
    }

    if (req.method !== "POST") return send(res, 405, headers, { message: "method not allowed" });
    if (!r.verified) return send(res, 400, headers, { message: "Only verified recaps can be stamped." });
    let body;
    try { body = await readJsonBody(req); } catch { return send(res, 400, headers, { message: "invalid JSON body" }); }
    let account;
    try { account = new PublicKey(body.account).toBase58(); } catch {
      return send(res, 400, headers, { message: 'Invalid "account" provided' });
    }
    let tipSol = Number(q.tip ?? q.amount ?? 0) || 0;
    if (body.data?.amount !== undefined && String(q.tip).includes("{")) tipSol = Number(body.data.amount) || 0;
    if (tipSol < 0 || tipSol > MAX_TIP_SOL || !Number.isFinite(tipSol)) {
      return send(res, 400, headers, { message: `Tip must be between 0 and ${MAX_TIP_SOL} SOL` });
    }
    if (tipSol > 0 && !tipAddress()) tipSol = 0;
    const { tx, lamports } = await buildStampTransaction({ account, date, sha256: r.sha256, tipSol, c });
    // Same shape @solana/actions' createPostResponse returns for a VersionedTransaction.
    const payload = {
        type: "transaction",
        transaction: Buffer.from(tx.serialize()).toString("base64"),
        message: `Stamps recap ${date} (sha256 ${r.sha256.slice(0, 12)}…) on Solana` +
          (lamports ? ` and tips ${lamports / 1e9} SOL. Thank you!` : "."),
        links: {
          next: {
            type: "inline",
            action: {
              type: "completed",
              icon: `${base}/data/${date}/card.png`,
              title: "Recap stamped on Solana",
              description: `Anyone can now check recap ${date} against this transaction at ${base}/?day=${date}#verify`,
              label: "Stamped",
            },
          },
        },
    };
    return send(res, 200, headers, payload);
  } catch (err) {
    return send(res, err.status || 500, headers, { message: String(err.message || err) });
  }
}
