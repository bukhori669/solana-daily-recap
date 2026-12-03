// Solana Daily Recap dashboard. Static: reads ./data/index.json + ./data/<day>/recap.json.
// Wallet recap calls /api/rpc (Solana mainnet, read-only) and /api/prices (CoinGecko).
const $ = (s) => document.querySelector(s);
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

// Same formatting rules as recap/fmt.py so dashboard, thread and video agree.
const usd = (v) => {
  if (v == null) return "n/a";
  const a = Math.abs(v);
  if (a >= 1e12) return `$${(v / 1e12).toFixed(2)}T`;
  if (a >= 1e9) return `$${(v / 1e9).toFixed(2)}B`;
  if (a >= 1e6) return `$${(v / 1e6).toFixed(1)}M`;
  if (a >= 1e3) return `$${(v / 1e3).toFixed(1)}K`;
  return `$${v.toFixed(0)}`;
};
const price = (v) => {
  if (v == null) return "n/a";
  if (v >= 1000) return "$" + Math.round(v).toLocaleString("en-US");
  if (v >= 1) return "$" + v.toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  if (v >= 0.01) return "$" + v.toFixed(4);
  return "$" + Number(v.toPrecision(3)).toString();
};
const pct = (v, d = 1) => {
  if (v == null) return "n/a";
  if (Number(v.toFixed(d)) === 0) v = 0; // avoid "-0.0%"
  return (v >= 0 ? "+" : "") + v.toFixed(d) + "%";
};
const cls = (v) => (Number((v ?? 0).toFixed(1)) >= 0 ? "up" : "down");
const short = (a) => a.slice(0, 4) + "…" + a.slice(-4);

let recap = null;

async function init() {
  const idx = await (await fetch("data/index.json", { cache: "no-store" })).json();
  const sel = $("#day");
  sel.innerHTML = idx.days.map((d) => `<option value="${d.date}">${d.date}  ·  SOL ${pct(d.sol_change_24h)}</option>`).join("");
  const want = new URLSearchParams(location.search).get("day");
  if (want && idx.days.some((d) => d.date === want)) sel.value = want;
  sel.onchange = () => load(sel.value);
  await load(sel.value);
  const w = new URLSearchParams(location.search).get("wallet");
  if (w) { $("#waddr").value = w; walletRecap(w); }
}

