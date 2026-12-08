"use client";
import { useEffect } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import toast from "react-hot-toast";
import clsx from "clsx";
import { ArrowUpRight, RefreshCw } from "lucide-react";
import TodayStrip from "@/components/TodayStrip";
import SetupChecklist from "@/components/Checklist";
import { Bar, Loading, Stat, Toggle } from "@/components/ui";
import { api, type Dashboard, type Today } from "@/lib/api";
import { day, time } from "@/lib/format";
import { useLanes } from "@/lib/hooks";

const TONE = { act: "bg-purple", good: "bg-purplesoft", watch: "bg-ink", info: "bg-[#D6D4DE]" };
const SITES: [string, string][] = [["linkedin", "LinkedIn"], ["reddit", "Reddit"], ["x", "X"], ["glassdoor", "Glassdoor"]];

function Card({ title, href, children, className }: { title: string; href?: string; children: React.ReactNode; className?: string }) {
  return (
    <section className={clsx("panel flex min-w-0 flex-col p-5", className)}>
      <div className="mb-3 flex items-center justify-between gap-3">
        <h2 className="h2">{title}</h2>
        {href && <Link href={href} className="flex items-center gap-0.5 text-[13px] text-muted hover:text-purple">Open<ArrowUpRight size={14} /></Link>}
      </div>
      {children}
    </section>
  );
}

function useFirstRun() {
  const router = useRouter();
  const { data } = useQuery({ queryKey: ["setup"], queryFn: () => api.get<{ anthropic_key: boolean; profile_ready: boolean }>("/settings/setup") });
  useEffect(() => {
    if (!data || data.anthropic_key || data.profile_ready) return;
    try { if (sessionStorage.getItem("lp-setup-shown")) return; sessionStorage.setItem("lp-setup-shown", "1"); } catch { /* storage off */ }
    router.replace("/start");
  }, [data, router]);
}

