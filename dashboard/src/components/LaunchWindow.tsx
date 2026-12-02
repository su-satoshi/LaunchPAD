"use client";
import Link from "next/link";
import { useEffect, useState } from "react";
import clsx from "clsx";
import type { QueueItem } from "@/lib/api";
import { time } from "@/lib/format";

// Today's auto-apply applications on an 8am-8pm line, drawn on the black dashboard panel.
const START = 8, END = 20;

function pos(iso: string) {
  const d = new Date(iso);
  const h = d.getHours() + d.getMinutes() / 60;
  return Math.max(0, Math.min(100, ((h - START) / (END - START)) * 100));
}

const STYLE: Record<string, string> = {
  applied: "bg-purplesoft",
  running: "boarding h-4 w-4 bg-white",
  needs_you: "bg-white",
  failed: "bg-bad",
  planned: "border-2 border-purplesoft bg-ink",
  filled_dry_run: "border-2 border-white/60 bg-ink",
};
export const LEGEND = [
  ["Sent", "bg-purplesoft"], ["Applying now", "bg-white ring-2 ring-purplesoft/40"], ["Waiting for you", "bg-white"],
  ["Scheduled", "border-2 border-purplesoft"], ["Filled (test)", "border-2 border-white/60"],
] as const;

export default function LaunchWindow({ items }: { items: QueueItem[] }) {
  const [now, setNow] = useState<number | null>(null);
  useEffect(() => {
    const tick = () => setNow(pos(new Date().toISOString()));
    tick();
    const t = setInterval(tick, 60_000);
    return () => clearInterval(t);
  }, []);
  const hours = Array.from({ length: (END - START) / 2 + 1 }, (_, i) => START + i * 2);
  return (
    <div>
      <div className="relative h-16">
        <div className="absolute inset-x-0 top-1/2 h-px -translate-y-1/2 bg-white/15" />
        {now !== null && <div className="absolute left-0 top-1/2 h-0.5 -translate-y-1/2 rounded bg-purplesoft/70" style={{ width: `${now}%` }} />}
        {now !== null && now > 0 && now < 100 && (
          <div className="absolute bottom-0 top-0 w-px -translate-x-1/2 bg-white/70" style={{ left: `${now}%` }} aria-hidden="true">
            <span className="absolute -top-4 left-1/2 -translate-x-1/2 whitespace-nowrap text-[10px] font-semibold text-white/80">Now</span>
          </div>
        )}
        {items.map((q) => (
          <Link key={q.id} href={`/applications?item=${q.id}`} title={`${time(q.planned_for)} ${q.job.title}, ${q.job.company}`}
            aria-label={`${time(q.planned_for)} ${q.job.title} at ${q.job.company}: ${q.status.replace("_", " ")}`}
            className={clsx("absolute top-1/2 h-3 w-3 -translate-x-1/2 -translate-y-1/2 rounded-full transition-transform hover:scale-150",
              STYLE[q.status] ?? "bg-white/40")}
            style={{ left: `${pos(q.planned_for)}%` }} />
        ))}
      </div>
      <div className="flex justify-between text-[11px] font-medium text-white/45">
        {hours.map((h) => <span key={h}>{h === 12 ? "12pm" : h > 12 ? `${h - 12}pm` : `${h}am`}</span>)}
      </div>
    </div>
  );
}
