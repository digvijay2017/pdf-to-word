"use client";

import { useEffect, useEffectEvent, useRef, useState } from "react";
import {
  ApiError,
  FORMATS,
  type Format,
  getFile,
  getResult,
  originalAddress,
  type Paper,
  type Summary,
} from "@/lib/api";
import { downloadName, FORMAT_WORDS, inWords, missing } from "@/lib/words";

type Props = {
  name: string;
  id: string;
  summary: Summary;
  onAgain: () => void;
  onGone: (problem: string) => void;
};

export function Result({ name, id, summary, onAgain, onGone }: Props) {
  const [format, setFormat] = useState<Format>("docx");
  const [pictures, setPictures] = useState(true);
  const [paper, setPaper] = useState<Paper>("a4");
  const [busy, setBusy] = useState(false);
  const [said, setSaid] = useState("");
  const title = useRef<HTMLHeadingElement>(null);

  useEffect(() => title.current?.focus(), []);

  const failed = (error: unknown) => {
    const message = error instanceof ApiError ? error.message : "Something went wrong. Try again.";
    if (error instanceof ApiError && error.status === 404) onGone(message);
    else setSaid(message);
  };

  const download = async () => {
    setBusy(true);
    setSaid("");
    try {
      const { body, ending } = await getFile(id, format, pictures, paper);
      const address = URL.createObjectURL(body);
      const link = document.createElement("a");
      link.href = address;
      link.download = downloadName(name, ending);
      link.click();
      setTimeout(() => URL.revokeObjectURL(address), 60_000);
    } catch (error) {
      failed(error);
    } finally {
      setBusy(false);
    }
  };

  return (
    <>
      <div className="flex flex-wrap items-start justify-between gap-4 pt-6 pb-6 sm:pt-10">
        <div className="min-w-0">
          <h1
            ref={title}
            tabIndex={-1}
            className="text-3xl font-black tracking-tight break-words outline-none sm:text-5xl"
          >
            {name}
          </h1>
          <p className="mt-3 text-lg">{inWords(summary)}</p>
        </div>
        <button type="button" className="button" onClick={onAgain}>
          Choose another file
        </button>
      </div>

      <section aria-label="Download" className="bg-sheet p-5 sm:p-7">
        <fieldset>
          <legend className="text-lg font-bold">Take it with you as</legend>
          <div className="mt-3 grid gap-2 sm:grid-cols-2 lg:grid-cols-5">
            {FORMATS.map((each) => {
              const why = missing(each, summary);
              return (
                <label
                  key={each}
                  className={`block border p-3 has-focus-visible:outline-3 has-focus-visible:outline-offset-2 ${
                    why
                      ? "border-dashed border-line text-quiet"
                      : each === format
                        ? "cursor-pointer border-ink bg-marker text-on-marker"
                        : "cursor-pointer border-line hover:border-ink"
                  }`}
                >
                  <input
                    type="radio"
                    name="format"
                    value={each}
                    checked={each === format}
                    disabled={Boolean(why)}
                    onChange={() => setFormat(each)}
                    className="sr-only"
                  />
                  <span className="block font-bold">{FORMAT_WORDS[each].name}</span>
                  <span className="block text-sm">{why ?? FORMAT_WORDS[each].what}</span>
                </label>
              );
            })}
          </div>
        </fieldset>
        <div className="mt-5 flex flex-wrap items-center gap-x-7 gap-y-4">
          <button type="button" className="button button-main px-6 text-lg" disabled={busy} onClick={download}>
            {busy ? "One moment" : FORMAT_WORDS[format].button}
          </button>
          {format !== "xlsx" && format !== "pictures" && summary.pictures > 0 && (
            <label className="flex min-h-11 items-center gap-2">
              <input type="checkbox" checked={pictures} onChange={(event) => setPictures(event.target.checked)} />
              With pictures
            </label>
          )}
          {format === "docx" && (
            <label className="flex items-center gap-2">
              Paper
              <select value={paper} onChange={(event) => setPaper(event.target.value as Paper)}>
                <option value="a4">A4</option>
                <option value="letter">US Letter</option>
              </select>
            </label>
          )}
        </div>
        <p role="status" className="mt-3 font-semibold text-alarm empty:hidden">
          {said}
        </p>
      </section>

      <Compare id={id} pages={summary.pages} pictures={pictures} onProblem={failed} />
    </>
  );
}

type CompareProps = { id: string; pages: number; pictures: boolean; onProblem: (error: unknown) => void };

/** The page as it was, beside what was found on it. */
function Compare({ id, pages, pictures, onProblem }: CompareProps) {
  const [page, setPage] = useState(1);
  const [side, setSide] = useState<"original" | "result">("result");
  const [html, setHtml] = useState("");
  const problem = useEffectEvent(onProblem);

  useEffect(() => {
    const asking = new AbortController();
    getResult(id, page, pictures, asking.signal).then(setHtml, (error) => {
      if (!asking.signal.aborted) problem(error);
    });
    return () => asking.abort();
  }, [id, page, pictures]);

  const tab = (which: typeof side, words: string) => (
    <button
      type="button"
      aria-pressed={side === which}
      onClick={() => setSide(which)}
      className={`button flex-1 ${side === which ? "border-ink bg-marker text-on-marker" : ""}`}
    >
      {words}
    </button>
  );

  return (
    <section aria-label="Compare" className="mt-10">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h2 className="text-2xl font-bold">Check it page by page</h2>
        {pages > 1 && (
          <div className="flex items-center gap-3">
            <button type="button" className="button" disabled={page === 1} onClick={() => setPage(page - 1)}>
              Previous
            </button>
            <span role="status">
              Page {page} of {pages}
            </span>
            <button type="button" className="button" disabled={page === pages} onClick={() => setPage(page + 1)}>
              Next
            </button>
          </div>
        )}
      </div>
      <div className="mt-4 flex gap-2 md:hidden">
        {tab("original", "Your file")}
        {tab("result", "What we found")}
      </div>
      <div className="mt-4 grid gap-5 md:grid-cols-2">
        <figure className={`${side === "original" ? "" : "hidden"} md:block`}>
          <figcaption className="mb-2 hidden font-semibold md:block">Your file</figcaption>
          <img src={originalAddress(id, page)} alt={`Page ${page} of your file`} className="w-full bg-white" />
        </figure>
        <figure className={`${side === "result" ? "" : "hidden"} md:block`}>
          <figcaption className="mb-2 hidden font-semibold md:block">What we found</figcaption>
          <iframe
            title={`What was found on page ${page}`}
            sandbox=""
            srcDoc={html}
            className="aspect-[1/1.414] w-full bg-white"
          />
        </figure>
      </div>
      <p className="mt-3 text-quiet">A table that runs over several pages is shown on the page where it begins.</p>
    </section>
  );
}
