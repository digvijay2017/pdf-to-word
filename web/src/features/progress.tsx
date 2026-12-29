"use client";

import type { Job } from "@/lib/api";
import { percent, step } from "@/lib/words";

export function Progress({ name, job, onStop }: { name: string; job: Job | null; onStop: () => void }) {
  const done = percent(job);
  return (
    <section aria-label="Progress" className="mt-6 bg-sheet p-6 sm:mt-12 sm:p-10">
      <p className="break-words">{name}</p>
      <h1 role="status" className="mt-2 text-3xl font-black tracking-tight sm:text-5xl">
        {step(job)}
      </h1>
      <div
        role="progressbar"
        aria-label="Pages that were read"
        aria-valuemin={0}
        aria-valuemax={100}
        aria-valuenow={done ?? undefined}
        className="mt-8 h-4 border border-ink"
      >
        <div className="h-full bg-marker transition-[width] duration-500" style={{ width: `${done ?? 0}%` }} />
      </div>
      <p className="mt-4 max-w-xl">A page takes a few seconds. A scan takes a little longer.</p>
      <button type="button" className="button mt-6" onClick={onStop}>
        Stop
      </button>
    </section>
  );
}