export default function DashboardPage() {
  useFirstRun();
  const qc = useQueryClient();
  const { lanes, set } = useLanes();
  const { data: d, isLoading } = useQuery({ queryKey: ["dashboard"], queryFn: () => api.get<Dashboard>("/dashboard"), refetchInterval: 30_000 });
  const { data: t } = useQuery({
    queryKey: ["today"], queryFn: () => api.get<Today>("/today"),
    refetchInterval: (s) => ((s.state.data as Today | undefined)?.search.running ? 4000 : 30_000),
  });
  const search = useMutation({
    mutationFn: () => api.post<{ started: boolean }>("/search"),
    onSuccess: (r) => { toast(r.started ? "Searching now" : "A search is already running"); qc.invalidateQueries({ queryKey: ["today"] }); },
    onError: (e: Error) => toast.error(e.message),
  });
  if (isLoading || !d) return <Loading />;

  const today = new Date().toLocaleDateString("en-AU", { weekday: "long", day: "numeric", month: "long" });
  const maxDay = Math.max(1, ...d.series.map((s) => s.runner + s.coach));
  const applied30 = d.lanes.runner.applied_30d + d.lanes.coach.applied_30d;
  const interviews30 = d.lanes.runner.interviews_30d + d.lanes.coach.interviews_30d;
  const replies = Object.values(d.social).reduce((n, s) => n + s.replies, 0) + d.email.cold_replied;
  const sent = Object.values(d.social).reduce((n, s) => n + s.sent, 0) + d.email.cold_sent;

  return (
    <div>
      <SetupChecklist />

      {/* today: the one bold panel */}
      <section className="rounded-3xl bg-ink p-6 text-white sm:p-8">
        <div className="flex flex-wrap items-start justify-between gap-6">
          <div className="min-w-0">
            <p className="text-[13px] font-medium text-white/55">{today}</p>
            <h1 className="mt-2 font-display text-[34px] font-semibold leading-tight tracking-[-0.02em] sm:text-[40px]">
              {d.today.planned ? <>{d.today.sent} sent, {d.today.planned - d.today.sent} to go</> : "Nothing planned yet today"}
            </h1>
            <p className="mt-2 text-[15px] text-white/65">
              {lanes.runner ? `${d.today.planned} of ${d.today.target} auto-applications planned today, spread from 8am to 8pm.` : "Auto-apply is off."}
            </p>
            {d.season && lanes.runner && <p className="mt-2 inline-flex rounded-full bg-white/10 px-3 py-1 text-xs text-white/80">{d.season} season: target raised, seasonal searches on</p>}
            {d.paused && <p className="mt-2 inline-flex rounded-full bg-purple px-3 py-1 text-xs font-medium">Paused: nothing is going out</p>}
          </div>
          <div className="flex flex-col gap-2.5">
            {([["runner", "Auto-apply", "Part-time and casual"], ["coach", "IT jobs", "Tailored, you apply"]] as const).map(([k, name, note]) => (
              <label key={k} className="flex items-center justify-between gap-6 rounded-xl border border-white/10 px-4 py-2.5">
                <span><span className="block text-sm font-medium">{name}</span><span className="block text-xs text-white/50">{note}</span></span>
                <Toggle on={lanes[k]} onChange={(v) => set({ [k]: v })} label={`${name} on or off`} />
              </label>
            ))}
          </div>
        </div>
        {lanes.runner && t && t.queue.length > 0 && (
          <div className="mt-7"><TodayStrip items={t.queue} /></div>
        )}
        <div className="mt-6 flex flex-wrap gap-2.5">
          <button className="btn bg-purple text-white hover:bg-[#7C3AED]" onClick={() => search.mutate()} disabled={t?.search.running || search.isPending}>
            <RefreshCw size={15} className={t?.search.running ? "animate-spin" : ""} aria-hidden="true" />
            {t?.search.running ? `Searching ${t.search.stage || ""}` : "Find new jobs"}
          </button>
          {d.checks > 0 && <Link href="/checks" className="btn border border-white/20 text-white hover:bg-white/10">{d.checks} human check{d.checks > 1 ? "s" : ""} to solve</Link>}
        </div>
      </section>

      {/* headline numbers */}
      <div className="mt-6 grid grid-cols-2 gap-3 lg:grid-cols-4">
        <Stat label="Applied, last 30 days" value={applied30} note={`${d.lanes.runner.applied_30d} auto, ${d.lanes.coach.applied_30d} IT`} />
        <Stat label="Interviews and tests" value={interviews30}
          note={applied30 ? `${((interviews30 / applied30) * 100).toFixed(1)}% of applications` : "none yet"} />
        <Stat label="Replies to your messages" value={replies} note={`${sent} sent on social and email`} />
        <Stat label="AI spend this month" value={`$${d.costs.month.spent.toFixed(2)}`}
          note={d.costs.month.on_track ? `on track, ${d.costs.month.days_left} days left` : `heading for $${d.costs.month.projected.toFixed(0)}`} />
      </div>

      {/* insights */}
      <section className="mt-6 panel p-5">
        <h2 className="h2">What to do next</h2>
        {d.insights.length === 0 ? <p className="mt-2 text-sm text-muted">All clear. Nothing needs you right now.</p> : (
          <ul className="mt-2">
            {d.insights.map((i, n) => (
              <li key={n} className="border-t border-line first:border-t-0">
                <Link href={i.href || "#"} className="group flex items-center gap-3 py-3 text-[15px]">
                  <span className={clsx("h-2 w-2 shrink-0 rounded-full", TONE[i.tone])} aria-hidden="true" />
                  <span className="min-w-0 flex-1">{i.text}</span>
                  <ArrowUpRight size={16} className="shrink-0 text-muted group-hover:text-purple" aria-hidden="true" />
                </Link>
              </li>
            ))}
          </ul>
        )}
      </section>

      <div className="mt-6 grid gap-4 lg:grid-cols-3">
        <Card title="Applications per day" href="/applications" className="lg:col-span-2">
          <div className="flex h-36 items-end gap-1.5" role="img" aria-label="Applications per day, last 14 days">
            {d.series.map((s) => (
              <div key={s.day} className="flex h-full min-w-0 flex-1 flex-col justify-end gap-px" title={`${day(s.day)}: ${s.runner} auto, ${s.coach} IT`}>
                <span className="block rounded-t-[3px] bg-purple" style={{ height: `${(s.coach / maxDay) * 100}%` }} />
                <span className={clsx("block bg-ink", s.coach ? "" : "rounded-t-[3px]")} style={{ height: `${(s.runner / maxDay) * 100}%` }} />
              </div>
            ))}
          </div>
          <div className="mt-2 flex justify-between text-[11px] text-muted"><span>{day(d.series[0].day)}</span><span>Today</span></div>
          <p className="mt-3 flex gap-4 text-xs text-muted">
            <span className="flex items-center gap-1.5"><span className="h-2.5 w-2.5 rounded-sm bg-ink" />Auto-apply</span>
            <span className="flex items-center gap-1.5"><span className="h-2.5 w-2.5 rounded-sm bg-purple" />IT jobs</span>
          </p>
        </Card>

        <Card title="Get ahead of the ads" href="/signals">
          <ul className="flex flex-col gap-2.5 text-sm">
            {d.grads.slice(0, 2).map((g) => (
              <li key={g.id}><Link href="/grads" className="hover:text-purple"><span className="font-semibold">{g.name.split(" (")[0]}</span>{" "}
                <span className="text-muted">{g.state === "open" ? `open, closes in ${g.days} days` : `opens in ${g.days} days`}</span></Link></li>
            ))}
            <li><Link href="/signals" className="hover:text-purple"><span className="font-semibold">{d.signals.week} hiring signal{d.signals.week === 1 ? "" : "s"}</span>{" "}
              <span className="text-muted">this week{d.signals.top[0] ? `, best: ${d.signals.top[0].company}` : ""}</span></Link></li>
            {d.agencies_due.length > 0 && <li><Link href="/agencies" className="hover:text-purple"><span className="font-semibold">Agency update due</span>{" "}
              <span className="text-muted">{d.agencies_due.slice(0, 2).join(", ")}</span></Link></li>}
          </ul>
        </Card>

        <Card title="Interview coach" href="/interview">
          {d.coach.upcoming.length ? d.coach.upcoming.slice(0, 2).map((r) => (
            <p key={r.id} className="mb-2 text-sm"><span className="font-semibold">{day(r.due_at)} {time(r.due_at)}</span>{" "}
              <span className="text-muted">{r.note.replace(/^Interview: /, "")}</span></p>
          )) : <p className="text-sm text-muted">No interviews booked.</p>}
          <p className="mt-auto pt-3 text-sm text-muted">
            {d.coach.sessions_30d} practice session{d.coach.sessions_30d === 1 ? "" : "s"} this month
            {d.coach.avg_score !== null && <>, average <span className="font-semibold text-fg">{d.coach.avg_score}/5</span></>}
          </p>
        </Card>

        <Card title="Social" href="/social">
          <ul className="flex flex-col gap-2.5">
            {SITES.map(([k, n]) => {
              const s = d.social[k];
              return s ? (
                <li key={k} className="flex flex-wrap items-center gap-x-3 gap-y-1 text-sm">
                  <span className="min-w-0 flex-1"><span className="font-medium">{n}</span>
                    <span className="block text-xs text-muted">{s.sent} sent, {s.replies} repl{s.replies === 1 ? "y" : "ies"}</span></span>
                  {s.new_replies > 0 && <span className="chip border-purple bg-purple text-white">{s.new_replies} new</span>}
                  {s.drafts > 0 && <span className="chip border-ink bg-ink text-white">{s.drafts} to approve</span>}
                </li>
              ) : null;
            })}
          </ul>
        </Card>

        <Card title="Email" href="/inbox">
          <p className="text-sm text-muted">Cold emails: <span className="font-semibold text-fg">{d.email.cold_replied} of {d.email.cold_sent}</span> replied
            {d.email.reply_rate !== null && ` (${d.email.reply_rate}%)`}</p>
          <ul className="mt-3 flex flex-wrap gap-1.5">
            {Object.entries(d.email.categories).map(([k, n]) => <li key={k} className="chip border-line bg-raised text-muted">{n} {k}</li>)}
          </ul>
          {d.email.inbox_pending > 0 && <Link href="/inbox" className="btn-primary mt-auto self-start">Check {d.email.inbox_pending} email{d.email.inbox_pending > 1 ? "s" : ""}</Link>}
        </Card>

        <Card title="Where interviews come from" href="/jobs">
          {d.sources.length === 0 ? <p className="text-sm text-muted">Shows up after your first applications.</p> : (
            <ul className="flex flex-col gap-2.5">
              {d.sources.slice(0, 5).map((s) => (
                <li key={s.source} className="text-sm">
                  <div className="flex justify-between"><span className="font-medium capitalize">{s.source}</span>
                    <span className="text-muted">{s.interviews}/{s.applied}</span></div>
                  <Bar value={s.applied} max={Math.max(...d.sources.map((x) => x.applied))} className={s.interviews ? "bg-purple" : "bg-ink"} />
                </li>
              ))}
            </ul>
          )}
        </Card>
      </div>

      <div className="mt-4 grid gap-4 md:grid-cols-2">
        {(["runner", "coach"] as const).map((k) => {
          const l = d.lanes[k];
          return (
            <Card key={k} title={k === "runner" ? "Auto-apply, last 30 days" : "IT jobs, last 30 days"} href={k === "runner" ? "/applications" : "/coach"}>
              <div className="grid grid-cols-4 gap-2 text-center">
                {[["Found", l.found_30d], ["Passed rules", l.passed_30d], ["Applied", l.applied_30d], ["Interviews", l.interviews_30d]].map(([n, v]) => (
                  <div key={n as string} className="rounded-xl bg-raised px-2 py-3">
                    <p className="font-display text-[22px] font-semibold">{v}</p><p className="text-[11px] text-muted">{n}</p>
                  </div>
                ))}
              </div>
              {k === "coach" && d.packs.ready > 0 && <p className="mt-3 text-sm"><Link href="/coach" className="font-medium text-purple hover:underline">{d.packs.ready} ready to apply</Link></p>}
              {!l.on && <p className="mt-3 text-sm text-muted">Switched off.</p>}
            </Card>
          );
        })}
      </div>
    </div>
  );
}
