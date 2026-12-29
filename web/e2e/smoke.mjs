// One scan through a running copy: node web/e2e/smoke.mjs http://127.0.0.1:8091
import { readFile } from "node:fs/promises";

const site = process.argv[2] ?? "http://127.0.0.1:8091";
const body = new FormData();
body.append("file", new Blob([await readFile(new URL("../public/samples/scan.pdf", import.meta.url))]));
let job = await (await fetch(`${site}/v1/documents`, { method: "POST", body })).json();
for (let turn = 0; turn < 150 && ["waiting", "reading"].includes(job.state); turn++) {
  await new Promise((ready) => setTimeout(ready, 2000));
  job = await (await fetch(`${site}/v1/documents/${job.id}`)).json();
}
if (job.state !== "done" || job.summary.tables !== 1) throw new Error(JSON.stringify(job));
const word = await fetch(`${site}/v1/documents/${job.id}/file`);
if (!word.ok || (await word.arrayBuffer()).byteLength < 5000) throw new Error(`No Word file: ${word.status}`);
process.stdout.write(`${JSON.stringify(job.summary)}\n`);
