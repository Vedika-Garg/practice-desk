import { chromium } from "playwright-core";
import { randomUUID } from "node:crypto";
import assert from "node:assert/strict";

const url = process.env.SMOKE_URL ?? "http://127.0.0.1:3000";
const browser = await chromium.launch({
  channel: process.env.BROWSER_CHANNEL ?? "chrome",
  headless: true,
});
const password = randomUUID();
const email = () => randomUUID() + "@example.com";
const invited = email();
async function register(address) {
  const page = await browser.newPage();
  page.setDefaultTimeout(12000);
  await page.goto(url);
  await page.getByText("Create an account").click();
  await page.getByLabel("Email").fill(address);
  await page.getByLabel("Password").fill(password);
  await page.getByRole("button", { name: "Create account" }).click();
  await page.getByText("Start a practice").waitFor();
  return page;
}
try {
  const owner = await register(email());
  await owner.getByLabel("Practice name").fill("Test office");
  await owner.getByRole("button", { name: "Create practice" }).click();
  for (const name of ["Restricted", "Shared"]) {
    await owner.getByLabel("New client").fill(name);
    await owner.getByRole("button", { name: "Add client" }).click();
    await owner
      .locator("option")
      .filter({ hasText: name })
      .waitFor({ state: "attached" });
  }
  await owner.getByLabel("Member email").fill(invited);
  await owner.getByText("Generate invitation").click();
  const code = await owner.locator("code").innerText();
  const staff = await register(invited);
  await staff.getByLabel("Invitation code").fill(code);
  await staff.getByRole("button", { name: "Join practice" }).click();
  await staff
    .getByText("Shared", { exact: true })
    .waitFor({ state: "attached" });
  assert.equal(await staff.getByText("Restricted").count(), 0);
  await owner.getByText("Refresh members").click();
  await owner.getByText("Revoke · Shared").click();
  await owner.getByText("Assign · Shared").waitFor();
  await staff.reload();
  await staff.getByText("No accessible clients").waitFor({ state: "attached" });
  await staff.getByText("Sign out").click();
  await staff.getByText("Welcome back").waitFor();
  console.log(
    "Two-session signup, membership, isolation, revocation and logout passed",
  );
} finally {
  await browser.close();
}
