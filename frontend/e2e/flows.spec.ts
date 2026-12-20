// The main flows through the real UI: accounts, viewer, settings, backup and restore,
// password reset and account deletion. Photos are the synthetic mannequin (fixtures).
import { expect, test, type APIRequestContext, type Page } from "@playwright/test";
import fs from "node:fs";
import path from "node:path";

const FIXTURES = path.join(import.meta.dirname, ".fixtures");
const PASSWORD = "correct horse battery";

test.describe.configure({ mode: "serial" });

async function register(page: Page, username: string) {
  await page.goto("/");
  await page.getByRole("button", { name: "Create account" }).click();
  await page.getByLabel("Username").fill(username);
  await page.getByLabel("Password").fill(PASSWORD);
  await page.locator("button[type=submit]").click();
}

async function signIn(page: Page, username: string) {
  await page.goto("/");
  await page.getByLabel("Username").fill(username);
  await page.getByLabel("Password").fill(PASSWORD);
  await page.locator("button[type=submit]").click();
  await expect(page.getByRole("button", { name: "Add entry" }).first()).toBeVisible();
}

async function seed(request: APIRequestContext) {
  const rows = fs.readFileSync(path.join(FIXTURES, "metrics.csv"), "utf-8").trim().split("\n").slice(1);
  for (const row of rows) {
    const [day, weight] = row.split(",");
    const photo = (slot: string) => ({
      name: `${day}.jpg`,
      mimeType: "image/jpeg",
      buffer: fs.readFileSync(path.join(FIXTURES, slot, `${day}.jpg`)),
    });
    const response = await request.post("/api/entries", {
      multipart: { taken_on: day, weight, unit: "kg", front: photo("front"), side: photo("side") },
    });
    expect(response.ok()).toBeTruthy();
  }
}

test("first account is admin and sees the empty timeline", async ({ page }) => {
  await register(page, "alice");
  await expect(page.getByText("No entries yet")).toBeVisible();
  await page.goto("/admin");
  await expect(page.getByRole("heading", { name: "Admin" })).toBeVisible();
});

test("viewer: photos, play through time, focus mode with the trend", async ({ page }) => {
  await signIn(page, "alice");
  await expect(page.getByText("No entries yet")).toBeVisible();
  await seed(page.request);
  await page.reload();
  await expect(page.locator("svg image[visibility=visible]").first()).toBeVisible();
  const title = page.locator("h1").first();
  const newest = await title.innerText();

  await page.getByRole("button", { name: "Play" }).click();
  await expect(title).not.toHaveText(newest); // started over from the oldest
  await expect(title).toHaveText(newest, { timeout: 10_000 }); // and played to the end
  await expect(page.getByRole("button", { name: "Play" })).toBeVisible(); // stopped

  await page.getByRole("button", { name: "Focus mode" }).click();
  await expect(page.locator("[data-focus]")).toBeVisible();
  await expect(page.getByRole("img", { name: /^Weight: 3 entries/ })).toBeVisible(); // the trend
  await expect(page.getByText("Change since")).toHaveCount(0); // no details card
  // Arrow keys still move through time with the focus on a toolbar button.
  await page.keyboard.press("ArrowDown");
  await expect(title).not.toHaveText(newest);
});

test("settings: email, calendar, backup, restore into another account", async ({ page }, info) => {
  await signIn(page, "alice");
  await page.goto("/settings");
  const email = page.locator("input[type=email]");
  await email.fill("alice@example.org");
  await email.blur();
  await expect(page.getByText("Saved")).toBeVisible();
  const google = await page.getByRole("link", { name: "Add to Google Calendar" }).getAttribute("href");
  expect(google).toContain("RRULE%3AFREQ%3DMONTHLY");

  const [download] = await Promise.all([
    page.waitForEvent("download"),
    page.locator("a[href='/api/export']").click(),
  ]);
  const zip = info.outputPath("backup.zip");
  await download.saveAs(zip);

  await page.context().clearCookies();
  await register(page, "bob");
  await expect(page.getByText("No entries yet")).toBeVisible();
  await page.goto("/settings");
  await page.locator("input[type=file]").setInputFiles(zip);
  await expect(page.getByText(/Done: 3 new entries, 0 completed, 6 photos/)).toBeVisible({ timeout: 30_000 });
  await page.goto("/");
  await expect(page.getByText("Session 3 of 3")).toBeVisible();
});

