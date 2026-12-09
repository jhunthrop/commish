// Shoots the four screens in both themes at 390 and 1280 wide: node shoot.mjs (from this folder,
// with web/node_modules installed). Writes <screen>-<theme>-<width>.png beside the pages.
import { chromium } from "../../../../web/node_modules/playwright/index.mjs";

const dir = new URL("./", import.meta.url).pathname;
const screens = ["setup", "room", "trade", "results"];
const browser = await chromium.launch();
for (const theme of ["dark", "light"]) {
  for (const [width, height] of [
    [1280, 900],
    [390, 844],
  ]) {
    const context = await browser.newContext({
      viewport: { width, height },
      colorScheme: theme,
      deviceScaleFactor: width < 500 ? 2 : 1,
    });
    await context.addInitScript(
      (t) => document.documentElement.setAttribute("data-theme", t),
      theme,
    );
    const page = await context.newPage();
    for (const screen of screens) {
      await page.goto(`file://${dir}${screen}.html`, { waitUntil: "load" });
      await page.evaluate(
        (t) => document.documentElement.setAttribute("data-theme", t),
        theme,
      );
      await page.evaluate(() => document.fonts.ready);
      const over = await page.evaluate(
        () => document.documentElement.scrollWidth - window.innerWidth,
      );
      await page.screenshot({
        path: `${dir}${screen}-${theme}-${width}.png`,
        fullPage: true,
      });
      console.log(screen, theme, width, "overflowX", over);
    }
    await context.close();
  }
}
await browser.close();
