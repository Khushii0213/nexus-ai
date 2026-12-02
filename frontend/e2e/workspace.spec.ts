import { test, expect } from "playwright/test";

test("account, streaming chat, document citations, memory and model lab", async ({
  page,
}) => {
  await page.goto("/");
  await expect(
    page.getByRole("button", { name: "System online" }),
  ).toBeVisible();
  await page.getByRole("button", { name: /Guest workspace/ }).click();
  await page
    .getByRole("button", { name: "Create account", exact: true })
    .click();
  const username = "browser-" + Date.now();
  await page.getByLabel("Username", { exact: true }).fill(username);
  await page
    .getByLabel("Password", { exact: true })
    .fill("browser-test-password");
  await page
    .locator("form")
    .getByRole("button", { name: "Create account" })
    .click();
  await expect(page.locator(".profile")).toContainText(username);
  await page.getByRole("button", { name: /Ask a question/ }).click();
  await page.getByRole("button", { name: "Send message" }).click();
  await expect(page.locator(".assistant .markdown")).not.toBeEmpty();
  await expect(page.locator(".recent")).toContainText("What is machine learning?");
  await page
    .locator(".sidebar")
    .getByRole("button", { name: "Knowledge base" })
    .click();
  await page
    .locator("input[type=file]")
    .setInputFiles({
      name: "bench.txt",
      mimeType: "text/plain",
      buffer: Buffer.from("The calibration target is 37 millimeters."),
    });
  await page.getByRole("button", { name: "Ask about bench.txt" }).click();
  await page
    .getByLabel("Message Nexus")
    .fill("What is the calibration target?");
  await page.getByRole("button", { name: "Send message" }).click();
  await expect(page.locator(".assistant .markdown")).toContainText(
    "37 millimeters",
  );
  await expect(page.locator(".sources")).toContainText("bench.txt");
  await page
    .locator(".sidebar")
    .getByRole("button", { name: "Memory", exact: true })
    .click();
  await page.getByLabel("Use saved memory").check();
  await page.getByLabel("New note").fill("The test robot uses encoders.");
  await page.getByRole("button", { name: "Save note" }).click();
  await expect(page.locator(".listrow")).toContainText("uses encoders");
  await page
    .locator(".sidebar")
    .getByRole("button", { name: "Model Lab" })
    .click();
  await page.getByRole("button", { name: "Train model" }).click();
  await page.getByLabel("Run name").fill("Browser test run");
  await page.getByLabel("Steps", { exact: true }).fill("3");
  await page.getByRole("button", { name: "Start training" }).click();
  await expect(page.getByRole("link", { name: "Checkpoint" })).toBeVisible({
    timeout: 60000,
  });
  await page.getByRole("button", { name: "Playground" }).click();
  await page.getByRole("button", { name: "Generate completion" }).click();
  await expect(page.locator("blockquote")).toContainText("The robot");
});
test("mobile navigation exposes settings", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/");
  await page.getByRole("button", { name: "Open navigation" }).click();
  await page
    .locator(".sidebar")
    .getByRole("button", { name: "Settings", exact: true })
    .click();
  await expect(page.getByLabel("Appearance")).toBeVisible();
});
