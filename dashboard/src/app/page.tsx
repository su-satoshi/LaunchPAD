"use client";
import Link from "next/link";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import toast from "react-hot-toast";
import { RefreshCw, Search } from "lucide-react";
import { useRouter } from "next/navigation";
import { useState } from "react";
import LaunchWindow from "@/components/LaunchWindow";
import { Chip, Empty, Loading, PageHead, Section, Stat } from "@/components/ui";
import { JobCard } from "@/components/JobRow";
import { api, type Today } from "@/lib/api";
import { day, pay, time } from "@/lib/format";

const FIT: Record<string, "go" | "wait" | "runway" | "idle"> = { strong: "go", good: "wait", moderate: "runway", weak: "idle" };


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
    data.needs_you.length ? `${data.needs_you.length} waiting for you` : "Nothing waiting for you",
    data.packs_ready.length ? `${data.packs_ready.length} IT job${data.packs_ready.length === 1 ? "" : "s"} ready to apply` : null,
    next ? `Next one goes out at ${time(next.planned_for)}` : null,
  ].filter(Boolean).join(". ") + ".";
  const today = new Date().toLocaleDateString("en-AU", { weekday: "long", day: "numeric", month: "long" });

  const rate = data.applied_week ? `${((data.interviews_week / data.applied_week) * 100).toFixed(1)}%` : "-";

  return (
    <div>
      {!data.profile_ready && (
        <div className="band mb-6">
          <p className="text-[15px] font-medium">Set up your profile first. LaunchPAD writes every application from it.</p>
          <Link href="/start" className="btn-primary">Get started</Link>
        </div>
      )}

      <p className="mb-1.5 text-[13px] font-medium text-muted">{today}</p>
      <PageHead
        title={inFlight ? `${inFlight} application${inFlight === 1 ? "" : "s"} today` : "No applications yet today"}
        action={<>
          <form onSubmit={(e) => { e.preventDefault(); router.push(`/jobs?q=${encodeURIComponent(q)}`); }}
            className="flex items-center gap-2 rounded-full border border-line bg-surface px-3.5 py-2 text-muted shadow-card focus-within:border-plum">
            <Search size={15} aria-hidden="true" />
            <input aria-label="Search jobs or companies" placeholder="Search jobs or companies" value={q} onChange={(e) => setQ(e.target.value)}
              className="w-44 bg-transparent text-sm text-fg outline-none placeholder:text-muted/70" />
          </form>
          <button className="btn-primary" onClick={() => search.mutate()} disabled={data.search.running || search.isPending}>
            <RefreshCw size={15} className={data.search.running ? "animate-spin" : ""} aria-hidden="true" />
            {data.search.running ? "Searching..." : "Find new jobs"}
          </button>
        </>}
        aside={<Stat label="Applied this week" value={data.applied_week} note={`${data.interviews_week} interview${data.interviews_week === 1 ? "" : "s"}, ${rate} interview rate`} />}
      >
        {sub}
      </PageHead>
      {data.search.running && data.search.stage && <p className="-mt-4 mb-6 text-sm text-skyink">Searching {data.search.stage}</p>}

      <LaunchWindow items={data.queue} target={data.target} />

      <Section title="Waiting for you" note="Forms LaunchPAD filled that need you to finish or answer a question."
        action={data.needs_you.length > 0 && <Link className="chip border-line bg-surface text-muted hover:text-fg" href="/applications?tab=needs">See all {data.needs_you.length}</Link>}>
        {data.needs_you.length === 0 ? <Empty>Nothing is waiting for you.</Empty> : (
          <ul className="flex flex-col gap-2.5">
            {data.needs_you.slice(0, 4).map((x) => (
              <JobCard key={x.id} job={x.job}
                chip={<Chip tone="hold">{x.unanswered.length ? "Question" : "Ready to submit"}</Chip>}
                note={x.mode === "assisted" ? `${x.job.source || "Site"} form, filled in and waiting for you to submit.` : x.message}
                actions={<Link href={`/applications?tab=needs&item=${x.id}`} className="btn-quiet">{x.unanswered.length ? "Answer" : "Open"}</Link>} />
            ))}
          </ul>
        )}
      </Section>

      <Section title="IT jobs ready to apply" note="Resume and cover letter written for each one. You apply yourself."
        action={<Link className="chip border-line bg-surface text-muted hover:text-fg" href="/coach">See all</Link>}>
        {data.packs_ready.length === 0 ? <Empty>Every morning LaunchPAD picks the best new IT jobs and writes your resume and cover letter for each.</Empty> : (
          <ul className="flex flex-col gap-2.5">
            {data.packs_ready.slice(0, 4).map((p) => (
              <JobCard key={p.id} job={p.job}
                chip={p.verdict && <Chip tone={FIT[p.verdict] ?? "idle"}>{p.verdict[0].toUpperCase() + p.verdict.slice(1)} fit</Chip>}
                note={pay(p.job) || undefined}
                actions={<Link href={`/coach/${p.id}`} className="btn-primary">Open</Link>} />
            ))}
          </ul>
        )}
      </Section>

      <div className="mt-8 grid gap-4 md:grid-cols-2">
        <section className="panel flex flex-col gap-2.5 p-5">
          <h2 className="h2">Email</h2>
          {data.inbox_pending ? <>
            <p className="text-sm leading-relaxed text-muted">{data.inbox_pending} job email{data.inbox_pending === 1 ? "" : "s"} to check.</p>
            <Link href="/inbox" className="btn-primary self-start">Check email</Link></> :
            <p className="text-sm text-muted">No job emails to check.</p>}
          {data.drafts_waiting > 0 && <Link href="/outreach" className="text-sm font-medium text-plum underline-offset-4 hover:underline">{data.drafts_waiting} message{data.drafts_waiting === 1 ? "" : "s"} to approve</Link>}
        </section>
        <section className="panel flex flex-col gap-2.5 p-5">
          <h2 className="h2">Coming up</h2>
          {data.reminders.length === 0 ? <p className="text-sm text-muted">Nothing in the next two days.</p> : data.reminders.slice(0, 3).map((r) => (
            <p key={r.id} className="text-sm leading-relaxed text-muted"><span className="font-semibold text-fg">{day(r.due_at)} {time(r.due_at)}</span> {r.note}</p>
          ))}
        </section>
      </div>
      {data.needs_you.length === 0 && data.packs_ready.length === 0 && data.queue.length === 0 && (
        <div className="mt-6"><Empty action={<button className="btn-primary" onClick={() => search.mutate()}>Find new jobs</button>}>
          Nothing has run yet today. Find new jobs to fill today's applications.
        </Empty></div>
      )}
    </div>
  );
}
