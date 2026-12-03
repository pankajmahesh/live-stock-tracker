// Fetch screener.in company pages for a list of NSE symbols. One request at a time, a fixed pause
// between requests, a browser-style User-Agent, and a cache: each company is fetched once per day.
// Stops on HTTP 403 or 429, or after 5 failures in a row.
//
// Usage: node fetch.mjs <symbols.json> <out_dir> [delay_ms=4000]
import fs from "node:fs";
import path from "node:path";
import { ScreenerScraperPro } from "./node_modules/screener-scraper-pro/dist/index.js";

const [symbolsFile, outDir, delayArg] = process.argv.slice(2);
const DELAY = Number(delayArg || 4000);
const UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) PortfolioResearch/1.0 (personal use)";
const today = new Date().toISOString().slice(0, 10);

let blocked = false;
let lastStatus = null;
const realFetch = globalThis.fetch;
globalThis.fetch = async (url, opts = {}) => {
  const res = await realFetch(url, {
    ...opts,
    headers: { "User-Agent": UA, Accept: "text/html", ...(opts.headers || {}) },
    signal: AbortSignal.timeout(30000),
  });
  lastStatus = res.status;
  if (res.status === 403 || res.status === 429) blocked = true;
  return res;
};

const symbols = JSON.parse(fs.readFileSync(symbolsFile, "utf8"));
fs.mkdirSync(outDir, { recursive: true });
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

let failures = 0, fetched = 0, cached = 0, notFound = 0;
for (const sym of symbols) {
  const file = path.join(outDir, `${sym}.json`);
  if (fs.existsSync(file) && JSON.parse(fs.readFileSync(file, "utf8")).fetched_at?.slice(0, 10) === today) {
    cached++;
    continue;
  }
  const url = `https://www.screener.in/company/${sym}/`;
  let data = null;
  try {
    data = await ScreenerScraperPro(url);
  } catch (e) {
    data = null;
  }
  if (blocked) {
    console.log(`STOP: HTTP ${lastStatus} from screener.in at ${sym}. Not retrying.`);
    break;
  }
  const hasData = data && Object.keys(data.CAGRs || {}).length > 0 && Object.keys(data.cashFlow?.data || {}).length > 0;
  if (!hasData) {
    failures++;
    notFound++;
    fs.writeFileSync(file, JSON.stringify({ symbol: sym, url, fetched_at: new Date().toISOString(), status: "not_found" }, null, 1));
    console.log(`${sym}: no data (${failures} in a row)`);
    if (failures >= 5) { console.log("STOP: 5 failures in a row."); break; }
  } else {
    failures = 0;
    fetched++;
    fs.writeFileSync(file, JSON.stringify({ symbol: sym, url, fetched_at: new Date().toISOString(), status: "ok", data }, null, 1));
    console.log(`${sym}: ok`);
  }
  await sleep(DELAY);
}
console.log(`done: fetched=${fetched} cached=${cached} not_found=${notFound}`);
