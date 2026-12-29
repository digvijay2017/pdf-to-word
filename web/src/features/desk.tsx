"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { ApiError, follow, forget, getHealth, type Job, type Limits, type Summary, sendDocument } from "@/lib/api";
import { problemWith } from "@/lib/words";
import { Progress } from "./progress";
import { Result } from "./result";
import { Start } from "./start";

/** What the service takes, until it has told us itself. */
const USUAL: Limits = { max_bytes: 10 * 1024 * 1024, max_pages: 20 };

type Now =
  | { at: "start"; problem?: string }
  | { at: "work"; name: string; job: Job | null }
  | { at: "result"; name: string; id: string; summary: Summary };

/** One document from beginning to end. */
export function Desk() {
  const [now, setNow] = useState<Now>({ at: "start" });
  const [limits, setLimits] = useState(USUAL);
  const running = useRef<AbortController>(null);
  const kept = useRef<string>(null);

  useEffect(() => {
    const asking = new AbortController();
    getHealth(asking.signal).then(
      (health) => setLimits(health.limits),
      () => undefined, // choosing a file says what is wrong
    );
    const leave = (event: PageTransitionEvent) => {
      if (!event.persisted && kept.current) forget(kept.current);
    };
    window.addEventListener("pagehide", leave);
    return () => {
      asking.abort();
      window.removeEventListener("pagehide", leave);
    };
  }, []);

  const again = useCallback((problem?: string) => {
    running.current?.abort();
    if (kept.current) forget(kept.current);
    kept.current = null;
    setNow({ at: "start", problem });
  }, []);

  const begin = useCallback(
    async (file: File, pages: string) => {
      const problem = problemWith(file, limits);
      if (problem) return setNow({ at: "start", problem });
      const { name } = file;
      const mine = new AbortController();
      running.current?.abort();
      running.current = mine;
      setNow({ at: "work", name, job: null });
      try {
        const sent = await sendDocument(file, pages, mine.signal);
        kept.current = sent.id;
        const end = await follow(sent, (job) => setNow({ at: "work", name, job }), mine.signal);
        if (end.state === "done") setNow({ at: "result", name, id: end.id, summary: end.summary });
        else if (end.state === "failed") again(end.message);
      } catch (error) {
        if (!mine.signal.aborted) again(error instanceof ApiError ? error.message : "Something went wrong. Try again.");
      }
    },
    [again, limits],
  );

  if (now.at === "work") return <Progress name={now.name} job={now.job} onStop={() => again()} />;
  if (now.at === "result")
    return <Result name={now.name} id={now.id} summary={now.summary} onAgain={() => again()} onGone={again} />;
  return <Start limits={limits} problem={now.problem} onFile={begin} />;
}
