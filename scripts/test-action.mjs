// End-to-end checks for the Solana Action (no funds move: transactions are only simulated).
// Usage: npm run dev (other shell), then: node scripts/test-action.mjs [baseUrl]
import { createHash } from "node:crypto";
import { Connection, Keypair, PublicKey, SystemProgram, ComputeBudgetProgram, VersionedTransaction, clusterApiUrl } from "@solana/web3.js";

const BASE = process.argv[2] || "http://localhost:8787";
const FUNDED_MAINNET = "5tzFkiKscXHK5ZXCGbXZxdw7gTjjD1mBwuoFbhUvuAi9"; // public, funded; simulation only
const MEMO = "MemoSq4gqABAXKb96qnH8TysNcWxMyWCqXgDLGmfcHr";
let pass = 0, fail = 0;
const ok = (cond, label, extra = "") => { cond ? pass++ : fail++; console.log(`${cond ? "PASS" : "FAIL"}  ${label}${extra ? "  " + extra : ""}`); };

const idx = await (await fetch(`${BASE}/data/index.json`)).json();
const date = idx.days[0].date;
const served = Buffer.from(await (await fetch(`${BASE}/data/${date}/recap.json`)).arrayBuffer());
const sha = createHash("sha256").update(served).digest("hex");
console.log(`recap ${date} sha256 ${sha}\n`);

// --- actions.json ---
let r = await fetch(`${BASE}/actions.json`);
const aj = await r.json();
ok(r.headers.get("access-control-allow-origin") === "*", "actions.json served with CORS *");
ok(aj.rules?.some((x) => x.apiPath.startsWith("/api/actions")), "actions.json maps paths to /api/actions", JSON.stringify(aj.rules));

// --- OPTIONS ---
r = await fetch(`${BASE}/api/actions/stamp`, { method: "OPTIONS" });
ok(r.status === 200 && r.headers.get("access-control-allow-methods")?.includes("POST"), "OPTIONS preflight 200 with CORS methods");

