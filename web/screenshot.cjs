const puppeteer = require("puppeteer");
const path = require("path");

const BASE = "http://localhost:5173";
const OUT = path.join(__dirname, "..", "screenshots");
const TOKEN = "IbsSGx2WQUut8hVgcn4Z7StNcnBJgjERLD8l-W3tuWc";
const SERVER_URL = "http://localhost:8000";

const pages = [
  { name: "home", path: "/", width: 1280, height: 800 },
  { name: "albums", path: "/albums", width: 1280, height: 800 },
  { name: "artists", path: "/artists", width: 1280, height: 800 },
  { name: "tracks", path: "/tracks", width: 1280, height: 800 },
  { name: "radio", path: "/radio", width: 1280, height: 800 },
  { name: "duplicates", path: "/duplicates", width: 1280, height: 800 },
  { name: "analysis", path: "/analysis", width: 1280, height: 800 },
  { name: "connectivity", path: "/connectivity", width: 1280, height: 800 },
  { name: "ripping", path: "/ripping", width: 1280, height: 800 },
  { name: "admin", path: "/admin", width: 1280, height: 800 },
  { name: "mobile-library", path: "/albums", width: 390, height: 844, mobile: true },
  { name: "mobile-radio", path: "/radio", width: 390, height: 844, mobile: true },
];

(async () => {
  const browser = await puppeteer.launch({
    headless: true,
    args: ["--no-sandbox", "--disable-setuid-sandbox"],
  });

  for (const p of pages) {
    const page = await browser.newPage();
    if (p.mobile) {
      await page.setUserAgent(
        "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1"
      );
    }
    await page.setViewport({ width: p.width, height: p.height, deviceScaleFactor: 2 });

    // Inject auth token before the app loads
    await page.goto(BASE, { waitUntil: "domcontentloaded" });
    await page.evaluate((token, serverUrl) => {
      localStorage.setItem("trackharbor.device_token", token);
      localStorage.setItem("trackharbor.server_url", serverUrl);
    }, TOKEN, SERVER_URL);

    try {
      await page.goto(`${BASE}${p.path}`, { waitUntil: "networkidle2", timeout: 15000 });
      await new Promise((r) => setTimeout(r, 2000));
      const file = path.join(OUT, `${p.name}.png`);
      await page.screenshot({ path: file, fullPage: false });
      console.log(`Saved: ${p.name}.png (${p.width}x${p.height})`);
    } catch (err) {
      console.error(`Failed: ${p.name} - ${err.message}`);
    }
    await page.close();
  }

  await browser.close();
  console.log("Done.");
})();
