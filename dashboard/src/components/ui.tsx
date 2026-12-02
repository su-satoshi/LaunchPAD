"use client";
import clsx from "clsx";
import type { ReactNode } from "react";

const STATUS: Record<string, { label: string; tone: "go" | "hold" | "wait" | "idle" | "runway" }> = {
  planned: { label: "Scheduled", tone: "wait" },
  running: { label: "Applying now", tone: "runway" },
  applied: { label: "Applied", tone: "go" },
  filled_dry_run: { label: "Filled (practice)", tone: "idle" },
  needs_you: { label: "Needs you", tone: "hold" },
  failed: { label: "Didn't go through", tone: "hold" },
  skipped: { label: "Skipped", tone: "idle" },
  cancelled: { label: "Returned to pool", tone: "idle" },
  ready: { label: "Ready", tone: "go" },
  drafting: { label: "Preparing", tone: "runway" },
  dismissed: { label: "Dismissed", tone: "idle" },
  draft: { label: "Draft", tone: "wait" },
  approved: { label: "Sending", tone: "runway" },
  sending: { label: "Sending", tone: "runway" },
  sent: { label: "Sent", tone: "go" },
  posted: { label: "Posted", tone: "go" },
  pending: { label: "Suggestion", tone: "wait" },
  accepted: { label: "Updated", tone: "go" },
  info: { label: "Info", tone: "idle" },
};

const TONE = {
  go: "bg-go",
  hold: "bg-hold",
  wait: "bg-slate/50",
  idle: "bg-line",
  runway: "bg-runway",
};

export function Status({ status }: { status: string }) {
  const s = STATUS[status] ?? { label: status.replace(/_/g, " "), tone: "idle" as const };
  return (
    <span className="inline-flex items-center gap-1.5 whitespace-nowrap text-sm text-slate">
      <span className={clsx("h-2 w-2 rounded-full", TONE[s.tone])} />
      {s.label}
    </span>
  );
}

export function PageHead({ title, children, action }: { title: string; children?: ReactNode; action?: ReactNode }) {
  return (
    <div className="mb-8 flex flex-wrap items-end justify-between gap-4">
      <div className="max-w-2xl">
        <h1 className="h1">{title}</h1>
        {children && <p className="mt-2 text-[15px] leading-relaxed text-slate">{children}</p>}
      </div>
      {action}
    </div>
  );
}

export function Section({ title, note, action, children, className }: {
  title: string; note?: ReactNode; action?: ReactNode; children: ReactNode; className?: string;
}) {
  return (
    <section className={clsx("mt-10", className)}>
      <div className="mb-3 flex items-baseline justify-between gap-4">
        <div>
          <h2 className="h2">{title}</h2>
          {note && <p className="mt-0.5 text-sm text-slate">{note}</p>}
        </div>
        {action}
      </div>
      {children}
    </section>
  );
}

export function Empty({ children, action }: { children: ReactNode; action?: ReactNode }) {
  return (
    <div className="panel flex flex-col items-start gap-3 px-5 py-6 text-sm text-slate">
      <div>{children}</div>
      {action}
    </div>
  );
}

export function Tabs<T extends string>({ value, onChange, tabs }: {
  value: T; onChange: (v: T) => void; tabs: { value: T; label: string; count?: number }[];
}) {
  return (
    <div className="mb-5 flex flex-wrap gap-1 border-b border-line" role="tablist">
      {tabs.map((t) => (
        <button key={t.value} role="tab" aria-selected={value === t.value} onClick={() => onChange(t.value)}
          className={clsx("-mb-px border-b-2 px-3 pb-2.5 pt-1 text-sm transition-colors",
            value === t.value ? "border-ink font-medium text-ink" : "border-transparent text-slate hover:text-ink")}>
          {t.label}
          {t.count !== undefined && <span className="ml-1.5 text-slate">{t.count}</span>}
        </button>
      ))}
    </div>
  );
}

export function Field({ label, hint, children }: { label: string; hint?: string; children: ReactNode }) {
  return (
    <label className="block">
      <span className="text-sm font-medium">{label}</span>
      {hint && <span className="mt-0.5 block text-xs text-slate">{hint}</span>}
      <span className="mt-1.5 block">{children}</span>
    </label>
  );
}

export function Loading() {
  return <div className="py-10 text-sm text-slate">Loading…</div>;
}
