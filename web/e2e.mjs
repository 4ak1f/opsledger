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
await page.getByRole("button", { name: /^PO-1002/ }).click();
await page.getByRole("button", { name: "Yes, link them" }).click();
await page.getByText("is treated as").waitFor();
await page.getByRole("button", { name: /^PO-1001 Northfield/ }).click();
await page.getByRole("button", { name: /DN-501 page 1 line/ }).first().click();
await page.getByRole("dialog").waitFor();
await page.getByLabel("Item code").fill("BLT-010");
await page.getByLabel("Description").fill("Hex bolt M10");
await page.getByLabel("Quantity").fill("100");
await page.getByRole("button", { name: "Save as item" }).click();
await page.getByRole("button", { name: "Undo correction" }).waitFor();
if (process.env.SHOTS) {
  await page.waitForTimeout(1000);
  await page.screenshot({ path: `${process.env.SHOTS}/source.png` });
}
await page.getByRole("button", { name: "Undo correction" }).click();
// Wait for the undo to land, or the shortfall it restores may not be on screen yet.
await page.getByRole("button", { name: "Undo correction" }).waitFor({ state: "detached" });
await page.waitForLoadState("networkidle");
await page.getByRole("button", { name: "Close" }).click();
// Clicking an item on the match opens its finding; N and P step through them.
await page.locator(".item-row", { hasText: "WSH-010" }).click();
await page.locator(".finding.open h4", { hasText: "Billed but not ordered" }).waitFor();
await page.keyboard.press("p");
await page.locator(".finding.open h4", { hasText: "Price differs" }).waitFor();
await page.locator(".item-row", { hasText: "BLT-010" }).click();
await page.locator(".finding.open h4", { hasText: "Billed more than arrived" }).waitFor();
await page.getByLabel("Note").first().fill("Only 80 arrived");
await page.getByRole("button", { name: "Reject" }).first().click();
await page.locator(".stamp.reject").waitFor();
await page.waitForTimeout(1200);
await page.getByRole("button", { name: "Draft a note to the supplier" }).click();
await page.getByLabel("Draft note").waitFor();
assert.match(await page.getByLabel("Draft note").inputValue(), /Only 80 arrived/);
await page.getByRole("tab", { name: "Suppliers" }).click();
await page.getByRole("cell", { name: "Northfield Fasteners Ltd" }).waitFor();
if (process.env.SHOTS) {
  await page.waitForTimeout(1000);
  await page.screenshot({ path: `${process.env.SHOTS}/suppliers.png` });
}
await page.getByRole("tab", { name: "Orders" }).click();
await page.setInputFiles("input[type=file]", {
  name: "late.txt", mimeType: "text/plain",
  buffer: Buffer.from("INVOICE\nSupplier: Northfield Fasteners\nInvoice Number: INV-9001\nPO Reference: PO-1003\nGLV-001 Safety gloves pair 1 1.40\n"),
});
await page.getByRole("button", { name: /^PO-1001 Northfield/ }).click();
await page.getByRole("heading", { name: "Same invoice on another order" }).waitFor();
if (process.env.SHOTS) {
  await page.waitForTimeout(1500);
  await page.screenshot({ path: `${process.env.SHOTS}/review.png`, fullPage: true });
  await page.setViewportSize({ width: 390, height: 800 });
  await page.emulateMedia({ colorScheme: "dark" });
  await page.screenshot({ path: `${process.env.SHOTS}/mobile-dark.png` });
  assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= 390), "page scrolls sideways");
}
assert.deepEqual(errors, []);
await browser.close();
console.log("e2e ok");
