// Drives the built app in a real browser. Start the server first: python -m opsledger --db e2e.db
import assert from "node:assert/strict";
import { chromium } from "playwright";

const url = process.env.URL ?? "http://127.0.0.1:8000";
const browser = await chromium.launch({ executablePath: process.env.CHROME || undefined });
const page = await browser.newPage({ viewport: { width: 1280, height: 900 } });
const errors = [];
page.on("pageerror", (e) => errors.push(e.message));
await page.goto(url);
await page.getByRole("button", { name: "Load sample orders" }).click();
await page.getByRole("button", { name: /PO-1002/ }).click();
await page.getByRole("button", { name: "Yes, link them" }).click();
await page.getByText("is treated as").waitFor();
await page.getByRole("button", { name: /PO-1001/ }).click();
await page.getByLabel("Note").first().fill("Only 80 arrived");
await page.getByRole("button", { name: "Reject" }).first().click();
await page.locator(".stamp.reject").waitFor();
await page.waitForTimeout(1200);
if (process.env.SHOTS) {
  await page.screenshot({ path: `${process.env.SHOTS}/review.png`, fullPage: true });
  await page.setViewportSize({ width: 390, height: 800 });
  await page.emulateMedia({ colorScheme: "dark" });
  await page.screenshot({ path: `${process.env.SHOTS}/mobile-dark.png` });
  assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= 390), "page scrolls sideways");
}
assert.deepEqual(errors, []);
await browser.close();
console.log("e2e ok");
