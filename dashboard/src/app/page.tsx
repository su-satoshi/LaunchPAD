"use client";
import Link from "next/link";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import toast from "react-hot-toast";
import { RefreshCw, Search } from "lucide-react";
import { useRouter } from "next/navigation";
import { useState } from "react";
import LaunchWindow from "@/components/LaunchWindow";
import { Empty, Loading } from "@/components/ui";
import { api, type Today } from "@/lib/api";
import { day, pay, time } from "@/lib/format";

const FIT_TONE: Record<string, string> = { strong: "border-ok text-ok", good: "border-sky text-sky", moderate: "border-solar text-solar", weak: "border-muted text-muted" };

export default function TodayPage() {
  const qc = useQueryClient();
  const router = useRouter();
  const [q, setQ] = useState("");
  const { data, isLoading } = useQuery({
    queryKey: ["today"], queryFn: () => api.get<Today>("/today"),
    refetchInterval: (s) => ((s.state.data as Today | undefined)?.search.running ? 4000 : 30_000),
  });
  const search = useMutation({
    mutationFn: () => api.post<{ started: boolean }>("/search"),
    onSuccess: (r) => { toast(r.started ? "Searching now" : "A search is already running"); qc.invalidateQueries({ queryKey: ["today"] }); },
    onError: (e: Error) => toast.error(e.message),
  });
  if (isLoading || !data) return <Loading />;

  const inFlight = data.queue.length;
  const next = data.queue.find((x) => x.status === "planned" && new Date(x.planned_for).getTime() > Date.now());
  const sub = [
    data.needs_you.length ? `${data.needs_you.length} need${data.needs_you.length === 1 ? "s" : ""} you` : "Nothing needs you",
    data.packs_ready.length ? `${data.packs_ready.length} IT pack${data.packs_ready.length === 1 ? " is" : "s are"} ready to review` : null,
    next ? `Next one leaves at ${time(next.planned_for)}` : null,
  ].filter(Boolean).join(". ") + ".";
  const today = new Date().toLocaleDateString("en-AU", { weekday: "long", day: "numeric", month: "long" });

  return (
    <div className="flex flex-col gap-6">
      {!data.profile_ready && (
        <div className="flex flex-wrap items-center justify-between gap-4 rounded-[18px] border border-solar/40 bg-solar/10 px-5 py-4">
          <p className="text-[15px]">Set up your profile first. LaunchPAD writes every application from it.</p>
          <Link href="/start" className="btn-primary">Get started</Link>
        </div>
      )}

      <div className="flex flex-wrap items-end justify-between gap-5">
        <div>
          <p className="text-[13px] font-medium text-muted">{today}</p>
          <h1 className="h1 mt-1.5">{inFlight ? `${inFlight} application${inFlight === 1 ? "" : "s"} in flight today` : "A quiet day so far"}</h1>
          <p className="mt-2 text-[15px] text-muted">{sub}</p>
        </div>
        <div className="flex flex-wrap items-center gap-2.5">
          <form onSubmit={(e) => { e.preventDefault(); router.push(`/jobs?q=${encodeURIComponent(q)}`); }}
            className="flex items-center gap-2 rounded-full border border-line bg-surface px-3.5 py-2 text-muted focus-within:border-solar">
            <Search size={16} aria-hidden="true" />
            <input aria-label="Search jobs or companies" placeholder="Search jobs or companies" value={q} onChange={(e) => setQ(e.target.value)}
              className="w-44 bg-transparent text-sm text-fg outline-none placeholder:text-muted/70" />
          </form>
          <button className="btn-primary" onClick={() => search.mutate()} disabled={data.search.running || search.isPending}>
            <RefreshCw size={15} className={data.search.running ? "animate-spin" : ""} aria-hidden="true" />
            {data.search.running ? "Searching…" : "Run a search"}
          </button>
        </div>
      </div>
      {data.search.running && data.search.stage && <p className="-mt-3 text-sm text-sky">Searching {data.search.stage}</p>}

      <LaunchWindow items={data.queue} target={data.target} />

      <div className="grid gap-5 lg:grid-cols-2">
        <section className="panel p-6">
          <div className="flex items-baseline justify-between"><h2 className="h2">Needs you</h2>
            {data.needs_you.length > 0 && <Link className="text-sm text-muted hover:text-fg" href="/applications?tab=needs">See all {data.needs_you.length}</Link>}</div>
          {data.needs_you.length === 0 ? <p className="mt-4 text-sm text-muted">Nothing is waiting for you.</p> : (
            <ul className="mt-3">
              {data.needs_you.slice(0, 4).map((x) => (
                <li key={x.id} className="flex items-center gap-3.5 border-t border-line py-3.5">
                  <span className="h-2 w-2 shrink-0 rounded-full bg-solar" aria-hidden="true" />
                  <div className="min-w-0 flex-1">
                    <p className="truncate font-semibold">{x.job.title}</p>
                    <p className="truncate text-[13px] text-muted">{x.job.company}: {x.mode === "assisted" ? `${x.job.source || "site"} form, prefilled and waiting` : x.message}</p>
                  </div>
                  <Link href={`/applications?tab=needs&item=${x.id}`} className="btn-quiet shrink-0">{x.unanswered.length ? "Answer" : "Open"}</Link>
                </li>
              ))}
            </ul>
          )}
        </section>

        <section className="panel p-6">
          <div className="flex items-baseline justify-between"><h2 className="h2">IT packs ready</h2>
            <Link className="text-sm text-muted hover:text-fg" href="/coach">All packs</Link></div>
          {data.packs_ready.length === 0 ? <p className="mt-4 text-sm text-muted">The Coach prepares packs each morning from the best new IT roles.</p> : (
            <ul className="mt-3">
              {data.packs_ready.slice(0, 4).map((p) => (
                <li key={p.id} className="flex items-center gap-3.5 border-t border-line py-3.5">
                  <div className="min-w-0 flex-1">
                    <p className="truncate font-semibold">{p.job.title}</p>
                    <p className="truncate text-[13px] text-muted">{[p.job.company, pay(p.job)].filter(Boolean).join(", ")}</p>
                  </div>
                  {p.verdict && <span className={`shrink-0 rounded-full border px-2.5 py-0.5 text-xs font-semibold ${FIT_TONE[p.verdict] ?? FIT_TONE.weak}`}>{p.verdict[0].toUpperCase() + p.verdict.slice(1)} fit</span>}
                  <Link href={`/coach/${p.id}`} className="btn-quiet shrink-0">Review</Link>
                </li>
              ))}
            </ul>
          )}
        </section>
      </div>

      <div className="grid gap-5 md:grid-cols-3">
        <section className="panel flex flex-col gap-2.5 p-6">
          <h2 className="font-display text-base font-bold">Inbox</h2>
          {data.inbox_pending ? <>
            <p className="text-sm leading-relaxed text-muted">{data.inbox_pending} email{data.inbox_pending === 1 ? "" : "s"} could update your applications.</p>
            <Link href="/inbox" className="btn-primary self-start">Review updates</Link></> :
            <p className="text-sm text-muted">No job emails to review.</p>}
          {data.drafts_waiting > 0 && <Link href="/outreach" className="text-sm font-semibold text-sky">{data.drafts_waiting} outreach draft{data.drafts_waiting === 1 ? "" : "s"} to approve</Link>}
        </section>
        <section className="panel flex flex-col gap-2.5 p-6">
          <h2 className="font-display text-base font-bold">This week</h2>
          <div className="flex gap-7">
            <div><p className="font-display text-[28px] font-bold">{data.applied_week}</p><p className="text-xs text-muted">applied</p></div>
            <div><p className="font-display text-[28px] font-bold">{data.interviews_week}</p><p className="text-xs text-muted">interviews</p></div>
            <div><p className={`font-display text-[28px] font-bold ${data.interviews_week ? "text-ok" : ""}`}>{data.applied_week ? `${((data.interviews_week / data.applied_week) * 100).toFixed(1)}%` : "-"}</p><p className="text-xs text-muted">interview rate</p></div>
          </div>
        </section>
        <section className="panel flex flex-col gap-2.5 p-6">
          <h2 className="font-display text-base font-bold">Coming up</h2>
          {data.reminders.length === 0 ? <p className="text-sm text-muted">Nothing in the next two days.</p> : data.reminders.slice(0, 2).map((r) => (
            <p key={r.id} className="text-sm leading-relaxed text-muted"><span className="font-semibold text-fg">{day(r.due_at)} {time(r.due_at)}</span> {r.note}</p>
          ))}
        </section>
      </div>
      {data.needs_you.length === 0 && data.packs_ready.length === 0 && data.queue.length === 0 && (
        <Empty action={<button className="btn-primary" onClick={() => search.mutate()}>Run a search</button>}>
          Nothing has run yet today. A search finds roles, filters them by your rules, and fills the launch window.
        </Empty>
      )}
    </div>
  );
}
