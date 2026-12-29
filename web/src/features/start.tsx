"use client";

import { type DragEvent, useEffect, useId, useRef, useState } from "react";
import type { Limits } from "@/lib/api";

const SAMPLES = [
  { file: "report", name: "Report", what: "Tables over three pages" },
  { file: "graphs", name: "Graphs", what: "Kept as pictures" },
  { file: "form", name: "Form", what: "With its empty boxes" },
  { file: "scan", name: "Scan", what: "Only a photo of text" },
];

type Props = { limits: Limits; problem?: string; onFile: (file: File, pages: string) => void };

export function Start({ limits, problem, onFile }: Props) {
  const [pages, setPages] = useState("");
  const [over, setOver] = useState(false);
  const [failed, setFailed] = useState(false);
  const input = useRef<HTMLInputElement>(null);
  const alert = useRef<HTMLParagraphElement>(null);
  const hint = useId();
  const said = failed ? "The sample could not be loaded. Try again." : problem;

  useEffect(() => {
    if (said) alert.current?.focus();
  }, [said]);

  // A file that is dropped beside the sheet must not replace the page.
  useEffect(() => {
    const stop = (event: Event) => event.preventDefault();
    window.addEventListener("dragover", stop);
    window.addEventListener("drop", stop);
    return () => {
      window.removeEventListener("dragover", stop);
      window.removeEventListener("drop", stop);
    };
  }, []);

  const drop = (event: DragEvent) => {
    event.preventDefault();
    setOver(false);
    const [file] = event.dataTransfer.files;
    if (file) onFile(file, pages);
  };

  const sample = async (name: string) => {
    setFailed(false);
    try {
      const answer = await fetch(`/samples/${name}.pdf`);
      if (!answer.ok) throw new Error();
      onFile(new File([await answer.blob()], `${name}.pdf`, { type: "application/pdf" }), "");
    } catch {
      setFailed(true);
    }
  };

  return (
    <>
      <div className="pt-6 pb-10 sm:pt-12">
        <h1 className="text-[clamp(2.5rem,8vw,5.25rem)] leading-[1.02] font-black tracking-[-0.035em]">
          <Headline />
        </h1>
        <p className="mt-6 max-w-xl text-lg leading-relaxed">
          Go on, type in that line. Then do the same with your PDF: get it back as Word, Excel, Markdown or a web page,
          with real headings and tables.
        </p>
      </div>

      <section
        aria-label="Choose a document"
        onDragOver={(event) => {
          event.preventDefault();
          setOver(true);
        }}
        onDragLeave={(event) => {
          if (!event.currentTarget.contains(event.relatedTarget as Node | null)) setOver(false);
        }}
        onDrop={drop}
        className={`grid gap-10 p-6 sm:p-10 lg:grid-cols-[1fr_1.15fr] ${over ? "bg-marker text-on-marker" : "bg-sheet"}`}
      >
        <div>
          <h2 className="text-2xl font-bold">{over ? "Let go to begin" : "Drop a PDF here"}</h2>
          <p className="mt-2 max-w-sm">
            Or a JPG or PNG picture of a page. Up to {Math.floor(limits.max_bytes / 1024 / 1024)} MB and{" "}
            {limits.max_pages} pages.
          </p>
          {said && (
            <p
              ref={alert}
              tabIndex={-1}
              role="alert"
              className="mt-5 border-l-4 border-alarm pl-3 font-semibold text-alarm"
            >
              {said}
            </p>
          )}
          <button type="button" className="button button-main mt-6 px-6 text-lg" onClick={() => input.current?.click()}>
            Choose a file
          </button>
          <input
            ref={input}
            type="file"
            hidden
            accept=".pdf,.jpg,.jpeg,.png,application/pdf,image/jpeg,image/png"
            onChange={(event) => {
              const file = event.target.files?.[0];
              event.target.value = "";
              if (file) onFile(file, pages);
            }}
          />
          <label className="mt-8 block max-w-xs font-semibold">
            Only some pages
            <input
              type="text"
              value={pages}
              maxLength={200}
              onChange={(event) => setPages(event.target.value)}
              aria-describedby={hint}
              className="mt-1 block w-full font-normal"
            />
          </label>
          <p id={hint} className="mt-1 text-sm">
            For example 1-3, 7. Leave it empty for every page.
          </p>
        </div>

        <div>
          <h2 className="text-lg font-bold">No PDF at hand? Try one of these</h2>
          <ul className="mt-4 grid grid-cols-2 gap-x-5 gap-y-6 sm:grid-cols-4">
            {SAMPLES.map(({ file, name, what }) => (
              <li key={file}>
                <button
                  type="button"
                  onClick={() => sample(file)}
                  className="group block w-full cursor-pointer text-left"
                >
                  <img
                    src={`/samples/${file}.webp`}
                    alt=""
                    width={357}
                    height={505}
                    className="aspect-[1/1.2] w-full border border-line object-cover object-top group-hover:border-ink"
                  />
                  <span className="mt-2 block font-bold group-hover:underline">{name}</span>
                  <span className="block text-sm">{what}</span>
                </button>
              </li>
            ))}
          </ul>
        </div>
      </section>

      <div className="mt-12 grid gap-10 leading-relaxed md:grid-cols-3">
        <section>
          <h2 className="text-lg font-bold">What comes back</h2>
          <p className="mt-2">
            Headings, lists, tables with merged cells, pictures and graphs. A table that runs over several pages becomes
            one table again, and a form keeps its empty boxes.
          </p>
        </section>
        <section>
          <h2 className="text-lg font-bold">What does not</h2>
          <p className="mt-2">
            Fonts, colours and columns side by side. A graph stays a picture. Scans are read letter by letter, so check
            names and numbers.
          </p>
        </section>
        <section>
          <h2 className="text-lg font-bold">Your file stays yours</h2>
          <p className="mt-2">
            It is read on this server and nowhere else, kept in memory, and deleted when you leave, or 15 minutes after
            you last used it.
          </p>
        </section>
      </div>
    </>
  );
}

/** The one line that shows what this is about: people can type in it. */
function Headline() {
  const [touched, setTouched] = useState(false);
  return (
    // biome-ignore lint/a11y/useSemanticElements: an input cannot wrap over lines like a headline
    <span
      role="textbox"
      tabIndex={0}
      aria-label="A headline that you can change"
      aria-multiline="false"
      contentEditable="plaintext-only"
      suppressContentEditableWarning
      spellCheck={false}
      onFocus={() => setTouched(true)}
      onKeyDown={(event) => {
        if (event.key === "Enter") event.preventDefault();
        if (event.key === "Escape") event.currentTarget.blur();
      }}
      className={`marked cursor-text px-[0.08em] outline-offset-8 ${touched ? "" : "caret"}`}
    >
      A PDF you can change.
    </span>
  );
}