test("delete a session: cancel keeps it, confirm removes it and shows the newest left", async ({ page }) => {
  await signIn(page, "bob");
  await expect(page.getByText("Session 3 of 3")).toBeVisible();
  const newest = await page.locator("h1").first().innerText();
  await page.getByRole("button", { name: "Delete session" }).click();
  const dialog = page.getByRole("dialog", { name: "Delete this session?" });
  await dialog.getByRole("button", { name: "Cancel" }).click();
  await expect(dialog).toHaveCount(0);
  await expect(page.getByText("Session 3 of 3")).toBeVisible();

  await page.getByRole("button", { name: "Delete session" }).click();
  await dialog.getByRole("button", { name: "Delete for good" }).click();
  await expect(page.getByText("Session 2 of 2")).toBeVisible();
  await expect(page.locator("h1").first()).not.toHaveText(newest);
  await expect(page.locator("svg image[visibility=visible]").first()).toBeVisible();
});

test("delete one photo: the session and its other photo stay", async ({ page }) => {
  await signIn(page, "bob");
  await expect(page.getByText("Session 2 of 2")).toBeVisible();
  await expect(page.getByText("No photo")).toHaveCount(0);
  // Front comes first: its Delete chip is the first one.
  await page.getByRole("button", { name: "Delete", exact: true }).first().click();
  const dialog = page.getByRole("dialog", { name: "Delete the Front photo?" });
  await dialog.getByRole("button", { name: "Delete for good" }).click();
  await expect(dialog).toHaveCount(0);
  await expect(page.getByText("Session 2 of 2")).toBeVisible();
  await expect(page.getByText("No photo")).toHaveCount(1); // Front is empty, Side stays
  await expect(page.getByRole("button", { name: "Add photo" })).toBeVisible();
});

test("access token: created in settings, shown once, reads entries, revoked", async ({ page, playwright }) => {
  await signIn(page, "alice");
  await page.goto("/settings");
  await page.getByLabel("Name").fill("weekly review");
  await page.getByRole("button", { name: "Create token" }).click();
  const value = page.locator("code");
  await expect(value).toHaveText(/^flexpat_/);
  const token = await value.innerText();
  await page.getByRole("button", { name: "Done" }).click();
  await expect(page.locator("code")).toHaveCount(0); // shown once
  await expect(page.getByText("weekly review")).toBeVisible();

  const api = await playwright.request.newContext({ baseURL: page.url() });
  const read = await api.get("/api/entries", { headers: { Authorization: `Bearer ${token}` } });
  expect(read.status()).toBe(200);
  expect((await read.json()).length).toBe(3);
  const write = await api.post("/api/entries", {
    headers: { Authorization: `Bearer ${token}` },
    multipart: { taken_on: "2026-01-01" },
  });
  expect(write.status()).toBe(403); // read only

  await page.getByRole("button", { name: "Revoke" }).click();
  await expect(page.getByText("No access token.")).toBeVisible();
  const after = await api.get("/api/entries", { headers: { Authorization: `Bearer ${token}` } });
  expect(after.status()).toBe(401);
  await api.dispose();
});

test("delete account: wrong password refused, right one deletes", async ({ page }) => {
  await signIn(page, "bob");
  await page.goto("/settings");
  await page.getByRole("button", { name: "Delete account" }).click();
  const dialog = page.getByRole("dialog");
  await dialog.locator("input[type=password]").fill("not my password");
  await dialog.getByRole("button", { name: "Delete my account" }).click();
  await expect(dialog.getByText("Wrong password")).toBeVisible();
  await dialog.locator("input[type=password]").fill(PASSWORD);
  await dialog.getByRole("button", { name: "Delete my account" }).click();
  await expect(page.getByText("Welcome back")).toBeVisible();
  await page.getByLabel("Username").fill("bob");
  await page.getByLabel("Password").fill(PASSWORD);
  await page.locator("button[type=submit]").click();
  await expect(page.getByText("Wrong username or password")).toBeVisible();
});

test("admin reset link lets a user choose a new password", async ({ page, browser }) => {
  await page.request.post("/api/auth/register", { data: { username: "carol", password: PASSWORD } });
  await page.context().clearCookies();
  await signIn(page, "alice");
  await page.goto("/admin");
  const row = page.locator("div", { has: page.getByText("carol", { exact: true }) }).last();
  await page.getByRole("button", { name: "Reset link" }).click();
  await expect(row).toBeVisible();
  const link = await page.locator("input[readonly]").inputValue();
  expect(link).toContain("/reset#token=");

  const other = await browser.newPage();
  await other.goto(link);
  await expect(other.getByText("Choose a new password")).toBeVisible();
  await other.getByLabel("New password").fill("carol's new password");
  await other.locator("button[type=submit]").click();
  await expect(other.getByText("No entries yet")).toBeVisible();
  // The link works once.
  const again = await browser.newPage();
  await again.goto(link);
  await again.getByLabel("New password").fill("yet another password");
  await again.locator("button[type=submit]").click();
  await expect(again.getByText("expired or was already used")).toBeVisible();
});
