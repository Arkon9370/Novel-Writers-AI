import { expect, test, type Page } from "@playwright/test";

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

const field = (page: Page, name: string) => page.getByRole("dialog", { name: "Settings" }).getByLabel(name);

async function changeSettings(page: Page, change: () => Promise<void>) {
  await page.getByRole("button", { name: "Settings", exact: true }).click();
  await change();
  await page.getByRole("button", { name: "Save settings" }).click();
  await expect(page.getByRole("dialog", { name: "Settings" })).toBeHidden();
}

async function createNovel(page: Page, title: string) {
  await page.getByRole("button", { name: "New novel" }).click();
  await page.getByLabel("Title", { exact: true }).fill(title);
  await page.getByLabel("Premise").fill("Two sisters run a lighthouse on a coast without ships.");
  await page.getByLabel("Chapters", { exact: true }).fill("1");
  await page.getByLabel("Scenes per chapter", { exact: true }).fill("1");
  for (const stage of ["planning", "chapter"]) await page.getByLabel(stage, { exact: true }).uncheck();
  await page.getByRole("button", { name: "Generate plan" }).click();
}

test("review a weak scene, then keep unsaved edits when leaving", async ({ page }) => {
  await page.goto("/");
  await changeSettings(page, async () => {
    await page.getByRole("button", { name: "Generation", exact: true }).click();
    await field(page, "Revision attempts").fill("0");
    await page.getByText("Manuscript defaults", { exact: true }).click();
    await field(page, "Autosave scenes by default").uncheck();
  });
  await createNovel(page, "The Dark Coast");
  const review = page.locator(".job");
  await expect(review).toContainText("still misses its target", { timeout: 30_000 });
  await expect(review).toContainText("overall 2/10, target 7");
  await expect(page.getByText("Needs attention")).toBeVisible();
  await review.getByLabel("Instructions for another revision").fill("Let the storm break early.");
  await review.getByRole("button", { name: "Revise again" }).click();
  await expect(review).toContainText("completed", { timeout: 30_000 });
  await expect(page.getByText("Needs attention")).toHaveCount(0);

  await page.getByRole("button", { name: /Scene 1/ }).click();
  const editor = page.getByRole("textbox", { name: "Scene prose" });
  await editor.fill("An edit nobody has saved.");
  const questions: string[] = [];
  page.once("dialog", (dialog) => { questions.push(dialog.message()); void dialog.dismiss(); });
  await page.getByRole("button", { name: "Novel Writers", exact: true }).click();
  await expect(editor).toHaveValue("An edit nobody has saved.");
  page.once("dialog", (dialog) => { questions.push(dialog.message()); void dialog.accept(); });
  await page.getByRole("button", { name: "Novel Writers", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Your manuscripts" })).toBeVisible();
  expect(questions).toEqual(["Discard your unsaved edits?", "Discard your unsaved edits?"]);
  await changeSettings(page, async () => {
    await page.getByRole("button", { name: "Generation", exact: true }).click();
    await field(page, "Revision attempts").fill("");
  });
});

test("reopen a failed novel, fix the model and retry", async ({ page }) => {
  await page.goto("/");
  await changeSettings(page, async () => {
    await field(page, "Execution mode").selectOption("local");
    await field(page, "Ollama (local) model").fill("missing-model");
    await page.getByText("Advanced model options").click();
    await field(page, "Request attempts").fill("1");
  });
  await createNovel(page, "The Unlit Lamp");
  const status = page.locator(".job");
  await expect(status).toContainText("failed", { timeout: 30_000 });
  await page.reload();
  await expect(status).toContainText("Could not connect to the model provider");
  await expect(page.getByText("Generation failed before the first scene was saved.")).toBeVisible();
  await changeSettings(page, async () => { await field(page, "Execution mode").selectOption("server"); });
  await status.getByRole("button", { name: "Retry" }).click();
  await expect(status).toContainText("completed", { timeout: 30_000 });
  await expect(page.getByRole("button", { name: /Scene 1/ })).toBeVisible();
});
