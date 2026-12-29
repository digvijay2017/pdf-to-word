import type { Format, Job, Limits, Summary } from "./api";

const some = (count: number, one: string, more = `${one}s`) =>
  `${count.toLocaleString("en")} ${count === 1 ? one : more}`;

/** "3 pages with 7 headings, 2 tables and 1 picture". */
export function inWords({ pages, headings, tables, pictures, words }: Summary): string {
  const parts = [
    headings && some(headings, "heading"),
    tables && some(tables, "table"),
    pictures && some(pictures, "picture"),
    words && some(words, "word"),
  ].filter((part): part is string => Boolean(part));
  if (!parts.length) return `Nothing was found on ${pages === 1 ? "this page" : "these pages"}`;
  const last = parts.pop();
  return `${some(pages, "page")} with ${parts.length ? `${parts.join(", ")} and ${last}` : last}`;
}

export function step(job: Job | null): string {
  if (!job) return "Sending your file";
  if (job.state === "waiting")
    return job.before ? `Waiting for ${some(job.before, "other document")}` : "Your document is next";
  if (job.state === "reading" && job.pages)
    return job.page < job.pages ? `Reading page ${job.page + 1} of ${job.pages}` : "Putting the pages together";
  return "Opening your document";
}

/** From 0 to 100; null when there is nothing to measure yet. */
export const percent = (job: Job | null) =>
  job?.state === "reading" && job.pages ? Math.round((job.page / job.pages) * 100) : null;

/** What stops this file, before it is sent; null when nothing does. */
export function problemWith(file: { size: number; name: string; type: string }, limits: Limits): string | null {
  if (!file.size) return "This file is empty. Choose another one.";
  if (!/\.(pdf|jpe?g|png)$/i.test(file.name) && !/^(application\/pdf|image\/(jpeg|png))$/.test(file.type))
    return "Choose a PDF, or a JPG or PNG picture of a page.";
  if (file.size > limits.max_bytes) return `Choose a file of up to ${Math.floor(limits.max_bytes / 1024 / 1024)} MB.`;
  return null;
}

export const FORMAT_WORDS: Record<Format, { name: string; what: string; button: string }> = {
  docx: { name: "Word", what: "Text, tables and pictures to edit", button: "Download the Word file" },
  xlsx: { name: "Excel", what: "Every table on its own sheet", button: "Download the Excel file" },
  md: { name: "Markdown", what: "Plain text for notes and code", button: "Download the Markdown file" },
  html: { name: "Web page", what: "One file for every browser", button: "Download the web page" },
  pictures: { name: "Pictures", what: "All pictures and graphs in a ZIP file", button: "Download the pictures" },
};

/** Why a format cannot be made from this document. */
export function missing(format: Format, summary: Summary): string | null {
  if (format === "xlsx" && !summary.tables) return "No tables were found";
  if (format === "pictures" && !summary.pictures) return "No pictures were found";
  return null;
}

export const downloadName = (name: string, ending: string) => `${name.replace(/\.[^.]+$/, "") || "document"}.${ending}`;
