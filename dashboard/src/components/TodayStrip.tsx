"use client";
import Link from "next/link";
import clsx from "clsx";
import type { QueueItem } from "@/lib/api";
import { time } from "@/lib/format";

// Today's auto-applications: one block per application (B), then what's happening now and next (A).
const BLOCK: Record<string, string> = {
  applied: "bg-purplesoft",
  running: "bg-purple",
  needs_you: "bg-white",
  failed: "bg-bad",
  filled_dry_run: "bg-white/40",
  planned: "border border-white/30",
};
const KEY: [string, string, string][] = [
  ["applied", "sent", "bg-purplesoft"], ["running", "applying", "bg-purple"], ["needs_you", "waiting for you", "bg-white"],
  ["filled_dry_run", "filled (test)", "bg-white/40"], ["failed", "didn't go through", "bg-bad"], ["planned", "scheduled", "border border-white/40"],
];

export default function TodayStrip({ items }: { items: QueueItem[] }) {
  const sorted = [...items].sort((a, b) => a.planned_for.localeCompare(b.planned_for));
  const counts = sorted.reduce<Record<string, number>>((m, q) => ({ ...m, [q.status]: (m[q.status] ?? 0) + 1 }), {});
  const now = sorted.find((q) => q.status === "running");
  const next = sorted.filter((q) => q.status === "planned" && new Date(q.planned_for).getTime() > Date.now()).slice(0, now ? 3 : 4);
  const rows = [...(now ? [now] : []), ...next];

  return (
    <div>
      <div className="flex gap-1" role="list" aria-label="Today's applications in order">
        {sorted.map((q) => (
          <Link key={q.id} href={`/applications?item=${q.id}`} role="listitem"
            title={`${time(q.planned_for)} ${q.job.title}, ${q.job.company}`}
            aria-label={`${time(q.planned_for)} ${q.job.title} at ${q.job.company}: ${q.status.replace("_", " ")}`}
            className={clsx("h-3 min-w-[6px] flex-1 rounded-[3px] transition-opacity hover:opacity-70", BLOCK[q.status] ?? "bg-white/20")} />
        ))}
      </div>
      <ul className="mt-3 flex flex-wrap gap-x-4 gap-y-1.5 text-xs text-white/60">
        {KEY.filter(([k]) => counts[k]).map(([k, label, cls]) => (
          <li key={k} className="flex items-center gap-1.5"><span className={clsx("h-2.5 w-2.5 rounded-sm", cls)} />{counts[k]} {label}</li>
        ))}
      </ul>

      {rows.length > 0 && (
        <ul className="mt-6 border-t border-white/10">
          {rows.map((q) => {
            const isNow = q.status === "running";
            const isNext = !isNow && q === next[0];
            return (
              <li key={q.id} className="border-b border-white/10">
                <Link href={`/applications?item=${q.id}`} className="group flex items-center gap-4 py-3 text-[15px]">
                  <span className={clsx("w-12 shrink-0 text-sm tabular-nums", isNow ? "font-semibold text-purplesoft" : "text-white/55")}>
                    {isNow ? "Now" : time(q.planned_for)}</span>
                  <span className="min-w-0 flex-1 truncate">{q.job.title}<span className="text-white/55">, {q.job.company}</span></span>
                  {isNow && <span className="chip border-purple bg-purple text-white">Applying</span>}
                  {isNext && <span className="chip border-purplesoft/60 bg-transparent text-purplesoft">Next</span>}
                </Link>
              </li>
            );
          })}
        </ul>
      )}
    </div>
  );
}
