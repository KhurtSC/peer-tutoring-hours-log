// Takes screenshots of every main page, desktop (1280 px) and phone (380 px).
// Usage: node take_screenshots.js <output folder> [before|after] [dark|light]
// Dark files are named <label>-<page>-<size>.png; light ones end in -light.png.
// Needs the app running on port 5056 with fresh sample data, and puppeteer-core
// (npm install puppeteer-core, uses the installed Chrome; no browser download).
const puppeteer = require("puppeteer-core");
const path = require("path");

const BASE = "http://127.0.0.1:5056";
const OUT = process.argv[2];
const LABEL = process.argv[3] || "before";
const SCHEME = process.argv[4] || "dark";
const SUFFIX = SCHEME === "light" ? "-light" : "";
const PASSWORD = "PeerTutoring#2026";
const SIZES = { desktop: { width: 1280, height: 800 }, phone: { width: 380, height: 800 } };

// [file name, role to log in as (null = logged out), path]
const PAGES = [
  ["login", null, "/login"],
  ["dashboard-coordinator", "coordinator1", "/"],
  ["users", "coordinator1", "/users"],
  ["sessions-coordinator", "coordinator1", "/sessions"],
  ["hours-report", "coordinator1", "/reports"],
  ["pipeline", "coordinator1", "/pipeline"],
  ["dashboard-tutor", "tutor4", "/"],
  ["free-times", "tutor4", "/availability"],
  ["book-session", "tutor4", "/sessions/new"],
  ["dashboard-tutee", "tutee1", "/"],
  ["requests-tutee", "tutee1", "/requests"],
];

(async () => {
  const browser = await puppeteer.launch({
    executablePath: "C:/Program Files/Google/Chrome/Application/chrome.exe",
    headless: true,
  });
  for (const [sizeName, viewport] of Object.entries(SIZES)) {
    let loggedInAs;
    let context = await browser.createBrowserContext();
    let page = await context.newPage();
    await page.emulateMediaFeatures([{ name: "prefers-color-scheme", value: SCHEME }]);
    await page.setViewport({ ...viewport, deviceScaleFactor: sizeName === "phone" ? 2 : 1 });
    for (const [name, user, url] of PAGES) {
      if (user !== loggedInAs) {
        await context.close();
        context = await browser.createBrowserContext();
        page = await context.newPage();
        await page.emulateMediaFeatures([{ name: "prefers-color-scheme", value: SCHEME }]);
        await page.setViewport({ ...viewport, deviceScaleFactor: sizeName === "phone" ? 2 : 1 });
        if (user) {
          await page.goto(BASE + "/login");
          await page.type("#username", user);
          await page.type("#password", PASSWORD);
          await Promise.all([page.waitForNavigation(), page.click("button[type=submit]")]);
        }
        loggedInAs = user;
      }
      await page.goto(BASE + url, { waitUntil: "networkidle0" });
      const file = path.join(OUT, `${LABEL}-${name}-${sizeName}${SUFFIX}.png`);
      await page.screenshot({ path: file, fullPage: true });
      console.log(file);
    }
    await context.close();
  }
  await browser.close();
})();
