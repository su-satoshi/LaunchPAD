"use client";
import clsx from "clsx";
import type { QueueItem } from "@/lib/api";
import { time } from "@/lib/format";

// Today's Runner applications as a departures board: one row per planned application.
const REMARK: Record<string, { text: string; cls: string }> = {
  planned: { text: "Scheduled", cls: "text-white/70" },
  running: { text: "Boarding", cls: "text-runway" },
  applied: { text: "Departed", cls: "text-[#56d19a]" },
  filled_dry_run: { text: "Practice run", cls: "text-white/60" },
  needs_you: { text: "Needs you", cls: "text-[#ff9b6b]" },
  failed: { text: "Delayed", cls: "text-[#ff9b6b]" },
  skipped: { text: "Cancelled", cls: "text-white/40" },
  cancelled: { text: "Rescheduled", cls: "text-white/40" },
};

export default function Board({ items, target }: { items: QueueItem[]; target: number }) {
  const now = Date.now();
  const nextId = items.find((q) => q.status === "planned" && new Date(q.planned_for).getTime() >= now)?.id;
  return (
    <div className="board overflow-hidden rounded-2xl text-white shadow-[0_24px_48px_-24px_rgba(16,26,48,0.45)]">
      <div className="flex items-center justify-between px-5 pb-3 pt-4 sm:px-6">
        <div className="flap text-[22px] font-semibold text-runway">Departures</div>
        <div className="flap text-[15px] text-white/60">{items.length} of {target} planned today</div>
      </div>
      <div className="flap grid grid-cols-[60px_1fr_96px] gap-x-3 border-y border-white/10 px-5 py-2 text-[13px] text-white/45 sm:grid-cols-[72px_1.2fr_1fr_140px] sm:px-6">
        <span>Time</span><span>Role</span><span className="hidden sm:block">Company</span><span>Remarks</span>
      </div>
      {items.length === 0 ? (
        <div className="px-6 py-10 text-[15px] text-white/60">
          Nothing scheduled yet. Applications appear here once a search finds roles that pass your rules.
        </div>
      ) : (
        <ol className="max-h-[440px] overflow-y-auto">
          {items.map((q, i) => {
            const r = REMARK[q.status] ?? { text: q.status, cls: "text-white/60" };
            return (
              <li key={q.id}
                className={clsx("flip-in grid grid-cols-[60px_1fr_96px] items-center gap-x-3 px-5 py-2.5 sm:grid-cols-[72px_1.2fr_1fr_140px] sm:px-6",
                  q.id === nextId && "bg-white/[0.04]")}
                style={{ animationDelay: `${Math.min(i, 12) * 45}ms` }}>
                <span className="flap flap-cell rounded px-1.5 py-0.5 text-center text-[20px] font-semibold text-runway">
                  {time(q.planned_for)}
                </span>
                <span className="flap truncate text-[19px] font-medium">{q.job.title}</span>
                <span className="flap hidden truncate text-[19px] text-white/75 sm:block">{q.job.company}</span>
                <span className={clsx("flap text-[17px] font-medium", r.cls)}>
                  {q.id === nextId ? "Next" : r.text}
                </span>
              </li>
            );
          })}
        </ol>
      )}
    </div>
  );
}
