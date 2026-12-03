// Local dev server: serves ./web and mounts the same handlers Vercel runs from ./api.
// Usage: node scripts/dev-server.mjs [port]
import { createServer } from "node:http";
import { readFile, stat } from "node:fs/promises";
import { existsSync, readFileSync } from "node:fs";
import { extname, join, normalize, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const root = resolve(fileURLToPath(import.meta.url), "../..");
// load .env (same tiny format the Python generator reads)
if (existsSync(join(root, ".env"))) {
  for (const line of readFileSync(join(root, ".env"), "utf8").split("\n")) {
    const m = line.match(/^\s*([A-Z0-9_]+)\s*=\s*(.*)\s*$/);
    if (m && !line.trim().startsWith("#") && process.env[m[1]] === undefined) process.env[m[1]] = m[2].replace(/^["']|["']$/g, "");
  }
}
const web = join(root, "web");
const types = { ".html": "text/html", ".js": "text/javascript", ".css": "text/css", ".json": "application/json",
  ".mp4": "video/mp4", ".png": "image/png", ".svg": "image/svg+xml", ".txt": "text/plain; charset=utf-8", ".ico": "image/x-icon" };
const handlers = {
  "/api/rpc": (await import(join(root, "api/rpc.js"))).default,
  "/api/prices": (await import(join(root, "api/prices.js"))).default,
  "/api/stamps": (await import(join(root, "api/stamps.js"))).default,
  "/api/actions/stamp": (await import(join(root, "api/actions/stamp.js"))).default,
};

const port = Number(process.argv[2] || process.env.PORT || 8787);
createServer(async (req, res) => {
  const path = new URL(req.url, "http://x").pathname;
  if (handlers[path]) return handlers[path](req, res);
  let file = normalize(join(web, decodeURIComponent(path)));
  if (!file.startsWith(web)) { res.statusCode = 403; return res.end(); }
  try {
    if ((await stat(file)).isDirectory()) file = join(file, "index.html");
    const data = await readFile(file);
    const range = req.headers.range;
    res.setHeader("content-type", types[extname(file)] || "application/octet-stream");
    if (path === "/actions.json" || path.endsWith("/card.png")) {
      // actions.json must be CORS-readable by Blink clients (mirrors vercel.json headers)
      const { ACTIONS_CORS_HEADERS } = await import("@solana/actions");
      for (const [k, v] of Object.entries(ACTIONS_CORS_HEADERS)) if (k !== "Content-Type") res.setHeader(k, v);
    }
    res.setHeader("accept-ranges", "bytes");
    if (range) {
      const [s, e] = range.replace("bytes=", "").split("-");
      const start = Number(s), end = e ? Number(e) : data.length - 1;
      res.statusCode = 206;
      res.setHeader("content-range", `bytes ${start}-${end}/${data.length}`);
      return res.end(data.subarray(start, end + 1));
    }
    res.end(data);
  } catch {
    res.statusCode = 404; res.end("not found");
  }
}).listen(port, () => console.log(`Solana Daily Recap dashboard: http://localhost:${port}`));