for (const cluster of ["mainnet-beta", "devnet"]) {
  const q = cluster === "devnet" ? "&cluster=devnet" : "";
  console.log(`\n=== cluster ${cluster} ===`);
  // --- GET ---
  r = await fetch(`${BASE}/api/actions/stamp?date=${date}${q}`);
  const meta = await r.json();
  ok(r.status === 200, "GET 200");
  ok(r.headers.get("x-action-version") === "2.4", "X-Action-Version header", r.headers.get("x-action-version"));
  const chain = cluster === "devnet" ? "solana:EtWTRABZaYq6iMfeYKouRu166VU2xqa1" : "solana:5eykt4UsFv8P8NJdTREpY1vzqKqZKvdp";
  ok(r.headers.get("x-blockchain-ids") === chain, "X-Blockchain-Ids header", r.headers.get("x-blockchain-ids"));
  ok(r.headers.get("access-control-allow-origin") === "*", "GET CORS *");
  ok(meta.type === "action" && meta.title && meta.description && meta.label, "GET has type/title/description/label");
  ok(/^https?:\/\/.+\.png$/.test(meta.icon), "icon is an absolute PNG URL", meta.icon);
  const icon = await fetch(meta.icon);
  ok(icon.ok && icon.headers.get("content-type") === "image/png", "icon resolves to image/png");
  ok(Array.isArray(meta.links?.actions) && meta.links.actions.length >= 1, `links.actions has ${meta.links?.actions?.length} actions`,
    meta.links?.actions?.map((a) => a.label).join(" | "));
  ok(meta.links.actions.every((a) => a.type === "transaction" && a.href.startsWith("/api/actions/stamp")), "every linked action is a transaction with a relative href");

  // --- POST for each linked action ---
  const conn = new Connection(cluster === "devnet" ? clusterApiUrl("devnet") : clusterApiUrl("mainnet-beta"), "confirmed");
  const accounts = cluster === "devnet" ? [Keypair.generate().publicKey.toBase58()] : [FUNDED_MAINNET, Keypair.generate().publicKey.toBase58()];
  for (const a of meta.links.actions) {
    for (const account of accounts) {
      const href = a.href.replace("{amount}", "0.02");
      const label = `${a.label} / ${account === FUNDED_MAINNET ? "funded mainnet acct" : "random acct"}`;
      r = await fetch(BASE + href, { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify({ account, type: "transaction" }) });
      const post = await r.json();
      ok(r.status === 200 && post.type === "transaction" && typeof post.transaction === "string", `POST 200 transaction [${label}]`);
      const tx = VersionedTransaction.deserialize(Buffer.from(post.transaction, "base64"));
      const m = tx.message, keys = m.staticAccountKeys;
      ok(keys[0].toBase58() === account, "  fee payer = account");
      ok(tx.signatures.every((s) => s.every((b) => b === 0)), "  unsigned (user signs in wallet)");
      ok(m.recentBlockhash && m.recentBlockhash.length >= 32, "  has recent blockhash", m.recentBlockhash);
      const progs = m.compiledInstructions.map((ix) => keys[ix.programIdIndex].toBase58());
      ok(JSON.stringify(progs) === JSON.stringify([ComputeBudgetProgram.programId.toBase58(), SystemProgram.programId.toBase58(), MEMO]),
        "  instructions = [ComputeBudget, System.transfer, Memo]");
      const tr = m.compiledInstructions[1];
      const lamports = Number(Buffer.from(tr.data).readBigUInt64LE(4));
      const refs = tr.accountKeyIndexes.slice(2).map((i) => keys[i].toBase58());
      const dateRef = new PublicKey(createHash("sha256").update(`solana-daily-recap:${date}`).digest()).toBase58();
      ok(refs.includes(dateRef), "  transfer carries the date reference key", dateRef);
      const memo = Buffer.from(m.compiledInstructions[2].data).toString();
      ok(memo === `solana-daily-recap|v1|${date}|sha256=${sha}`, "  memo = recap date + SHA-256 of served recap.json", memo);
      console.log(`        tip lamports ${lamports} -> ${keys[tr.accountKeyIndexes[1]].toBase58()}`);
      // simulate (no signatures needed, nothing is sent)
      const sim = await conn.simulateTransaction(tx, { sigVerify: false, replaceRecentBlockhash: false });
      const logs = sim.value.logs || [];
      console.log(`        simulate: err=${JSON.stringify(sim.value.err)} units=${sim.value.unitsConsumed}`);
      if (logs.length) console.log(logs.map((l) => "          " + l).join("\n"));
      if (account === FUNDED_MAINNET) ok(sim.value.err === null && logs.some((l) => l.includes(`Memo (len`)), "  simulation succeeds and memo program logs the stamp");
      else ok(["AccountNotFound", "InvalidAccountForFee"].includes(sim.value.err), "  random unfunded acct: fails only for missing fee funds", JSON.stringify(sim.value.err));
      // verifier endpoint decodes the unsigned tx and matches the hash
      if (account === accounts[0]) {
        const v = await (await fetch(`${BASE}/api/stamps${q ? "?" + q.slice(1) : ""}`, { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify({ transaction: post.transaction }) })).json();
        ok(v.stamps?.[0]?.match === true, "  /api/stamps decodes the tx and the hash matches the published recap");
      }
    }
  }
  // lookup by reference (no stamps sent by this test, so expect an empty list, not an error)
  const look = await (await fetch(`${BASE}/api/stamps?date=${date}${q}`)).json();
  ok(Array.isArray(look.stamps), `/api/stamps?date lookup works (${look.stamps?.length} stamps found)`, look.reference);
}

// --- error handling ---
r = await fetch(`${BASE}/api/actions/stamp?date=${date}&tip=0`, { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify({ account: "not-a-key" }) });
ok(r.status === 400 && (await r.json()).message, "POST bad account -> 400 with message");
r = await fetch(`${BASE}/api/actions/stamp?date=${date}&tip=999`, { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify({ account: FUNDED_MAINNET }) });
ok(r.status === 400, "POST tip above max -> 400");
r = await fetch(`${BASE}/api/actions/stamp?date=1999-01-01`);
ok(r.status === 404, "GET unknown date -> 404");

console.log(`\n${pass} passed, ${fail} failed`);
process.exit(fail ? 1 : 0);
