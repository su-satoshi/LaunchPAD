"use client";
import clsx from "clsx";
import type { ReactNode } from "react";

type Tone = "purple" | "dark" | "soft" | "idle" | "bad";
const TONE: Record<Tone, string> = {
  purple: "border-purple bg-purple text-white",
  dark: "border-ink bg-ink text-white",
  soft: "border-tintline bg-tint text-purpledark",
  idle: "border-line bg-raised text-muted",
  bad: "border-[#F3C9D1] bg-[#FDF0F2] text-bad",
};

const STATUS: Record<string, { label: string; tone: Tone }> = {
  planned: { label: "Scheduled", tone: "soft" },
  running: { label: "Applying now", tone: "purple" },
  applied: { label: "Applied", tone: "purple" },
  filled_dry_run: { label: "Filled, not sent (test)", tone: "idle" },
  needs_you: { label: "Waiting for you", tone: "dark" },
  failed: { label: "Didn't go through", tone: "bad" },
  skipped: { label: "Skipped", tone: "idle" },
  cancelled: { label: "Returned to pool", tone: "idle" },
  ready: { label: "Ready", tone: "purple" },
  drafting: { label: "Preparing", tone: "soft" },
  dismissed: { label: "Dismissed", tone: "idle" },
  draft: { label: "Needs approval", tone: "dark" },
  approved: { label: "Sending", tone: "soft" },
  sending: { label: "Sending", tone: "soft" },
  sent: { label: "Sent", tone: "purple" },
  posted: { label: "Posted", tone: "purple" },
  pending: { label: "To confirm", tone: "dark" },
  accepted: { label: "Updated", tone: "purple" },
  info: { label: "Info", tone: "idle" },
};

export function Status({ status }: { status: string }) {
  const s = STATUS[status] ?? { label: status.replace(/_/g, " "), tone: "idle" as const };
  return <span className={clsx("chip", TONE[s.tone])}>{s.label}</span>;
}

export function Chip({ tone = "idle", children }: { tone?: Tone | "go" | "wait" | "runway" | "hold"; children: ReactNode }) {
  const map: Record<string, Tone> = { go: "purple", wait: "soft", runway: "soft", hold: "dark" };
  return <span className={clsx("chip", TONE[(map[tone] ?? tone) as Tone])}>{children}</span>;
}

export function Toggle({ on, onChange, label, disabled }: { on: boolean; onChange: (v: boolean) => void; label: string; disabled?: boolean }) {
  return (
    <button type="button" role="switch" aria-checked={on} aria-label={label} disabled={disabled} onClick={() => onChange(!on)}
      className={clsx("relative h-6 w-11 shrink-0 rounded-full transition-colors disabled:opacity-50", on ? "bg-purple" : "bg-[#D6D4DE]")}>
      <span className={clsx("absolute top-1 h-4 w-4 rounded-full bg-white shadow transition-all", on ? "left-6" : "left-1")} />
    </button>
  );
}

// Page header: title, one line of description, actions on the right. `lane` puts the on/off switch beside the title.
export function PageHead({ title, chip, children, action, aside }: {
  title: string; chip?: ReactNode; children?: ReactNode; action?: ReactNode; aside?: ReactNode;
}) {
  return (
    <div className="mb-8 flex flex-wrap items-end justify-between gap-5">
      <div className="min-w-0 max-w-2xl flex-1 basis-[420px]">
        <div className="flex flex-wrap items-center gap-3">
          <h1 className="h1">{title}</h1>
          {chip}
        </div>
        {children && <p className="mt-2 text-[15px] leading-relaxed text-muted">{children}</p>}
      </div>
      {(action || aside) && <div className="flex flex-wrap items-center gap-2.5">{action}{aside}</div>}
    </div>
  );
}

export function LaneSwitch({ on, onChange, name }: { on: boolean; onChange: (v: boolean) => void; name: string }) {
  return (
    <label className={clsx("flex items-center gap-3 rounded-full border py-1.5 pl-4 pr-1.5 text-sm font-medium",
      on ? "border-tintline bg-tint text-purpledark" : "border-line bg-raised text-muted")}>
      {name} {on ? "on" : "off"}
      <Toggle on={on} onChange={onChange} label={`${name} on or off`} />
    </label>
  );
}

export function Stat({ label, value, note, dark }: { label: string; value: ReactNode; note?: ReactNode; dark?: boolean }) {
  return (
    <div className={clsx("min-w-0 rounded-2xl border px-5 py-4", dark ? "border-ink bg-ink text-white" : "border-line bg-surface shadow-card")}>
      <p className={clsx("text-[13px] font-medium", dark ? "text-white/60" : "text-muted")}>{label}</p>
      <p className="mt-1.5 font-display text-[30px] font-semibold leading-none tracking-tight">{value}</p>
      {note && <p className={clsx("mt-2 text-xs", dark ? "text-white/60" : "text-muted")}>{note}</p>}
    </div>
  );
}

export function Section({ title, note, action, children, className }: {
  title: string; note?: ReactNode; action?: ReactNode; children: ReactNode; className?: string;
}) {
  return (
    <section className={clsx("mt-9", className)}>
      <div className="mb-3 flex flex-wrap items-end justify-between gap-3">
        <div className="min-w-0">
          <h2 className="h2">{title}</h2>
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
    <div className="flex min-w-0 flex-col items-start gap-3 rounded-2xl border border-dashed border-[#D6D4DE] px-5 py-6 text-sm text-muted">
      <div>{children}</div>
      {action}
    </div>
  );
}

export function Tabs<T extends string>({ value, onChange, tabs }: {
  value: T; onChange: (v: T) => void; tabs: { value: T; label: string; count?: number }[];
}) {
  return (
    <div className="mb-5 flex gap-1 overflow-x-auto border-b border-line" role="tablist">
      {tabs.map((t) => (
        <button key={t.value} role="tab" aria-selected={value === t.value} onClick={() => onChange(t.value)}
          className={clsx("-mb-px flex items-center gap-2 whitespace-nowrap border-b-2 px-3 pb-2.5 pt-1 text-sm transition-colors",
            value === t.value ? "border-purple font-medium text-fg" : "border-transparent text-muted hover:text-fg")}>
          {t.label}
          {t.count !== undefined && t.count > 0 && <span className={clsx("rounded-full px-1.5 text-[11px] font-semibold",
            value === t.value ? "bg-purple text-white" : "bg-raised text-muted")}>{t.count}</span>}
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

// A simple bar for small numbers (no chart library)
export function Bar({ value, max, className }: { value: number; max: number; className?: string }) {
  return (
    <span className="block h-2 w-full rounded-full bg-raised">
      <span className={clsx("block h-2 rounded-full", className ?? "bg-purple")} style={{ width: `${max ? Math.max(2, (value / max) * 100) : 0}%` }} />
    </span>
  );
}