async function load(day) {
  const bytes = await (await fetch(`data/${day}/recap.json`, { cache: "no-store" })).arrayBuffer();
  recap = JSON.parse(new TextDecoder().decode(bytes));
  setupVerify(day, bytes);
  const r = recap, s = r.sol, g = r.global, e = r.ecosystem;
  const t = new Date(r.generated_at);
  $("#asof").textContent = `${t.toUTCString().slice(5, 16)} · as of ${t.toISOString().slice(11, 16)} UTC`;
  $("#headline").innerHTML = `SOL ${price(s.price)} <span class="${cls(s.change_24h)}">${pct(s.change_24h)}</span>`;
  const sv = r.insights.find((i) => i.id === "sol_vs_market");
  $("#lede").textContent = sv ? sv.text : "";
  $("#kpis").innerHTML = [
    ["Crypto market cap", usd(g.total_mcap_usd), pct(g.mcap_change_24h) + " 24h", g.mcap_change_24h],
    ["Solana coins up", `${e.up} / ${e.universe_count}`, `median ${pct(e.median_change)}`, e.median_change],
    ["SOL 24h volume", usd(s.volume_24h), `7d ${pct(s.change_7d)}`, s.change_7d],
    ["BTC dominance", g.btc_dominance.toFixed(1) + "%", `SOL share ${g.sol_dominance.toFixed(2)}%`, null],
  ].map(([l, v, sub, c]) => `<div class="kpi"><div class="l">${l}</div><div class="v">${v}</div><div class="s ${c == null ? "muted" : cls(c)}">${sub}</div></div>`).join("");

  $("#range").textContent = `${price(s.ohlc_low)} to ${price(s.ohlc_high)} · ${s.ohlc_range_pct.toFixed(1)}% range`;
  $("#solchart").innerHTML = lineChart(s.ohlc, s.change_24h >= 0 ? "#14f195" : "#ff5c70");
  $("#insights").innerHTML = r.insights.map((i) => `<li><b>${esc(i.title)}</b>${esc(i.text)}</li>`).join("");
  $("#gainers").innerHTML = bars(r.gainers, true);
  $("#losers").innerHTML = bars(r.losers, false);
  $("#universe").textContent = `Universe: ${e.filters}.`;

  $("#breadth-sub").textContent = `${e.up} up · ${e.down} down · ${e.universe_count - e.up - e.down} flat · median ${pct(e.median_change)}`;
  $("#breadth").innerHTML = Array.from({ length: e.universe_count }, (_, i) =>
    `<i class="${i < e.up ? "u" : i < e.up + e.down ? "d" : "f"}"></i>`).join("");

  const tr = r.trending;
  $("#tp-sub").textContent = `${tr.under_72h} of ${tr.count} under 3 days old · ${tr.buy_share?.toFixed(0)}% buys`;
  $("#pools").innerHTML = `<tr><th>Pool</th><th>DEX</th><th class="r">24h vol</th><th class="r">24h</th><th class="r">Liquidity</th><th class="r">Age</th></tr>` +
    [...r.trending_pools].sort((a, b) => b.volume_h24 - a.volume_h24).slice(0, 8).map((p) =>
      `<tr><td><a href="${p.url}?utm_source=solana-daily-recap&utm_medium=referral" target="_blank" rel="noopener">${esc(p.name)}</a></td><td class="muted">${esc(p.dex)}</td>
      <td class="r">${usd(p.volume_h24)}</td><td class="r ${cls(p.price_change_h24)}">${pct(p.price_change_h24)}</td>
      <td class="r">${usd(p.reserve_usd)}</td><td class="r muted">${age(p.age_hours)}</td></tr>`).join("");

  const np = r.new_pools;
  $("#np-sub").textContent = `${np.count} most recent pools`;
  $("#newpools").innerHTML = `<div class="stats">
      <div class="stat"><div class="l">Appeared in</div><div class="v">${minutes(np.window_minutes)}</div></div>
      <div class="stat"><div class="l">Under $10K liquidity</div><div class="v down">${np.under_10k} of ${np.count}</div></div>
      <div class="stat"><div class="l">Median liquidity</div><div class="v">${usd(np.median_reserve)}</div></div>
      <div class="stat"><div class="l">DEXes</div><div class="v small">${Object.entries(np.dex_counts).map(([k, v]) => `${esc(k)} ${v}`).join("<br>")}</div></div>
    </div>
    <p class="muted small">Deepest new pools: ${np.deepest.map((p) => `<a href="${p.url}" target="_blank" rel="noopener">${esc(p.name)}</a> (${usd(p.reserve_usd)})`).join(", ")}</p>`;

  $("#thread").innerHTML = r.thread.map((p, i) =>
    `<li><div>${esc(p)}</div><div class="meta"><span>${i + 1}/${r.thread.length} · ${[...p].length} chars</span><button class="ghost sm" data-i="${i}">Copy</button></div></li>`).join("");
  $("#thread").onclick = (ev) => { const i = ev.target.dataset?.i; if (i != null) copy(r.thread[i], ev.target); };
  $("#copyall").onclick = (ev) => copy(r.thread.join("\n\n"), ev.target);

  if (r.video) {
    $("#video").hidden = false; $("#novideo").hidden = true;
    $("#video").src = `data/${r.date}/${r.video}`; $("#video").poster = `data/${r.date}/poster.jpg`; $("#vdl").href = `data/${r.date}/${r.video}`; $("#vdl").hidden = false;
  } else { $("#video").hidden = true; $("#novideo").hidden = false; $("#vdl").hidden = true; }

  $("#plan").textContent = `CoinGecko API plan: ${r.api_plan}`;
  $("#sources").innerHTML = Object.entries(r.sources).map(([k, v]) => `<li>${esc(v.endpoint)} <span>· ${v.fetched_at}</span></li>`).join("");
}

