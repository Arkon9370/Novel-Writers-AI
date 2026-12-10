import { expect, test } from "@playwright/test";

test("create, approve, edit, export and reopen a demo novel", async ({ page }, testInfo) => {
  const pageErrors: string[] = [];
  page.on("pageerror", (error) => pageErrors.push(error.message));
  const title = "The City of Forgotten Memories";
  await page.goto("/");
  await expect(page.getByText("Deterministic demo")).toBeVisible();
  await page.getByRole("button", { name: "New novel" }).click();
  await page.getByLabel("Title", { exact: true }).fill(title);
  await page.getByLabel("Premise").fill("A young archivist discovers that the memories of an entire city have been deliberately altered.");
  await page.getByLabel("Chapters", { exact: true }).fill("1");
  await page.getByRole("button", { name: "Generate plan" }).click();
  await expect(page.getByRole("heading", { name: title })).toBeVisible();
  const review = page.locator(".job");
  await expect(review).toContainText("planning", { timeout: 30_000 });
  await page.getByRole("button", { name: "Story Bible" }).click();
  await expect(page.getByRole("heading", { name: "World rules" })).toBeVisible();

  await page.getByRole("button", { name: "References" }).click();
  await page.getByLabel("Upload TXT", { exact: false }).setInputFiles({
    name: "archive.txt",
    mimeType: "text/plain",
    buffer: Buffer.from("The city archivist preserves an unaltered ledger of the citizens’ memories."),
  });
  await page.getByRole("button", { name: "Upload reference" }).click();
  await expect(page.getByText("Reference indexed.")).toBeVisible();
  await page.getByLabel("Search references").fill("unaltered ledger memories");
  await page.getByRole("button", { name: "Search", exact: true }).click();
  await expect(page.getByText("The city archivist preserves", { exact: false })).toBeVisible();

  await review.getByRole("button", { name: "Approve" }).click();
  await expect(review).toContainText("chapter 1", { timeout: 30_000 });
  await review.getByRole("button", { name: "Approve" }).click();
  await expect(review).toContainText("completed");
  await page.getByRole("button", { name: /Scene 1/ }).click();
  const editor = page.getByRole("textbox", { name: "Scene prose" });
  await editor.fill("Élodie read the original ledger.");
  await page.getByRole("button", { name: "Save scene" }).click();
  await expect(page.getByText("Scene saved.")).toBeVisible();
  await page.getByRole("button", { name: "Version history" }).click();
  await expect(page.getByText("Version 1 · generation")).toBeVisible();
  const downloaded = page.waitForEvent("download");
  await page.getByRole("button", { name: "Export", exact: true }).click();
  expect((await downloaded).suggestedFilename()).toBe(`${title}.md`);
  await page.reload();
  await page.getByRole("button", { name: /Scene 1/ }).click();
  await expect(editor).toHaveValue("Élodie read the original ledger.");
  expect(pageErrors).toEqual([]);
  await page.screenshot({ path: testInfo.outputPath("workspace.png") });
});


test("save settings, edit canon and recheck downstream continuity", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("button", { name: "Settings", exact: true }).click();
  const settings = page.getByRole("dialog", { name: "Settings" });
  await settings.getByLabel("Execution mode").selectOption("hybrid");
  await expect(settings.getByLabel("writing provider")).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(settings).toBeHidden();
  await expect(page.getByRole("button", { name: "Settings", exact: true })).toBeFocused();

  await page.getByRole("button", { name: "Settings", exact: true }).click();
  await settings.getByRole("button", { name: "Generation", exact: true }).click();
  await settings.getByLabel("Default chapters").fill("1");
  await settings.getByLabel("chapter", { exact: true }).uncheck();
  await expect(settings.getByRole("button", { name: "Workspace", exact: true })).toHaveCount(0);
  await settings.getByText("Manuscript defaults", { exact: true }).click();
  await settings.getByLabel("Autosave scenes by default").uncheck();
  await settings.getByRole("button", { name: "Save settings" }).click();
  await expect(settings).toBeHidden();

  await page.getByRole("button", { name: "Switch to dark theme" }).click();
  await expect(page.locator("html")).toHaveClass(/\bdark\b/);
  await expect(page.getByRole("button", { name: "Switch to light theme" })).toHaveText("☀");
  await expect(page.getByRole("button", { name: "Switch to light theme" })).toBeEnabled();
  await page.reload();
  await expect(page.locator("html")).toHaveClass(/\bdark\b/);
  await page.getByRole("button", { name: "Switch to light theme" }).click();
  await expect(page.locator("html")).not.toHaveClass(/\bdark\b/);
  await expect(page.getByRole("button", { name: "Switch to dark theme" })).toHaveText("☾");

  await page.getByRole("button", { name: "New novel" }).click();
  await expect(page.getByLabel("Chapters", { exact: true })).toHaveValue("1");
  await page.getByLabel("Title", { exact: true }).fill("The Proof Archive");
  await page.getByLabel("Premise").fill("An archivist discovers a second ledger.");
  await page.getByRole("button", { name: "Generate plan" }).click();
  await page.getByRole("button", { name: "Approve", exact: true }).waitFor();
  await page.getByRole("button", { name: "Story Bible", exact: true }).click();
  await page.getByRole("button", { name: "Edit world" }).click();
  const rules = page.getByRole("group", { name: "World rules" });
  await rules.getByLabel("Description").first().fill("The sealed ledger leaves a violet receipt.");
  await page.getByRole("button", { name: "Save world" }).click();
  await expect(page.getByText("The sealed ledger leaves a violet receipt.", { exact: false })).toBeVisible();
  await page.getByRole("button", { name: "Edit Arin", exact: true }).click();
  await page.getByRole("textbox", { name: "Background", exact: true }).fill("Former registrar of the northern archive.");
  await page.getByRole("button", { name: "Save character" }).click();
  await expect(page.getByText("Former registrar of the northern archive.", { exact: false })).toBeVisible();
  await page.getByRole("button", { name: "Approve", exact: true }).click();
  await expect(page.locator(".job")).toContainText("completed", { timeout: 30_000 });

  await page.getByRole("button", { name: /Scene 1 \d+ words/ }).click();
  const editor = page.getByRole("textbox", { name: "Scene prose" });
  await expect(page.getByLabel("Autosave", { exact: true })).not.toBeChecked();
  await editor.fill("Arin found a receipt under the sealed ledger.");
  await page.getByRole("button", { name: "Settings", exact: true }).click();
  await settings.getByRole("button", { name: "Close settings" }).click();
  await expect(editor).toHaveValue("Arin found a receipt under the sealed ledger.");
  await page.getByRole("button", { name: "Save scene" }).click();
  await expect(page.getByText("Scene saved.")).toBeVisible();
  await page.getByRole("button", { name: "Story Bible", exact: true }).click();
  await expect(page.getByText("2 scenes need review.", { exact: false })).toBeVisible();
  await page.getByRole("button", { name: "Recheck continuity" }).click();
  await expect(page.getByText("Continuity review completed.")).toBeVisible();
  await expect(page.getByText("Arin found a receipt under the sealed ledger.", { exact: false })).toBeVisible();
  await expect(page.getByRole("button", { name: "Recheck continuity" })).toHaveCount(0);
});
