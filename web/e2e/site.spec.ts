import { readFile } from "node:fs/promises";
import AxeBuilder from "@axe-core/playwright";
import { expect, type Page, test } from "@playwright/test";

const ready = { timeout: 100_000 };

async function accessible(page: Page) {
  const { violations } = await new AxeBuilder({ page }).exclude("iframe").analyze();
  expect(violations.map(({ id, nodes }) => `${id}: ${nodes.map((node) => node.target).join(" ")}`)).toEqual([]);
  expect(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth)).toBeLessThanOrEqual(0);
}

/** With PICTURES=1 the pictures of the README are made again. */
async function picture(page: Page, name: string, project: string) {
  if (process.env.PICTURES) await page.screenshot({ path: `../docs/pictures/${name}-${project}.png` });
}

test("a report, from the sample to a file", async ({ page }, { project }) => {
  await page.goto("/");
  await expect(page.getByRole("heading", { level: 1 })).toContainText("A PDF you can change.");
  await accessible(page);
  await picture(page, "start", project.name);

  await page.getByRole("button", { name: "Report" }).click();
  await expect(page.getByText("3 pages with 7 headings, 2 tables, 1 picture")).toBeVisible(ready);
  await expect(page.getByRole("heading", { level: 1 })).toBeFocused();
  const found = page.frameLocator("iframe");
  await expect(found.getByRole("heading", { name: "Harbour Lane Garden: the year in numbers" })).toBeVisible();
  await expect(found.getByRole("cell", { name: "Lindqvist" }).first()).toBeAttached();
  await accessible(page);
  await picture(page, "result", project.name);
  if (process.env.PICTURES && project.name === "computer") {
    await page.getByRole("region", { name: "Compare" }).screenshot({ path: "../docs/pictures/compare.png" });
  }

  const [word] = await Promise.all([
    page.waitForEvent("download"),
    page.getByRole("button", { name: "Download the Word file" }).click(),
  ]);
  expect(word.suggestedFilename()).toBe("report.docx");
  await page.getByText("Excel", { exact: true }).click();
  await expect(page.getByLabel("With pictures")).toBeHidden();
  const [excel] = await Promise.all([
    page.waitForEvent("download"),
    page.getByRole("button", { name: "Download the Excel file" }).click(),
  ]);
  expect((await readFile(await excel.path())).subarray(0, 2).toString()).toBe("PK");

  await page.getByRole("button", { name: "Next" }).click();
  await expect(page.getByAltText("Page 2 of your file")).toBeAttached();
  await page.getByRole("button", { name: "Choose another file" }).click();
  await expect(page.getByRole("button", { name: "Choose a file" })).toBeVisible();
});

test("a form keeps its empty boxes, and only what is there can be chosen", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("button", { name: "Form" }).click();
  const row = page.frameLocator("iframe").getByRole("row", { name: "Telephone" });
  await expect(row.getByRole("cell")).toHaveCount(2, ready);
  await expect(page.getByRole("radio", { name: /Pictures/ })).toBeDisabled();
  await expect(page.getByText("No pictures were found")).toBeVisible();
});

test("some pages of a file", async ({ page }) => {
  await page.goto("/");
  await page.getByLabel("Only some pages").fill("3");
  await page.locator("input[type=file]").setInputFiles("public/samples/report.pdf");
  await expect(page.getByText(/^1 page with/)).toBeVisible(ready);
  await expect(page.frameLocator("iframe").getByRole("heading", { name: "Next year" })).toBeVisible();
});

test("what cannot be read is explained", async ({ page }) => {
  await page.goto("/");
  await page
    .locator("input[type=file]")
    .setInputFiles({ name: "a.txt", mimeType: "text/plain", buffer: Buffer.from("a") });
  await expect(page.getByText("Choose a PDF, or a JPG or PNG picture of a page.")).toBeFocused();
  const dropped = await page.evaluateHandle(() => {
    const data = new DataTransfer();
    data.items.add(new File([], "empty.pdf"));
    return data;
  });
  await page.getByRole("region", { name: "Choose a document" }).dispatchEvent("drop", { dataTransfer: dropped });
  await expect(page.getByText("This file is empty. Choose another one.")).toBeVisible();
  await page
    .locator("input[type=file]")
    .setInputFiles({ name: "a.pdf", mimeType: "application/pdf", buffer: Buffer.from("%PDF-1") });
  await expect(page.getByText("This PDF is damaged and cannot be opened")).toBeVisible(ready);
  await page.getByLabel("Only some pages").fill("9");
  await page.locator("input[type=file]").setInputFiles("public/samples/report.pdf");
  await expect(page.getByText("This document has the pages 1 to 3")).toBeVisible(ready);
  await accessible(page);
});

test("the headline can be changed, and dark colours can be read", async ({ page }) => {
  await page.emulateMedia({ colorScheme: "dark" });
  await page.goto("/");
  const line = page.getByRole("textbox", { name: "A headline that you can change" });
  await line.fill("My own words");
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("My own words");
  await line.press("Enter");
  await expect(line).toHaveText("My own words");
  await accessible(page);
});