const age = (h) => (h == null ? "" : h < 1 ? `${Math.round(h * 60)}m` : h < 48 ? `${h.toFixed(0)}h` : `${(h / 24).toFixed(0)}d`);
const minutes = (m) => (m == null ? "n/a" : m < 1 ? "under a minute" : m < 1.5 ? "about 1 minute" : m < 120 ? `${m.toFixed(0)} minutes` : `${(m / 60).toFixed(1)} hours`);

function bars(items, pos) {
  const mx = Math.max(...items.map((x) => Math.abs(x.change_24h))) || 1;
  return items.map((x) => `<div class="bar"><div><span class="sym">${esc(x.symbol)}</span><span class="nm">${esc(x.name)}</span></div>
    <div class="track"><div class="fill ${pos ? "pos" : "neg"}" style="width:${(Math.abs(x.change_24h) / mx) * 100}%">${pct(x.change_24h)}</div></div>
    <div class="px">${price(x.price)}<span>mcap ${usd(x.market_cap)}</span></div></div>`).join("");
}

function lineChart(ohlc, col) {
  const W = 640, H = 330, P = 40;
  const closes = ohlc.map((r) => r[4]);
  const lo = Math.min(...ohlc.map((r) => r[3])), hi = Math.max(...ohlc.map((r) => r[2]));
  const pad = (hi - lo) * 0.1 || 1, a = lo - pad, b = hi + pad;
  const x = (i) => P + (i / (closes.length - 1)) * (W - P - 8);
  const y = (v) => H - 22 - ((v - a) / (b - a)) * (H - 40);
  const d = closes.map((c, i) => `${i ? "L" : "M"}${x(i).toFixed(1)},${y(c).toFixed(1)}`).join("");
  const grid = [0, 1, 2, 3].map((k) => { const v = a + (k / 3) * (b - a); return `<line x1="${P}" x2="${W - 8}" y1="${y(v)}" y2="${y(v)}" stroke="#272d42"/><text x="2" y="${y(v) + 4}" fill="#8c94ac" font-size="11">${price(v)}</text>`; }).join("");
  const t0 = new Date(ohlc[0][0]), t1 = new Date(ohlc[ohlc.length - 1][0]);
  const lab = (t) => t.toISOString().slice(11, 16) + " UTC";
  return `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="SOL price, last 24 hours">
    <defs><linearGradient id="gf" x1="0" x2="0" y1="0" y2="1"><stop offset="0" stop-color="${col}" stop-opacity=".35"/><stop offset="1" stop-color="${col}" stop-opacity="0"/></linearGradient></defs>
    ${grid}<path d="${d}L${x(closes.length - 1)},${H - 22}L${x(0)},${H - 22}Z" fill="url(#gf)"/><path d="${d}" fill="none" stroke="${col}" stroke-width="2.5" stroke-linejoin="round"/>
    <text x="${P}" y="${H - 4}" fill="#8c94ac" font-size="11">${lab(t0)}</text><text x="${W - 8}" y="${H - 4}" fill="#8c94ac" font-size="11" text-anchor="end">${lab(t1)}</text></svg>`;
}

async function copy(text, btn) {
  try { await navigator.clipboard.writeText(text); } catch {
    const ta = document.createElement("textarea"); ta.value = text; document.body.append(ta); ta.select(); document.execCommand("copy"); ta.remove();
  }
  const o = btn.textContent; btn.textContent = "Copied"; setTimeout(() => (btn.textContent = o), 1200);
}

// ---------------- Wallet recap ----------------
const SOL_MINT = "So11111111111111111111111111111111111111112";

