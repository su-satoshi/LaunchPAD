"use client";
import Link from "next/link";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import toast from "react-hot-toast";
import { RefreshCw } from "lucide-react";
import Board from "@/components/Board";
import { Empty, Loading, Section, Status } from "@/components/ui";
import { api, type Today } from "@/lib/api";
import { day, pay, time } from "@/lib/format";

function greeting() {
  const h = new Date().getHours();
  return h < 12 ? "Good morning" : h < 18 ? "Good afternoon" : "Good evening";
}

export default function TodayPage() {
  const qc = useQueryClient();
  const { data, isLoading } = useQuery({
    queryKey: ["today"], queryFn: () => api.get<Today>("/today"),
    refetchInterval: (q) => ((q.state.data as Today | undefined)?.search.running ? 4000 : 30_000),
  });
  const search = useMutation({
    mutationFn: () => api.post<{ started: boolean; detail?: string }>("/search"),
    onSuccess: (r) => { toast(r.started ? "Searching now" : "A search is already running"); qc.invalidateQueries({ queryKey: ["today"] }); },
    onError: (e: Error) => toast.error(e.message),
  });
  if (isLoading || !data) return <Loading />;

  const sent = data.queue.filter((q) => q.status === "applied").length;
  const left = data.queue.filter((q) => q.status === "planned").length;
  const summary = [
    `${data.applied_today} sent today`,
    left ? `${left} still scheduled` : null,
    data.needs_you.length ? `${data.needs_you.length} waiting for you` : null,
    data.packs_ready.length ? `${data.packs_ready.length} IT packs to review` : null,
  ].filter(Boolean).join(", ");

  return (
    <div>
      {!data.profile_ready && (
        <div className="mb-8 flex flex-wrap items-center justify-between gap-4 rounded-xl bg-ink px-5 py-4 text-white">
          <p className="text-[15px]">Set up your profile first: LaunchPAD writes every application from it.</p>
          <Link href="/start" className="btn bg-runway text-ink hover:bg-[#ffc83a]">Get started</Link>
        </div>
      )}

      <div className="mb-6 flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="h1">{greeting()}.</h1>
          <p className="mt-2 text-[15px] text-slate">{summary}.</p>
        </div>
        <button className="btn-quiet" onClick={() => search.mutate()} disabled={data.search.running || search.isPending}>
          <RefreshCw size={15} className={data.search.running ? "animate-spin" : ""} />
          {data.search.running ? `Searching: ${data.search.stage || "starting"}` : "Search now"}
        </button>
      </div>

      <Board items={data.queue} target={data.target} />
      {data.runner_mode !== "live" && (
        <p className="mt-3 text-sm text-slate">
          Practice mode: the Runner fills each form and stops before Submit. Check a few screenshots in
          Applications, then switch to live in Settings.
        </p>
      )}

      <div className="grid gap-x-8 lg:grid-cols-2">
        <Section title="Waiting for you" note="Forms to finish yourself, or questions only you can answer"
          action={data.needs_you.length > 0 && <Link className="text-sm text-slate hover:text-ink" href="/applications?tab=needs">See all</Link>}>
          {data.needs_you.length === 0 ? <Empty>Nothing needs you right now.</Empty> : (
            <ul className="panel">
              {data.needs_you.slice(0, 6).map((q) => (
                <li key={q.id} className="row">
                  <div className="min-w-0 flex-1">
                    <Link href={`/applications?tab=needs&item=${q.id}`} className="block truncate font-medium hover:underline">{q.job.title}</Link>
                    <p className="truncate text-sm text-slate">{q.job.company}: {q.mode === "assisted" ? "finish it on " + (q.job.source || "the site") : q.message}</p>
                  </div>
                  <Status status={q.status} />
                </li>
              ))}
            </ul>
          )}
        </Section>

        <Section title="IT roles to review" note="Prepared by the Coach; you apply"
          action={<Link className="text-sm text-slate hover:text-ink" href="/coach">All packs</Link>}>
          {data.packs_ready.length === 0 ? <Empty>No packs yet. The Coach builds them each morning from the best new IT roles.</Empty> : (
            <ul className="panel">
              {data.packs_ready.slice(0, 6).map((p) => (
                <li key={p.id} className="row">
                  <div className="min-w-0 flex-1">
                    <Link href={`/coach/${p.id}`} className="block truncate font-medium hover:underline">{p.job.title}</Link>
                    <p className="truncate text-sm text-slate">{[p.job.company, pay(p.job)].filter(Boolean).join(", ")}</p>
                  </div>
                  <span className="text-sm text-slate">{p.verdict ? `${p.verdict[0].toUpperCase()}${p.verdict.slice(1)} fit` : ""}</span>
                </li>
              ))}
            </ul>
          )}
        </Section>
      </div>

      <div className="grid gap-x-8 lg:grid-cols-2">
        <Section title="Coming up">
          {data.reminders.length === 0 ? <Empty>No reminders in the next two days.</Empty> : (
            <ul className="panel">
              {data.reminders.map((r) => (
                <li key={r.id} className="row">
                  <span className="w-20 shrink-0 text-sm text-slate">{day(r.due_at)} {time(r.due_at)}</span>
                  <span className="flex-1 text-sm">{r.note}</span>
                </li>
              ))}
            </ul>
          )}
        </Section>
        <Section title="This week">
          <dl className="panel grid grid-cols-3 divide-x divide-line">
            {[["Applications", data.applied_week], ["Interviews", data.interviews_week],
              ["AI cost today", `$${data.cost.today_usd.toFixed(2)}`]].map(([k, v]) => (
              <div key={k as string} className="px-5 py-4">
                <dt className="text-sm text-slate">{k}</dt>
                <dd className="mt-1 text-2xl font-semibold">{v}</dd>
              </div>
            ))}
          </dl>
          {(data.drafts_waiting > 0 || data.inbox_pending > 0) && (
            <p className="mt-3 text-sm text-slate">
              {data.drafts_waiting > 0 && <Link className="underline" href="/outreach">{data.drafts_waiting} drafts to approve</Link>}
              {data.drafts_waiting > 0 && data.inbox_pending > 0 && " and "}
              {data.inbox_pending > 0 && <Link className="underline" href="/inbox">{data.inbox_pending} inbox updates</Link>}
              .
            </p>
          )}
        </Section>
      </div>
    </div>
  );
}
