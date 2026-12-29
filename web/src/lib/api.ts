/** Empty when the website and the service share one address. */
const ADDRESS = process.env.NEXT_PUBLIC_API_URL ?? "";
const PAUSE_MS = 1200;
/** Calls that may fail one after the other before we say so: a phone changes networks now and then. */
const PATIENCE = 5;

export const FORMATS = ["docx", "xlsx", "md", "html", "pictures"] as const;
export type Format = (typeof FORMATS)[number];
export type Paper = "a4" | "letter";
export type Limits = { max_bytes: number; max_pages: number };
export type Summary = { pages: number; headings: number; tables: number; pictures: number; words: number };
export type Job = { id: string } & (
  | { state: "waiting"; before: number }
  | { state: "reading"; page: number; pages: number }
  | { state: "done"; summary: Summary }
  | { state: "failed"; message: string }
);

/** A problem in words that can be shown. Status 0: no answer at all. */
export class ApiError extends Error {
  constructor(
    readonly status: number,
    message: string,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

async function call(path: string, options: RequestInit = {}) {
  let answer: Response;
  try {
    answer = await fetch(`${ADDRESS}${path}`, options);
  } catch (error) {
    if (options.signal?.aborted) throw error;
    throw new ApiError(0, "The service cannot be reached. Try again in a moment.");
  }
  if (answer.ok) return answer;
  const { message } = (await answer.json().catch(() => ({}))) as { message?: string };
  throw new ApiError(answer.status, message ?? "Something went wrong. Try again.");
}

export async function getHealth(signal?: AbortSignal): Promise<{ ready: boolean; limits: Limits }> {
  return (await call("/health", { signal })).json();
}

export async function sendDocument(file: Blob, pages: string, signal: AbortSignal): Promise<Job> {
  const body = new FormData();
  // The name of the file is nobody else's business.
  body.append("file", file, "document");
  body.append("pages", pages);
  return (await call("/v1/documents", { method: "POST", body, signal })).json();
}

/** Asks until the document is ready, and tells every step. */
export async function follow(job: Job, tell: (job: Job) => void, signal: AbortSignal): Promise<Job> {
  let now = job;
  let missed = 0;
  while (now.state === "waiting" || now.state === "reading") {
    tell(now);
    await pause(PAUSE_MS, signal);
    try {
      now = await (await call(`/v1/documents/${job.id}`, { signal })).json();
      missed = 0;
    } catch (error) {
      if (!(error instanceof ApiError) || (error.status !== 0 && error.status < 500) || ++missed === PATIENCE)
        throw error;
    }
  }
  return now;
}

export async function getFile(id: string, format: Format, pictures: boolean, paper: Paper) {
  const choice = new URLSearchParams({ format, pictures: String(pictures), paper });
  const answer = await call(`/v1/documents/${id}/file?${choice}`);
  const zipped = answer.headers.get("content-type")?.startsWith("application/zip") ?? false;
  return { body: await answer.blob(), ending: zipped ? "zip" : format };
}

export const originalAddress = (id: string, page: number) => `${ADDRESS}/v1/documents/${id}/pages/${page}/original`;

export const getResult = async (id: string, page: number, pictures: boolean, signal: AbortSignal) =>
  (await call(`/v1/documents/${id}/pages/${page}/result?pictures=${pictures}`, { signal })).text();

/** Also when the page is being closed. It is deleted later anyway, so nobody needs to know when this fails. */
export const forget = (id: string) =>
  void fetch(`${ADDRESS}/v1/documents/${id}`, { method: "DELETE", keepalive: true }).catch(() => undefined);

function pause(ms: number, signal: AbortSignal) {
  return new Promise<void>((ready, stopped) => {
    const stop = () => {
      clearTimeout(timer);
      stopped(new DOMException("Stopped", "AbortError"));
    };
    const timer = setTimeout(() => {
      signal.removeEventListener("abort", stop);
      ready();
    }, ms);
    if (signal.aborted) stop();
    else signal.addEventListener("abort", stop, { once: true });
  });
}
