import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { ApiError, follow, getFile, type Job, sendDocument } from "./api";

const answers = (...given: (Response | Error)[]) => {
  const made = vi.fn(async (_path: string, _options?: RequestInit) => {
    const next = given.shift();
    if (!next || next instanceof Error) throw next ?? new Error("no more answers");
    return next;
  });
  vi.stubGlobal("fetch", made);
  return made;
};
const waiting: Job = { id: "a", state: "waiting", before: 0 };
const done = { id: "a", state: "done", summary: {} };
const { signal } = new AbortController();

beforeEach(() => void vi.useFakeTimers());
afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

it("follows a document until it is ready, also over a short interruption", async () => {
  answers(
    new TypeError("offline"),
    new Response("", { status: 502 }),
    Response.json({ id: "a", state: "reading", page: 1, pages: 2 }),
    Response.json(done),
  );
  const told: string[] = [];
  const end = follow(waiting, (job) => told.push(job.state), signal);
  await vi.runAllTimersAsync();
  expect((await end).state).toBe("done");
  expect(told).toEqual(["waiting", "waiting", "waiting", "reading"]);
});

it("stops when the document is gone, and after a long interruption", async () => {
  answers(Response.json({ message: "Gone" }, { status: 404 }));
  const gone = expect(follow(waiting, () => {}, signal)).rejects.toEqual(new ApiError(404, "Gone"));
  await vi.runAllTimersAsync();
  await gone;
  const calls = answers();
  const lost = expect(follow(waiting, () => {}, signal)).rejects.toMatchObject({ status: 0 });
  await vi.runAllTimersAsync();
  await lost;
  expect(calls).toHaveBeenCalledTimes(5);
});

it("does not tell the service the name of the file", async () => {
  const calls = answers(Response.json(waiting));
  await sendDocument(new File(["x"], "my secret.pdf"), "1-2", signal);
  const body = calls.mock.calls[0]?.[1]?.body as FormData;
  expect((body.get("file") as File).name).toBe("document");
  expect(body.get("pages")).toBe("1-2");
});

it("knows a zipped answer", async () => {
  answers(new Response("x", { headers: { "content-type": "application/zip" } }), new Response("x"));
  expect((await getFile("a", "md", true, "a4")).ending).toBe("zip");
  expect((await getFile("a", "md", false, "a4")).ending).toBe("md");
});
