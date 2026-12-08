"use client";
import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import toast from "react-hot-toast";
import clsx from "clsx";
import { Check, RefreshCw, X } from "lucide-react";
import { api } from "@/lib/api";

export type SearchStatus = {
  running: boolean; phase?: string; stage: string; started_at: string | null; finished_at?: string | null;
  source?: string; query?: string; source_index?: number; source_total?: number;
  counts: { found: number; new: number; filtered: number; to_score: number };
  sources: { name: string; new: number; error: boolean }[];
  phases: { key: string; label: string }[];
  last: null | { found: number; new: number; filtered: number; to_score: number; errors: string[]; score?: any };
};

// One shared view of the search: starts it, polls fast while it runs, and refreshes every list
// when it moves on, so new jobs appear as they're found.
export function useSearch() {
  const qc = useQueryClient();
  const q = useQuery({ queryKey: ["search"], queryFn: () => api.get<SearchStatus>("/search/status"),
    refetchInterval: (query) => (query.state.data?.running ? 1500 : 20_000) });
  const phase = useRef<string | undefined>(undefined);
  useEffect(() => {
    const p = q.data?.running ? q.data.phase : "done";
    if (phase.current && phase.current !== p) {
      for (const k of ["jobs", "today", "dashboard", "queue", "packs", "pipeline", "checklist"]) qc.invalidateQueries({ queryKey: [k] });
    }
    phase.current = p;
  }, [q.data?.phase, q.data?.running, qc]);
  const start = useMutation({
    mutationFn: () => api.post<{ started: boolean; status: SearchStatus }>("/search"),
    onSuccess: (r) => { qc.setQueryData(["search"], r.status); try { sessionStorage.removeItem("lp-search-dismissed"); } catch { /* */ } },
    onError: (e: Error) => toast.error(e.message),
  });
  return { status: q.data, start, running: !!q.data?.running || start.isPending };
}

export function FindJobsButton({ label = "Find new jobs", className = "btn-primary" }: { label?: string; className?: string }) {
  const { start, running } = useSearch();
  return (
    <button className={className} onClick={() => start.mutate()} disabled={running} aria-live="polite">
      <RefreshCw size={14} className={running ? "animate-spin motion-reduce:animate-none" : ""} aria-hidden="true" />
      {running ? "Searching..." : label}
    </button>
  );
}

function elapsed(from: string | null) {
  if (!from) return "";
  const s = Math.max(0, Math.round((Date.now() - new Date(from + (from.endsWith("Z") ? "" : "Z")).getTime()) / 1000));
  return s < 60 ? `${s}s` : `${Math.floor(s / 60)}m ${s % 60}s`;
}

