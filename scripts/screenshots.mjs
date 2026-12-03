// Capture README screenshots of the running dashboard with headless Chromium.
// Usage: npm run dev (in another shell), then: node scripts/screenshots.mjs [baseUrl] [wallet]
import { chromium } from "playwright-core";
import { existsSync, mkdirSync } from "node:fs";

const base = process.argv[2] || "http://localhost:8787";
const wallet = process.argv[3] || process.env.DEMO_WALLET || "";
const exe = process.env.CHROME_PATH || ["/usr/bin/google-chrome", "/usr/bin/chromium", "/usr/bin/chromium-browser"].find(existsSync);
mkdirSync("docs/screenshots", { recursive: true });
const browser = await chromium.launch({ executablePath: exe, args: ["--no-sandbox"] });
const page = await browser.newPage({ viewport: { width: 1360, height: 900 }, deviceScaleFactor: 1 });
await page.goto(base, { waitUntil: "networkidle" });
await page.waitForSelector("#thread li");
await page.screenshot({ path: "docs/screenshots/01-dashboard.png" });
await page.locator("#gainers").scrollIntoViewIfNeeded();
await page.evaluate(() => document.querySelector("#gainers").closest("section").scrollIntoView({ block: "start" }));
await page.evaluate(() => window.scrollBy(0, -70));
await page.screenshot({ path: "docs/screenshots/02-movers-onchain.png" });
if (wallet) {
  await page.fill("#waddr", wallet);
  await page.click("#wform button[type=submit]");
  await page.waitForSelector("#wout .wsum", { timeout: 90000 });
  await page.evaluate(() => document.querySelector("#wallet").scrollIntoView({ block: "start" }));
  await page.evaluate(() => window.scrollBy(0, -70));
  await page.screenshot({ path: "docs/screenshots/03-wallet-recap.png" });
}
if (wallet) {
  await page.fill("#vprev", wallet);
  await page.click("#vpreview");
  await page.waitForSelector("#vout .vres", { timeout: 60000 });
  await page.evaluate(() => document.querySelector("#verify").scrollIntoView({ block: "start" }));
  await page.evaluate(() => window.scrollBy(0, -70));
  await page.screenshot({ path: "docs/screenshots/05-onchain-proof.png" });
}
await page.evaluate(() => document.querySelector("#thread").closest("section").scrollIntoView({ block: "start" }));
await page.evaluate(() => window.scrollBy(0, -70));
await page.screenshot({ path: "docs/screenshots/04-thread-video.png" });
const errs = [];
page.on("pageerror", (e) => errs.push(e.message));
await browser.close();
console.log("saved docs/screenshots/*.png", errs.length ? errs : "");
