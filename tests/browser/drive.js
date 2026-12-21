// Drives one Chromium page for tests/test_station_screen.py: one JSON command per line on stdin,
// one JSON answer per line on stdout. Commands: goto (url), size ([w, h]), eval (js),
// wait (js that turns true).
const { chromium } = require("playwright");
const readline = require("readline");

(async () => {
  const browser = await chromium.launch();
  const page = await browser.newPage();
  const errors = [];
  page.on("pageerror", (e) => errors.push(String(e)));
  const answer = (o) => process.stdout.write(JSON.stringify(o) + "\n");
  answer({ ready: true });
  for await (const line of readline.createInterface({ input: process.stdin })) {
    if (!line.trim()) continue;
    const c = JSON.parse(line);
    try {
      if (c.goto) { await page.goto(c.goto); answer({ ok: true }); }
      else if (c.size) { await page.setViewportSize({ width: c.size[0], height: c.size[1] }); answer({ ok: true }); }
      else if (c.eval) answer({ ok: true, value: await page.evaluate(c.eval), errors });
      else if (c.wait) { await page.waitForFunction(c.wait, null, { timeout: c.timeout || 8000 }); answer({ ok: true }); }
      else if (c.quit) break;
      else answer({ ok: false, error: "unknown command" });
    } catch (e) {
      answer({ ok: false, error: String(e), errors });
    }
  }
  await browser.close();
})();
