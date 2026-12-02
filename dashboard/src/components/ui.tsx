"use client";
import clsx from "clsx";
import type { ReactNode } from "react";

const STATUS: Record<string, { label: string; tone: "go" | "hold" | "wait" | "idle" | "runway" }> = {
  planned: { label: "Scheduled", tone: "wait" },
  running: { label: "Applying now", tone: "runway" },
  applied: { label: "Applied", tone: "go" },
  filled_dry_run: { label: "Filled, not sent (test)", tone: "idle" },
  needs_you: { label: "Waiting for you", tone: "hold" },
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
  go: "border-[#BFD9C8] bg-[#EAF4EE] text-ok",
  hold: "border-[#E2C9C9] bg-[#F6ECEC] text-cocoaink",
  wait: "border-[#C9DCEC] bg-[#EAF2F9] text-skyink",
  idle: "border-line bg-raised text-muted",
  runway: "border-[#D9CFE6] bg-[#F1EDF6] text-plum",
};

export function Status({ status }: { status: string }) {
  const s = STATUS[status] ?? { label: status.replace(/_/g, " "), tone: "idle" as const };
  return <span className={clsx("chip", TONE[s.tone])}>{s.label}</span>;
}

export function Chip({ tone = "idle", children }: { tone?: keyof typeof TONE; children: ReactNode }) {
  return <span className={clsx("chip", TONE[tone])}>{children}</span>;
}

// AutoApplier-style page header: title with an optional chip, one line of description,
// actions underneath, and an optional summary card on the right.
export function PageHead({ title, chip, children, action, aside }: {
  title: string; chip?: ReactNode; children?: ReactNode; action?: ReactNode; aside?: ReactNode;
}) {
  return (
    <div className="mb-8 flex flex-wrap items-start justify-between gap-6">
      <div className="min-w-0 max-w-2xl flex-1 basis-[440px]">
        <div className="flex flex-wrap items-center gap-3">
          <h1 className="h1">{title}</h1>
          {chip}
        </div>
        {children && <p className="mt-2 text-[15px] leading-relaxed text-muted">{children}</p>}
        {action && <div className="mt-5 flex flex-wrap items-center gap-2.5">{action}</div>}
      </div>
      {aside}
    </div>
  );
}

export function Stat({ label, value, note }: { label: string; value: ReactNode; note?: ReactNode }) {
  return (
    <div className="panel min-w-[210px] px-5 py-4">
      <p className="text-xs font-medium text-muted">{label}</p>
      <p className="mt-1 font-display text-[32px] font-semibold leading-none tracking-tight">{value}</p>
      {note && <p className="mt-2 text-xs text-muted">{note}</p>}
    </div>
  );
}

export function Section({ title, note, action, children, className }: {
  title: string; note?: ReactNode; action?: ReactNode; children: ReactNode; className?: string;
}) {
  return (
    <section className={clsx("mt-8", className)}>
      <div className="band mb-3">
        <div className="min-w-0">
          <h2 className="text-[15px] font-semibold">{title}</h2>
          {note && <p className="mt-0.5 text-[13px] text-muted">{note}</p>}
        </div>
        {action}
      </div>
      {children}
    </section>
  );
}

export function Empty({ children, action }: { children: ReactNode; action?: ReactNode }) {
  return (
    <div className="panel flex flex-col items-start gap-3 px-5 py-6 text-sm text-muted">
      <div>{children}</div>
      {action}
    </div>
  );
}

export function Tabs<T extends string>({ value, onChange, tabs }: {
  value: T; onChange: (v: T) => void; tabs: { value: T; label: string; count?: number }[];
}) {
  return (
    <div className="mb-5 flex overflow-x-auto rounded-xl border border-line bg-raised p-1 shadow-card" role="tablist">
      {tabs.map((t) => (
        <button key={t.value} role="tab" aria-selected={value === t.value} onClick={() => onChange(t.value)}
          className={clsx("min-w-fit flex-1 whitespace-nowrap rounded-lg px-4 py-2 text-sm transition-colors",
            value === t.value ? "bg-surface font-medium text-fg shadow-card" : "text-muted hover:text-fg")}>
          {t.label}
          {t.count !== undefined && <span className="ml-1">({t.count})</span>}
        </button>
      ))}
    </div>
  );
}

export function Field({ label, hint, children }: { label: string; hint?: string; children: ReactNode }) {
  return (
    <label className="block">
      <span className="text-sm font-medium">{label}</span>
      {hint && <span className="mt-0.5 block text-xs text-muted">{hint}</span>}
      <span className="mt-1.5 block">{children}</span>
    </label>
  );
}

export function Loading() {
  return <div className="py-10 text-sm text-muted">Loading...</div>;
}
