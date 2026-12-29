import { describe, expect, it } from "vitest";
import type { Job } from "./api";
import { downloadName, inWords, missing, percent, problemWith, step } from "./words";

const none = { pages: 1, headings: 0, tables: 0, pictures: 0, words: 0 };
const limits = { max_bytes: 10 * 1024 * 1024, max_pages: 20 };
const reading = (page: number, pages: number): Job => ({ id: "a", state: "reading", page, pages });

describe("what was found", () => {
  it.each([
    [
      { pages: 3, headings: 7, tables: 2, pictures: 1, words: 1240 },
      "3 pages with 7 headings, 2 tables, 1 picture and 1,240 words",
    ],
    [{ ...none, words: 1 }, "1 page with 1 word"],
    [none, "Nothing was found on this page"],
  ])("is one sentence", (summary, words) => expect(inWords(summary)).toBe(words));

  it("says which formats cannot be made", () => {
    expect(missing("xlsx", none)).toBe("No tables were found");
    expect(missing("pictures", { ...none, pictures: 1 })).toBeNull();
    expect(missing("docx", none)).toBeNull();
  });
});

describe("the steps", () => {
  it.each<[Job | null, string, number | null]>([
    [null, "Sending your file", null],
    [{ id: "a", state: "waiting", before: 0 }, "Your document is next", null],
    [{ id: "a", state: "waiting", before: 2 }, "Waiting for 2 other documents", null],
    [reading(0, 0), "Opening your document", null],
    [reading(0, 4), "Reading page 1 of 4", 0],
    [reading(3, 4), "Reading page 4 of 4", 75],
    [reading(4, 4), "Putting the pages together", 100],
  ])("are told in words", (job, words, done) => {
    expect(step(job)).toBe(words);
    expect(percent(job)).toBe(done);
  });
});

describe("a file", () => {
  const file = { size: 5, name: "a.pdf", type: "application/pdf" };
  it.each([
    [file, null],
    [{ ...file, name: "PHOTO.JPG", type: "" }, null],
    [{ ...file, size: 0 }, "This file is empty. Choose another one."],
    [{ ...file, name: "a.docx", type: "x" }, "Choose a PDF, or a JPG or PNG picture of a page."],
    [{ ...file, size: 11 * 1024 * 1024 }, "Choose a file of up to 10 MB."],
  ])("is looked at before it is sent", (given, problem) => expect(problemWith(given, limits)).toBe(problem));

  it.each([
    ["report.final.pdf", "docx", "report.final.docx"],
    [".pdf", "md", "document.md"],
    ["scan", "zip", "scan.zip"],
  ])("keeps its name", (name, ending, made) => expect(downloadName(name, ending)).toBe(made));
});
