// Verifier for recap stamps (used by the dashboard's "Onchain proof" panel).
//   GET  /api/stamps?date=YYYY-MM-DD[&cluster=devnet]   -> stamps found via the date reference key
//   GET  /api/stamps?signature=<sig>[&cluster=devnet]   -> one transaction
//   POST /api/stamps { transaction: base64 }            -> decode an (unsigned) Action transaction
// Each result says whether the memo hash equals the SHA-256 of the published recap.json.
import { Connection, VersionedTransaction } from "@solana/web3.js";
import { cluster, dateReference, decodeStamp, loadRecap, parseMemo, queryOf, readJsonBody, rpcUrl } from "./_stamp.js";

function out(res, status, obj) {
  res.statusCode = status;
  res.setHeader("content-type", "application/json");
  res.setHeader("access-control-allow-origin", "*");
  res.setHeader("cache-control", "no-store");
  res.end(JSON.stringify(obj));
}

async function withMatch(req, item) {
  if (!item.parsed) return { ...item, match: false, reason: "not a recap stamp memo" };
  try {
    const r = await loadRecap(req, item.parsed.date);
    return { ...item, published_sha256: r.sha256, match: r.sha256 === item.parsed.sha256 };
  } catch (e) {
    return { ...item, match: false, reason: String(e.message) };
  }
}

async function fromSignature(conn, sig) {
  const t = await conn.getTransaction(sig, { maxSupportedTransactionVersion: 0, commitment: "confirmed" });
  if (!t) return null;
  const vtx = new VersionedTransaction(t.transaction.message, t.transaction.signatures.map((s) => Buffer.alloc(64)));
  const d = decodeStamp(vtx);
  return { signature: sig, slot: t.slot, blockTime: t.blockTime, err: t.meta?.err ?? null, ...d };
}

export default async function handler(req, res) {
  if (req.method === "OPTIONS") return out(res, 200, {});
  const q = queryOf(req);
  const c = cluster(q.cluster);
  const conn = new Connection(rpcUrl(c), "confirmed");
  try {
    if (req.method === "POST") {
      const { transaction } = await readJsonBody(req);
      const tx = VersionedTransaction.deserialize(Buffer.from(String(transaction || ""), "base64"));
      return out(res, 200, { cluster: c, source: "unsigned transaction", stamps: [await withMatch(req, decodeStamp(tx))] });
    }
    if (q.signature) {
      const s = await fromSignature(conn, q.signature);
      if (!s) return out(res, 404, { error: "transaction not found on " + c });
      return out(res, 200, { cluster: c, source: "signature", stamps: [await withMatch(req, s)] });
    }
    if (!/^\d{4}-\d{2}-\d{2}$/.test(q.date || "")) return out(res, 400, { error: "date or signature required" });
    const ref = dateReference(q.date);
    const sigs = await conn.getSignaturesForAddress(ref, { limit: 20 });
    const stamps = [];
    for (const s of sigs) {
      try {
        const d = await fromSignature(conn, s.signature);
        if (d) stamps.push(await withMatch(req, d));
      } catch (e) {
        stamps.push({ signature: s.signature, blockTime: s.blockTime, match: false, reason: String(e.message).slice(0, 160) });
      }
    }
    stamps.sort((a, b) => (a.blockTime || 0) - (b.blockTime || 0));
    return out(res, 200, { cluster: c, source: "reference", reference: ref.toBase58(), stamps });
  } catch (e) {
    return out(res, 500, { error: String(e.message || e) });
  }
}
export { parseMemo };