async function walletRecap(address) {
  const out = $("#wout");
  address = address.trim();
  if (!/^[1-9A-HJ-NP-Za-km-z]{32,44}$/.test(address)) { out.innerHTML = `<p class="err">That does not look like a Solana address.</p>`; return; }
  out.innerHTML = `<p class="muted">Reading balances from Solana mainnet…</p>`;
  const btn = $("#wform button[type=submit]"); btn.disabled = true;
  try {
    const rr = await fetch("api/rpc", { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify({ address }) });
    const w = await rr.json();
    if (!rr.ok) throw new Error(w.error || "RPC error");
    const map = recap.mint_map;
    const holdings = [];
    const sol = map[SOL_MINT];
    if (w.sol > 0) holdings.push({ mint: SOL_MINT, symbol: "SOL", name: "Solana (native)", amount: w.sol, price: sol.price, change_24h: sol.change_24h, src: "recap" });
    const unmapped = [];
    let nfts = 0;
    for (const t of w.tokens) {
      if (t.decimals === 0 && t.amount === 1) { nfts++; continue; }
      const m = map[t.mint];
      if (m && t.mint === SOL_MINT) holdings.push({ mint: t.mint, symbol: "wSOL", name: "Wrapped SOL", amount: t.amount, price: m.price, change_24h: m.change_24h, src: "recap" });
      else if (m) holdings.push({ mint: t.mint, symbol: m.symbol, name: m.name, amount: t.amount, price: m.price, change_24h: m.change_24h, src: "recap" });
      else unmapped.push(t);
    }
    // Look up the rest with CoinGecko /simple/token_price/solana (largest balances first; capped per plan).
    let lookedUp = 0, plan = "", priceErr = "";
    if (unmapped.length) {
      unmapped.sort((a, b) => b.amount - a.amount);
      const pr = await fetch(`api/prices?mints=${unmapped.slice(0, 100).map((t) => t.mint).join(",")}`);
      const pj = await pr.json();
      plan = pj.plan; lookedUp = pj.looked_up || 0; if (!pr.ok) priceErr = pj.error || "price lookup failed";
      for (const t of unmapped) {
        const p = pj.prices?.[t.mint];
        if (p && p.usd) holdings.push({ mint: t.mint, symbol: short(t.mint), name: "Token (CoinGecko price by contract)", amount: t.amount, price: p.usd, change_24h: p.usd_24h_change ?? null, src: "lookup" });
      }
    }
    for (const h of holdings) h.value = h.amount * h.price;
    holdings.sort((a, b) => b.value - a.value);
    const priced = holdings.filter((h) => h.value > 0.01);
    const total = priced.reduce((s, h) => s + h.value, 0);
    const withChg = priced.filter((h) => h.change_24h != null);
    const wTotal = withChg.reduce((s, h) => s + h.value, 0);
    const wchg = wTotal ? withChg.reduce((s, h) => s + h.value * h.change_24h, 0) / wTotal : null;
    const unpriced = w.tokens.length - nfts - holdings.filter((h) => h.symbol !== "SOL").length;
    const gain = new Set(recap.gainers.map((x) => x.id)), lose = new Set(recap.losers.map((x) => x.id));
    const idOf = (h) => (map[h.mint] || {}).id;
    const best = [...withChg].sort((a, b) => b.change_24h - a.change_24h)[0];
    const worst = [...withChg].sort((a, b) => a.change_24h - b.change_24h)[0];
    const vsSol = wchg == null ? null : wchg - recap.sol.change_24h;
    const solShare = total ? (priced.filter((h) => h.mint === SOL_MINT).reduce((s, h) => s + h.value, 0) / total) * 100 : 0;
    const stableShare = total ? (priced.filter((h) => /USD/.test(h.symbol)).reduce((s, h) => s + h.value, 0) / total) * 100 : 0;

    const lines = [];
    if (vsSol != null) lines.push(`Your priced holdings moved ${pct(wchg)} in 24h, ${Math.abs(vsSol).toFixed(1)} points ${vsSol >= 0 ? "better" : "worse"} than SOL (${pct(recap.sol.change_24h)}).`);
    if (best && worst && best !== worst) lines.push(`Best: ${best.symbol} ${pct(best.change_24h)}. Worst: ${worst.symbol} ${pct(worst.change_24h)}.`);
    const hits = priced.filter((h) => gain.has(idOf(h)) || lose.has(idOf(h)));
    if (hits.length) lines.push(`In today's movers list: ${hits.map((h) => `${h.symbol} (${gain.has(idOf(h)) ? "top gainer" : "top loser"})`).join(", ")}.`);
    if (total) lines.push(`${solShare > 0 && solShare < 1 ? "Under 1%" : solShare.toFixed(0) + "%"} of the value is SOL and ${stableShare.toFixed(0)}% is in dollar stablecoins${stableShare > 50 ? ", so this wallet is mostly sheltered from today's swings" : ""}.`);

    const share = `My Solana wallet today: ${usd(total)} across ${priced.length} tokens, ${pct(wchg)} 24h vs SOL ${pct(recap.sol.change_24h)}.` +
      (best ? ` Best: ${best.symbol} ${pct(best.change_24h)}.` : "") + `\n\nPrices: data provided by CoinGecko.`;

    out.innerHTML = `<div class="wsum">
        <div class="stat"><div class="l">Wallet</div><div class="v small mono">${short(address)}</div></div>
        <div class="stat"><div class="l">Priced value</div><div class="v">${usd(total)}</div></div>
        <div class="stat"><div class="l">Value weighted 24h</div><div class="v ${cls(wchg ?? 0)}">${pct(wchg)}</div></div>
        <div class="stat"><div class="l">vs SOL ${pct(recap.sol.change_24h)}</div><div class="v ${cls(vsSol ?? 0)}">${vsSol == null ? "n/a" : (vsSol >= 0 ? "+" : "") + vsSol.toFixed(1) + " pts"}</div></div>
      </div>
      <ul class="insights">${lines.map((l) => `<li>${esc(l)}</li>`).join("")}</ul>
      <table class="tbl" style="margin-top:12px"><tr><th>Token</th><th class="r">Amount</th><th class="r">Price</th><th class="r">24h</th><th class="r">Value</th></tr>
      ${priced.slice(0, 12).map((h) => `<tr><td><b>${esc(h.symbol)}</b> <span class="muted small">${esc(h.name)}</span>${gain.has(idOf(h)) ? '<span class="tag g">top gainer</span>' : ""}${lose.has(idOf(h)) ? '<span class="tag r">top loser</span>' : ""}</td>
        <td class="r">${h.amount.toLocaleString("en-US", { maximumFractionDigits: 4 })}</td><td class="r">${price(h.price)}</td>
        <td class="r ${cls(h.change_24h ?? 0)}">${pct(h.change_24h)}</td><td class="r">${usd(h.value)}</td></tr>`).join("")}</table>
      <div class="note">Read ${w.token_accounts} token accounts at slot ${w.slot ?? "n/a"}. ${priced.length} tokens priced${unpriced > 0 ? `, ${unpriced} not priced (not in today's top ${recap.ecosystem.listed} Solana ecosystem list${lookedUp ? `, ${lookedUp} looked up by contract` : ""})` : ""}${nfts ? `, ${nfts} NFTs skipped` : ""}.${plan === "public" && unpriced > 0 ? " With a Demo or Pro CoinGecko key more tokens get priced." : ""} ${priceErr ? `<span class="err">${esc(priceErr)}</span>` : ""}
      Prices: data provided by <a href="https://www.coingecko.com/en/api?utm_source=solana-daily-recap&utm_medium=referral" target="_blank" rel="noopener">CoinGecko</a>.</div>
      <div class="card-h" style="margin:14px 0 0"><b>Share your recap</b><button class="ghost sm" id="wcopy">Copy</button></div>
      <div class="share">${esc(share)}</div>`;
    $("#wcopy").onclick = (ev) => copy(share, ev.target);
  } catch (err) {
    out.innerHTML = `<p class="err">Could not build the wallet recap: ${esc(err.message)}</p>`;
  } finally { btn.disabled = false; }
}

$("#wform").onsubmit = (e) => { e.preventDefault(); walletRecap($("#waddr").value); };
$("#connect").onclick = async () => {
  const p = window.phantom?.solana || window.solflare || window.backpack || window.solana;
  if (!p) { $("#wout").innerHTML = `<p class="muted">No Solana wallet extension found. Paste an address instead.</p>`; return; }
  try {
    const r = await p.connect();
    const pk = (r?.publicKey || p.publicKey).toString();
    $("#waddr").value = pk; walletRecap(pk);
  } catch (e) { $("#wout").innerHTML = `<p class="err">Wallet connection cancelled.</p>`; }
};

// ---------------- Onchain proof (Solana Action / Blink) ----------------
let recapSha = "";
async function setupVerify(day, bytes) {
  const h = await crypto.subtle.digest("SHA-256", bytes);
  recapSha = [...new Uint8Array(h)].map((b) => b.toString(16).padStart(2, "0")).join("");
  $("#vhash").textContent = recapSha;
  const action = `${location.origin}/api/actions/stamp?date=${day}`;
  $("#vaction").textContent = action;
  $("#vjson").href = action;
  $("#vdial").href = `https://dial.to/?action=${encodeURIComponent("solana-action:" + action)}`;
  $("#vcard").src = `data/${day}/card.png`;
  $("#vout").innerHTML = "";
}

function stampHtml(s, cluster) {
  const exp = s.signature ? `https://explorer.solana.com/tx/${s.signature}${cluster === "devnet" ? "?cluster=devnet" : ""}` : null;
  const when = s.blockTime ? new Date(s.blockTime * 1000).toISOString().replace("T", " ").slice(0, 16) + " UTC" : "not sent (unsigned preview)";
  return `<div class="vres">${s.match ? '<span class="ok">✔ Hash matches the published recap</span>' : `<span class="no">✘ ${esc(s.reason || "hash does not match")}</span>`}
    <div>Signer: <code>${esc(s.feePayer)}</code></div><div>When: ${esc(when)}${s.err ? ` · <span class="no">tx failed</span>` : ""}</div>
    <div>Memo: <code>${esc(s.memo || "none")}</code></div>
    <div>Tip: ${s.tipLamports ? (s.tipLamports / 1e9) + " SOL to <code>" + esc(s.tipTo) + "</code>" : "none"}</div>
    ${exp ? `<div><a href="${exp}" target="_blank" rel="noopener">View on Solana Explorer</a></div>` : ""}</div>`;
}

async function showStamps(promise, cluster) {
  $("#vout").innerHTML = `<p class="muted">Checking Solana ${cluster}…</p>`;
  try {
    const r = await promise;
    const j = await r.json();
    if (!r.ok) throw new Error(j.error || "lookup failed");
    if (!j.stamps.length) { $("#vout").innerHTML = `<div class="vres">No stamps for this day on ${esc(cluster)} yet. Reference key <code>${esc(j.reference)}</code>.</div>`; return; }
    $("#vout").innerHTML = (j.source === "unsigned transaction" ? `<p class="muted small">This is the exact transaction the Blink asks a wallet to sign: ComputeBudget, System transfer (tip or 0 to self, with reference keys), Memo.</p>` : "") +
      j.stamps.map((s) => stampHtml(s, cluster)).join("");
  } catch (e) { $("#vout").innerHTML = `<p class="err">${esc(e.message)}</p>`; }
}

$("#vfind").onclick = () => { const c = $("#vcluster").value; showStamps(fetch(`api/stamps?date=${recap.date}&cluster=${c}`), c); };
$("#vform").onsubmit = (e) => { e.preventDefault(); const c = $("#vcluster").value; showStamps(fetch(`api/stamps?signature=${encodeURIComponent($("#vsig").value.trim())}&cluster=${c}`), c); };
$("#vpreview").onclick = async () => {
  const c = $("#vcluster").value, account = $("#vprev").value.trim() || $("#waddr").value.trim();
  if (!account) { $("#vout").innerHTML = `<p class="muted">Enter a wallet address to preview.</p>`; return; }
  showStamps((async () => {
    const r = await fetch(`api/actions/stamp?date=${recap.date}&tip=0${c === "devnet" ? "&cluster=devnet" : ""}`, { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify({ account }) });
    const j = await r.json();
    if (!r.ok) return new Response(JSON.stringify({ error: j.message }), { status: 400 });
    return fetch(`api/stamps?cluster=${c}`, { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify({ transaction: j.transaction }) });
  })(), c);
};

init().catch((e) => { $("#asof").textContent = "Could not load recap data: " + e.message; });
