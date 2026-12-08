"use client";
import { useLayoutEffect, useRef, useState } from "react";
import clsx from "clsx";
import type { ReactNode } from "react";

type Tone = "blue" | "dark" | "soft" | "idle" | "bad" | "orange";
const TONE: Record<Tone, string> = {
  blue: "border-blue bg-blue text-white",
  dark: "border-ink bg-ink text-white",
  soft: "border-tintline bg-tint text-bluedark",
  idle: "border-line bg-raised text-muted",
  orange: "border-[#FAD3BD] bg-orangetint text-orangeink",
  bad: "border-[#F3C9D1] bg-[#FDF0F2] text-bad",
};

const STATUS: Record<string, { label: string; tone: Tone }> = {
  planned: { label: "Scheduled", tone: "soft" },
  running: { label: "Applying now", tone: "blue" },
  applied: { label: "Applied", tone: "blue" },
  filled_dry_run: { label: "Filled, not sent (test)", tone: "idle" },
  needs_you: { label: "Waiting for you", tone: "orange" },
  failed: { label: "Didn't go through", tone: "bad" },
  skipped: { label: "Skipped", tone: "idle" },
  cancelled: { label: "Returned to pool", tone: "idle" },
  ready: { label: "Ready", tone: "blue" },
  drafting: { label: "Preparing", tone: "soft" },
  dismissed: { label: "Dismissed", tone: "idle" },
  draft: { label: "Needs approval", tone: "dark" },
  approved: { label: "Sending", tone: "soft" },
  sending: { label: "Sending", tone: "soft" },
  sent: { label: "Sent", tone: "blue" },
  posted: { label: "Posted", tone: "blue" },
  pending: { label: "To confirm", tone: "dark" },
  accepted: { label: "Updated", tone: "blue" },
  info: { label: "Info", tone: "idle" },
};

export function Status({ status }: { status: string }) {
  const s = STATUS[status] ?? { label: status.replace(/_/g, " "), tone: "idle" as const };
  return <span className={clsx("chip", TONE[s.tone])}>{s.label}</span>;
}

export function Chip({ tone = "idle", children }: { tone?: Tone | "go" | "wait" | "runway" | "hold"; children: ReactNode }) {
  const map: Record<string, Tone> = { go: "blue", wait: "soft", runway: "soft", hold: "dark" };
  return <span className={clsx("chip", TONE[(map[tone] ?? tone) as Tone])}>{children}</span>;
}

export function Toggle({ on, onChange, label, disabled }: { on: boolean; onChange: (v: boolean) => void; label: string; disabled?: boolean }) {
  return (
    <button type="button" role="switch" aria-checked={on} aria-label={label} disabled={disabled} onClick={() => onChange(!on)}
      className={clsx("relative h-6 w-11 shrink-0 rounded-full transition-colors disabled:opacity-50", on ? "bg-blue" : "bg-[#CFCFCF]")}>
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
      on ? "border-tintline bg-tint text-bluedark" : "border-line bg-raised text-muted")}>
      {name} {on ? "on" : "off"}
      <Toggle on={on} onChange={onChange} label={`${name} on or off`} />
    </label>
  );
}

export function Stat({ label, value, note, dark }: { label: string; value: ReactNode; note?: ReactNode; dark?: boolean }) {
  return (
    <div className={clsx("min-w-0 rounded-lg border px-5 py-4", dark ? "border-ink bg-ink text-white" : "border-line bg-surface shadow-card")}>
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
    <div className="flex min-w-0 flex-col items-start gap-3 rounded-lg border border-dashed border-[#CFCFCF] px-5 py-6 text-sm text-muted">
      <div>{children}</div>
      {action}
    </div>
  );
}

// Tabs: one ink pill slides to the chosen tab (transform only, 240ms), its label in white.
export function Tabs<T extends string>({ value, onChange, tabs }: {
  value: T; onChange: (v: T) => void; tabs: { value: T; label: string; count?: number }[];
}) {
  const wrap = useRef<HTMLDivElement>(null);
  const [pill, setPill] = useState<{ x: number; w: number } | null>(null);
  useLayoutEffect(() => {
    const el = wrap.current?.querySelector<HTMLButtonElement>('[aria-selected="true"]');
    if (el) setPill({ x: el.offsetLeft, w: el.offsetWidth });
  }, [value, tabs.length, tabs.map((t) => t.count).join(",")]);
  return (
    <div ref={wrap} className="relative mb-5 flex gap-1 overflow-x-auto rounded-md bg-raised p-1 [scrollbar-width:none] sm:inline-flex" role="tablist">
      {pill && <span aria-hidden="true" className="absolute left-0 top-1 bottom-1 rounded-sm bg-ink transition-transform duration-[240ms] ease-ui motion-reduce:transition-none"
        style={{ width: pill.w, transform: `translateX(${pill.x}px)` }} />}
      {tabs.map((t) => {
        const on = value === t.value;
        return (
          <button key={t.value} role="tab" aria-selected={on} onClick={() => onChange(t.value)}
            className={clsx("relative z-10 flex min-h-[36px] items-center gap-2 whitespace-nowrap rounded-sm px-3.5 text-sm transition-colors duration-150",
              on ? "font-medium text-white" : "text-muted hover:text-fg")}>
            {t.label}
            {t.count !== undefined && t.count > 0 && <span className={clsx("rounded-full px-1.5 text-[11px] font-semibold",
              on ? "bg-white/20 text-white" : "bg-orange text-ink")}>{t.count}</span>}
          </button>
        );
      })}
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
      <span className={clsx("block h-2 rounded-full", className ?? "bg-blue")} style={{ width: `${max ? Math.max(2, (value / max) * 100) : 0}%` }} />
    </span>
  );
}