// The live panel: which step it's on, which site it's reading, and what it has found so far.
// After it finishes it stays as a short summary until you close it.
export function SearchProgress({ className }: { className?: string }) {
  const { status: s } = useSearch();
  const [, tick] = useState(0);
  const [dismissed, setDismissed] = useState<string | null>(null);
  useEffect(() => {
    if (!s?.running) return;
    const t = setInterval(() => tick((n) => n + 1), 1000);
    return () => clearInterval(t);
  }, [s?.running]);
  useEffect(() => { try { setDismissed(sessionStorage.getItem("lp-search-dismissed")); } catch { /* */ } }, []);
  if (!s) return null;
  const recent = s.finished_at && Date.now() - new Date(s.finished_at + (s.finished_at.endsWith("Z") ? "" : "Z")).getTime() < 30 * 60_000;
  if (!s.running && (!recent || !s.last || dismissed === s.finished_at)) return null;

  if (!s.running && s.last) {
    const l = s.last;
    return (
      <section className={clsx("panel mb-6 p-5", className)} aria-live="polite">
        <div className="flex flex-wrap items-start gap-3">
          <span className="mt-0.5 flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-blue text-white"><Check size={14} strokeWidth={3} aria-hidden="true" /></span>
          <div className="min-w-0 flex-1">
            <h2 className="h2">Search finished</h2>
            <p className="mt-1 text-sm text-muted">
              Looked at {l.found} ads. {l.new} were new, {l.to_score} passed your rules and {l.filtered} were left out.
            </p>
            {l.errors?.length > 0 && (
              <ul className="mt-2 space-y-1 text-[13px] text-orangeink">{l.errors.slice(0, 4).map((e) => <li key={e}>{e}</li>)}</ul>
            )}
            <div className="mt-3 flex flex-wrap gap-2">
              <Link href="/jobs" className="btn-primary">See the jobs</Link>
              <Link href="/jobs?tab=filtered" className="btn-quiet">Why some were left out</Link>
            </div>
          </div>
          <button className="btn-ghost min-h-0 p-1" aria-label="Close the search summary"
            onClick={() => { setDismissed(s.finished_at ?? ""); try { sessionStorage.setItem("lp-search-dismissed", s.finished_at ?? ""); } catch { /* */ } }}><X size={16} /></button>
        </div>
      </section>
    );
  }

  const idx = Math.max(0, s.phases.findIndex((p) => p.key === s.phase));
  const pct = s.phase === "sources" && s.source_total ? Math.round(((s.source_index ?? 0) - 1 + 0.5) / s.source_total * 100) : null;
  return (
    <section className={clsx("panel mb-6 p-5", className)} aria-live="polite" aria-busy="true">
      <div className="flex flex-wrap items-center gap-3">
        <RefreshCw size={16} className="animate-spin text-blue motion-reduce:animate-none" aria-hidden="true" />
        <h2 className="h2 flex-1">Searching for jobs</h2>
        <span className="font-mono text-xs text-muted">{elapsed(s.started_at)}</span>
      </div>

      <ol className="mt-4 grid gap-2 sm:grid-cols-5">
        {s.phases.map((p, i) => (
          <li key={p.key} className="flex flex-col gap-1.5">
            <span className={clsx("h-1.5 rounded-full", i < idx ? "bg-blue" : i === idx ? "overflow-hidden bg-tintline" : "bg-line")}>
              {i === idx && <span className="block h-full w-1/3 animate-[slide_1.2s_linear_infinite] rounded-full bg-blue motion-reduce:animate-none" />}
            </span>
            <span className={clsx("flex items-center gap-1 text-xs", i === idx ? "font-medium text-fg" : i < idx ? "text-fg" : "text-muted")}>
              {i < idx && <Check size={12} className="text-blue" aria-hidden="true" />}{p.label}</span>
          </li>
        ))}
      </ol>

      <div className="mt-4 rounded-md bg-raised px-4 py-3 text-sm">
        {s.phase === "sources" ? (
          <>
            <div className="flex flex-wrap items-baseline justify-between gap-2">
              <span>Reading <b className="font-medium">{s.source || "your sources"}</b>{s.query ? <span className="text-muted"> for &ldquo;{s.query}&rdquo;</span> : null}</span>
              {s.source_total ? <span className="text-xs text-muted">site {s.source_index} of {s.source_total}</span> : null}
            </div>
            {pct !== null && <div className="mt-2 h-1 rounded-full bg-line"><div className="h-1 rounded-full bg-blue transition-[width] duration-500" style={{ width: `${pct}%` }} /></div>}
          </>
        ) : <span>{s.stage}...</span>}
      </div>

      <dl className="mt-4 grid grid-cols-2 gap-3 sm:grid-cols-4">
        {([["Ads looked at", s.counts.found], ["New", s.counts.new], ["Left out by your rules", s.counts.filtered], ["Worth a closer look", s.counts.to_score]] as const).map(([k, v]) => (
          <div key={k}><dt className="text-xs text-muted">{k}</dt><dd className="font-display text-[22px] font-medium tabular-nums">{v}</dd></div>
        ))}
      </dl>

      {s.sources.length > 0 && (
        <ul className="mt-4 flex flex-wrap gap-1.5" aria-label="Sites searched so far">
          {s.sources.map((x, i) => (
            <li key={`${x.name}${i}`} className={clsx("chip", x.error ? "border-[#FAD3BD] bg-orangetint text-orangeink" : "border-line bg-surface text-muted")}>
              {x.name} {x.error ? "couldn't be read" : `+${x.new}`}</li>
          ))}
        </ul>
      )}
      <p className="mt-3 text-xs text-muted">You can leave this page. The search keeps going and new jobs show up as they're found.</p>
    </section>
  );
}

// Small, always-visible state in the sidebar: searching now, or what the last search found.
export function SearchBadge({ onPick }: { onPick?: () => void }) {
  const { status: s } = useSearch();
  if (!s) return null;
  if (s.running) {
    const label = s.phases.find((p) => p.key === s.phase)?.label ?? "Searching";
    return (
      <Link href="/jobs" onClick={onPick} className="flex items-center gap-2.5 rounded-md border border-white/10 px-3 py-2.5 text-[13px] text-white hover:border-white/25" aria-live="polite">
        <RefreshCw size={14} className="shrink-0 animate-spin text-bluesoft motion-reduce:animate-none" aria-hidden="true" />
        <span className="min-w-0 flex-1"><span className="block font-medium">Searching</span>
          <span className="block truncate text-xs text-white/60">{s.phase === "sources" && s.source ? `${s.source} (${s.source_index} of ${s.source_total})` : label}</span></span>
        <span className="font-mono text-xs text-white/70">{s.counts.new}</span>
      </Link>
    );
  }
  const recent = s.finished_at && Date.now() - new Date(s.finished_at + (s.finished_at.endsWith("Z") ? "" : "Z")).getTime() < 30 * 60_000;
  if (!recent || !s.last) return null;
  return (
    <Link href="/jobs" onClick={onPick} className="flex items-center gap-2.5 rounded-md border border-white/10 px-3 py-2.5 text-[13px] text-white hover:border-white/25">
      <Check size={14} className="shrink-0 text-bluesoft" aria-hidden="true" />
      <span className="flex-1">Search done: {s.last.new} new</span>
    </Link>
  );
}
