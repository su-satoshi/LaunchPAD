"use client";
import Link from "next/link";
import { useEffect, useState } from "react";
import clsx from "clsx";
import type { QueueItem } from "@/lib/api";
import { time } from "@/lib/format";

// Today's Runner applications on a timeline from the window start to its end.
// Each dot is one application at its planned time, coloured by status; the glowing line is now.
const START = 8, END = 20;

function pos(iso: string) {
  const d = new Date(iso);
  const h = d.getHours() + d.getMinutes() / 60;
  return Math.max(0, Math.min(100, ((h - START) / (END - START)) * 100));
}

const STYLE: Record<string, string> = {
  applied: "bg-ok shadow-[0_0_0_3px_#1B1526]",
  running: "boarding h-4 w-4 bg-citrine",
  needs_you: "bg-citrine shadow-[0_0_0_3px_#1B1526] ring-2 ring-citrine/40",
  failed: "bg-bad shadow-[0_0_0_3px_#1B1526]",
  planned: "border-2 border-blush bg-surface",
  filled_dry_run: "border-2 border-ok bg-surface",
};
const LEGEND = [
  ["Sent", "bg-ok"], ["Applying", "bg-citrine"], ["Filled (test)", "border-2 border-ok"], ["Scheduled", "border-2 border-blush"],
] as const;

export default function LaunchWindow({ items, target }: { items: QueueItem[]; target: number }) {
  const [now, setNow] = useState<number | null>(null);
  useEffect(() => {
    const tick = () => setNow(pos(new Date().toISOString()));
    tick();
    const t = setInterval(tick, 60_000);
    return () => clearInterval(t);
  }, []);
  const current = items.find((q) => q.status === "running");
  const next = items.find((q) => q.status === "planned" && new Date(q.planned_for).getTime() > Date.now());
  const label = current ?? next;
  const hours = Array.from({ length: (END - START) / 2 + 1 }, (_, i) => START + i * 2);

  return (
    <section className="panel p-6" aria-labelledby="lw-title">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-baseline gap-3">
          <h2 id="lw-title" className="h2">Today's applications</h2>
          <span className="text-sm text-muted">{items.length} of {target} planned</span>
        </div>
        <ul className="flex flex-wrap gap-4 text-xs text-muted">
          {LEGEND.map(([l, c]) => <li key={l} className="flex items-center gap-1.5"><span className={clsx("h-2.5 w-2.5 rounded-full", c)} />{l}</li>)}
        </ul>
      </div>

      {items.length === 0 ? (
        <p className="mt-6 text-[15px] text-muted">Nothing planned yet. Applications show up here after LaunchPAD finds jobs that match.</p>
      ) : (
        <>
          <div className="relative mt-7 h-20">
            <div className="absolute inset-x-0 top-1/2 h-0.5 -translate-y-1/2 rounded bg-line" />
            {now !== null && <div className="absolute left-0 top-1/2 h-0.5 -translate-y-1/2 rounded bg-blush" style={{ width: `${now}%` }} />}
            {now !== null && now > 0 && now < 100 && (
              <div className="absolute bottom-1 top-1 w-0.5 -translate-x-1/2 bg-citrine shadow-[0_0_14px_#E9D24C]" style={{ left: `${now}%` }} aria-hidden="true">
                <span className="absolute -top-5 left-1/2 -translate-x-1/2 whitespace-nowrap text-[11px] font-semibold text-citrine">Now</span>
              </div>
            )}
            {items.map((q) => (
              <Link key={q.id} href={`/applications?item=${q.id}`} title={`${time(q.planned_for)} ${q.job.title}, ${q.job.company}`}
                aria-label={`${time(q.planned_for)} ${q.job.title} at ${q.job.company}: ${q.status.replace("_", " ")}`}
                className={clsx("absolute top-1/2 h-3 w-3 -translate-x-1/2 -translate-y-1/2 rounded-full transition-transform hover:scale-150",
                  STYLE[q.status] ?? "bg-muted")}
                style={{ left: `${pos(q.planned_for)}%` }} />
            ))}
          </div>
          <div className="mt-1 flex justify-between text-[11px] font-medium text-muted">
            {hours.map((h) => <span key={h}>{h === 12 ? "12pm" : h > 12 ? `${h - 12}pm` : `${h}am`}</span>)}
          </div>
          {label && (
            <p className="mt-4 text-sm">
              <span className="font-semibold text-citrine">{current ? "Applying now" : `Next at ${time(label.planned_for)}`}</span>
              <span className="text-muted">: {label.job.title}, {label.job.company}</span>
            </p>
          )}
        </>
      )}
    </section>
  );
}
