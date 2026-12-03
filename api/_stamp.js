// Shared logic for the "Stamp today's recap onchain" Solana Action and its verifier.
//
// A stamp is one transaction signed by the user's wallet:
//   1. ComputeBudget: small compute limit (keeps fees minimal)
//   2. SystemProgram.transfer: the optional tip to RECAP_TIP_ADDRESS, or 0 lamports to self.
//      Two read-only "reference" keys are appended (Solana Pay style) so stamps can be found
//      with getSignaturesForAddress: one per recap date and one for the whole app.
//   3. SPL Memo v2: "solana-daily-recap|v1|<date>|sha256=<hex of recap.json>"
import { createHash } from "node:crypto";
import { readFile } from "node:fs/promises";
import { join, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { ComputeBudgetProgram, Connection, LAMPORTS_PER_SOL, PublicKey, SystemProgram, TransactionInstruction,
  TransactionMessage, VersionedTransaction, clusterApiUrl } from "@solana/web3.js";

export const MEMO_PROGRAM_ID = new PublicKey("MemoSq4gqABAXKb96qnH8TysNcWxMyWCqXgDLGmfcHr");
export const MEMO_PREFIX = "solana-daily-recap|v1|";
export const ACTION_VERSION = "2.4";
const ROOT = resolve(fileURLToPath(import.meta.url), "../..");

export function cluster(q) {
  const c = (q || process.env.SOLANA_CLUSTER || "mainnet-beta").toLowerCase();
  return c === "devnet" ? "devnet" : "mainnet-beta";
}
export function rpcUrl(c) {
  if (c === "devnet") return process.env.DEVNET_RPC_URL || clusterApiUrl("devnet");
  return process.env.ACTIONS_RPC_URL || process.env.SOLANA_RPC_URL || clusterApiUrl("mainnet-beta");
}
// Same values @solana/actions exports as ACTIONS_CORS_HEADERS / BLOCKCHAIN_IDS. They are inlined here so the
// serverless functions do not depend on that package's mixed ESM/CJS layout (it failed to load on Vercel).
export const BLOCKCHAIN_IDS = {
  mainnet: "solana:5eykt4UsFv8P8NJdTREpY1vzqKqZKvdp",
  devnet: "solana:EtWTRABZaYq6iMfeYKouRu166VU2xqa1",
};
export const ACTIONS_CORS_HEADERS = {
  "Access-Control-Allow-Origin": "*",
  "Access-Control-Allow-Methods": "GET,POST,PUT,OPTIONS",
  "Access-Control-Allow-Headers": "Content-Type, Authorization, Content-Encoding, Accept-Encoding, X-Accept-Action-Version, X-Accept-Blockchain-Ids",
  "Access-Control-Expose-Headers": "X-Action-Version, X-Blockchain-Ids",
  "Content-Type": "application/json",
};
export function actionHeaders(c) {
  return { ...ACTIONS_CORS_HEADERS, "X-Blockchain-Ids": c === "devnet" ? BLOCKCHAIN_IDS.devnet : BLOCKCHAIN_IDS.mainnet,
    "X-Action-Version": ACTION_VERSION };
}
export const chainIdOf = (c) => (c === "devnet" ? BLOCKCHAIN_IDS.devnet : BLOCKCHAIN_IDS.mainnet);

/** Deterministic, off-curve-agnostic reference keys (never signers, never funded). */
export const dateReference = (date) => new PublicKey(createHash("sha256").update(`solana-daily-recap:${date}`).digest());
export const appReference = () => new PublicKey(createHash("sha256").update("solana-daily-recap").digest());

export const memoText = (date, sha) => `${MEMO_PREFIX}${date}|sha256=${sha}`;
export function parseMemo(text) {
  const m = /^solana-daily-recap\|v1\|(\d{4}-\d{2}-\d{2})\|sha256=([0-9a-f]{64})$/.exec(text || "");
  return m ? { date: m[1], sha256: m[2] } : null;
}

export function baseUrl(req) {
  if (process.env.PUBLIC_BASE_URL) return process.env.PUBLIC_BASE_URL.replace(/\/$/, "");
  const h = req.headers || {};
  const proto = (h["x-forwarded-proto"] || "").split(",")[0] || (String(h.host || "").startsWith("localhost") ? "http" : "https");
  return `${proto}://${h["x-forwarded-host"] || h.host}`;
}

/** Fetch a published file exactly as served (so the hash matches what readers download). */
async function published(req, rel) {
  try {
    const r = await fetch(`${baseUrl(req)}/${rel}`, { cache: "no-store" });
    if (r.ok) return Buffer.from(await r.arrayBuffer());
  } catch { /* fall back to the bundled file */ }
  return readFile(join(ROOT, "web", rel));
}

export async function latestDate(req) {
  const idx = JSON.parse((await published(req, "data/index.json")).toString());
  return idx.days[0]?.date;
}

/** Load a recap, its SHA-256 and its verification status. Throws if missing. */
export async function loadRecap(req, date) {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(date || "")) throw Object.assign(new Error("bad date"), { status: 400 });
  let bytes;
  try { bytes = await published(req, `data/${date}/recap.json`); } catch {
    throw Object.assign(new Error(`no recap for ${date}`), { status: 404 });
  }
  let verification = "";
  try { verification = (await published(req, `data/${date}/verification.txt`)).toString(); } catch { /* none */ }
  const m = /(\d+) checks passed, (\d+) failed/.exec(verification);
  return {
    date, recap: JSON.parse(bytes.toString()), sha256: createHash("sha256").update(bytes).digest("hex"),
    checks: m ? { passed: Number(m[1]), failed: Number(m[2]) } : null,
    verified: !!m && m[2] === "0",
  };
}

