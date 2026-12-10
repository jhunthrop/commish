// Shoots the Lane 325 trade screen mock in both themes at 1440 and 390: node shoot-325.mjs (from this
// folder, with web/node_modules installed). Writes lane-325-<theme>-<width>.png beside the page.
import { chromium } from "../../../../web/node_modules/playwright/index.mjs";

const dir = new URL("./", import.meta.url).pathname;
const browser = await chromium.launch();
for (const theme of ["dark", "light"]) {
  for (const [width, height] of [
    [1440, 900],
    [390, 844],
  ]) {
    const context = await browser.newContext({ viewport: { width, height }, colorScheme: theme });
    await context.addInitScript((t) => document.documentElement.setAttribute("data-theme", t), theme);
    const page = await context.newPage();
    await page.goto(`file://${dir}lane-325.html`, { waitUntil: "load" });
    await page.evaluate(() => document.fonts.ready);
    const over = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
    await page.screenshot({ path: `${dir}lane-325-${theme}-${width}.png`, fullPage: true });
    console.log(theme, width, "overflowX", over);
    await context.close();
  }
}
await browser.close();