export function tipAddress() {
  const a = (process.env.RECAP_TIP_ADDRESS || "").trim();
  if (!a) return null;
  try { return new PublicKey(a); } catch { return null; }
}

export const MAX_TIP_SOL = Number(process.env.RECAP_MAX_TIP_SOL || 5);

export async function buildStampTransaction({ account, date, sha256, tipSol, c }) {
  const payer = new PublicKey(account);
  const tipTo = tipAddress();
  const lamports = tipTo && tipSol > 0 ? Math.round(tipSol * LAMPORTS_PER_SOL) : 0;
  const transfer = SystemProgram.transfer({ fromPubkey: payer, toPubkey: lamports ? tipTo : payer, lamports });
  transfer.keys.push({ pubkey: dateReference(date), isSigner: false, isWritable: false },
    { pubkey: appReference(), isSigner: false, isWritable: false });
  const memo = new TransactionInstruction({
    programId: MEMO_PROGRAM_ID,
    keys: [{ pubkey: payer, isSigner: true, isWritable: false }],
    data: Buffer.from(memoText(date, sha256), "utf8"),
  });
  const conn = new Connection(rpcUrl(c), "confirmed");
  const { blockhash, lastValidBlockHeight } = await conn.getLatestBlockhash();
  const message = new TransactionMessage({
    payerKey: payer, recentBlockhash: blockhash,
    instructions: [ComputeBudgetProgram.setComputeUnitLimit({ units: 80_000 }), transfer, memo],
  }).compileToV0Message();
  return { tx: new VersionedTransaction(message), lamports, tipTo, blockhash, lastValidBlockHeight };
}

/** Decode a (signed or unsigned) stamp transaction into the fields a verifier needs. */
export function decodeStamp(tx) {
  const msg = tx.message;
  const keys = msg.staticAccountKeys;
  const out = { feePayer: keys[0].toBase58(), memo: null, tipLamports: 0, tipTo: null, references: [] };
  for (const ix of msg.compiledInstructions) {
    const pid = keys[ix.programIdIndex];
    if (pid.equals(MEMO_PROGRAM_ID)) out.memo = Buffer.from(ix.data).toString("utf8");
    if (pid.equals(SystemProgram.programId) && ix.data[0] === 2) {
      out.tipLamports = Number(Buffer.from(ix.data).readBigUInt64LE(4));
      out.tipTo = keys[ix.accountKeyIndexes[1]].toBase58();
      out.references = ix.accountKeyIndexes.slice(2).map((i) => keys[i].toBase58());
    }
  }
  out.parsed = parseMemo(out.memo);
  return out;
}

export function send(res, status, headers, obj) {
  res.statusCode = status;
  for (const [k, v] of Object.entries(headers)) res.setHeader(k, v);
  res.end(JSON.stringify(obj));
}

export async function readJsonBody(req) {
  if (req.body !== undefined) return typeof req.body === "string" ? JSON.parse(req.body || "{}") : req.body;
  const chunks = [];
  for await (const ch of req) chunks.push(ch);
  return JSON.parse(Buffer.concat(chunks).toString() || "{}");
}

export function queryOf(req) {
  if (req.query) return req.query;
  return Object.fromEntries(new URL(req.url, "http://x").searchParams.entries());
}
