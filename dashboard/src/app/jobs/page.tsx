"use client";
import { Suspense, useEffect, useState } from "react";
import { useSearchParams } from "next/navigation";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import toast from "react-hot-toast";
import Link from "next/link";
import { SearchProgress } from "@/components/Search";
import { SlidersHorizontal } from "lucide-react";
import { Empty, Loading, PageHead, Tabs } from "@/components/ui";
import FindJobs from "@/components/FindJobs";
import { CompanyMark, RouteChip } from "@/components/JobRow";
import { api, type Job } from "@/lib/api";
import { ago, jobType, pay } from "@/lib/format";
import { usePrefs } from "@/lib/hooks";

type Tab = "ready" | "waiting" | "filtered" | "skipped" | "applied";
const STATUS: Record<Tab, string> = { ready: "ready,queued,pack", waiting: "to_hydrate,to_score,scoring", filtered: "filtered",
  skipped: "skipped,expired", applied: "applied" };
const TYPES = [["", "Any type"], ["casual", "Casual"], ["part_time", "Part-time"], ["full_time", "Full-time"], ["graduate", "Graduate"],
  ["internship", "Internship"], ["contract", "Contract"], ["volunteer", "Volunteer"]];

function useDebounced<T>(v: T, ms = 350) {
  const [d, setD] = useState(v);
  useEffect(() => { const t = setTimeout(() => setD(v), ms); return () => clearTimeout(t); }, [v, ms]);
  return d;
}

function Inner() {
  const params = useSearchParams();
  const prefs = usePrefs();
  const qc = useQueryClient();
  const [tab, setTab] = useState<Tab>(((params.get("tab") as Tab) || "ready"));
  const counts = useQuery({ queryKey: ["jobs", "counts"], queryFn: () => api.get<Record<Tab, number>>("/jobs/counts"), refetchInterval: 15_000 });
  const scoreNow = useMutation({
    mutationFn: () => api.post<{ started: boolean; waiting: number }>("/jobs/score-now"),
    onSuccess: (r) => { toast(r.started ? `Scoring ${r.waiting} jobs now. They move to Worth applying as they're done.` : "Nothing is waiting for a score."); setTimeout(() => qc.invalidateQueries({ queryKey: ["jobs"] }), 20_000); },
    onError: (e: Error) => toast.error(e.message),
  });
  const [f, setF] = useState({ q: params.get("q") ?? "", location: "", payMin: "", payMax: "", lane: "", type: "" });
  const df = useDebounced(f);
  const qs = new URLSearchParams({ status: STATUS[tab], limit: "200" });
  if (df.q) qs.set("q", df.q);
  if (df.location) qs.set("location", df.location);
  if (df.payMin) qs.set("pay_min", df.payMin);
  if (df.payMax) qs.set("pay_max", df.payMax);
  if (df.lane) qs.set("lane", df.lane);
  if (df.type) qs.set("job_type", df.type);
  const { data, isLoading } = useQuery({ queryKey: ["jobs", qs.toString()], queryFn: () => api.get<{ total: number; jobs: Job[] }>(`/jobs?${qs}`) });
  const areas: string[] = prefs.data?.locations ?? [];
  const any = f.location || f.payMin || f.payMax || f.lane || f.type;

  return (
    <div>
      <PageHead title="All jobs">
        Every job LaunchPAD has found, and why each was kept or left out. Filter by place, pay and type. Your search
        areas and pay floor are set in Settings &gt; Preferences.
      </PageHead>

      <div className="panel mb-6 p-4">
        <p className="mb-3 flex items-center gap-2 text-sm font-medium"><SlidersHorizontal size={15} className="text-blue" />Filters
          {any && <button className="ml-auto text-xs font-medium text-blue" onClick={() => setF({ ...f, location: "", payMin: "", payMax: "", lane: "", type: "" })}>Clear</button>}</p>
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-6">
          <input className="input lg:col-span-2" placeholder="Title or company" value={f.q} onChange={(e) => setF({ ...f, q: e.target.value })} aria-label="Search title or company" />
          <input className="input lg:col-span-2" placeholder="Location, e.g. Melbourne, Box Hill" value={f.location} onChange={(e) => setF({ ...f, location: e.target.value })} aria-label="Location" list="areas" />
          <datalist id="areas">{areas.map((a) => <option key={a} value={a} />)}</datalist>
          <div className="flex items-center gap-2 lg:col-span-2">
            <input className="input" inputMode="decimal" placeholder="Min $/hr" value={f.payMin} onChange={(e) => setF({ ...f, payMin: e.target.value.replace(/[^\d.]/g, "") })} aria-label="Minimum pay per hour" />
            <span className="text-muted">to</span>
            <input className="input" inputMode="decimal" placeholder="Max $/hr" value={f.payMax} onChange={(e) => setF({ ...f, payMax: e.target.value.replace(/[^\d.]/g, "") })} aria-label="Maximum pay per hour" />
          </div>
          <select className="input lg:col-span-3" value={f.lane} onChange={(e) => setF({ ...f, lane: e.target.value })} aria-label="Which kind">
            <option value="">Auto-apply and IT jobs</option><option value="runner">Auto-apply (part-time and casual)</option><option value="coach">IT jobs</option>
          </select>
          <select className="input lg:col-span-3" value={f.type} onChange={(e) => setF({ ...f, type: e.target.value })} aria-label="Job type">
            {TYPES.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
          </select>
        </div>
        {(f.payMin || f.payMax) && <p className="mt-2 text-xs text-muted">Pay filters only show jobs that state their pay.</p>}
      </div>

      <SearchProgress />
      <Tabs value={tab} onChange={setTab} tabs={[{ value: "ready", label: "Worth applying", count: counts.data?.ready },
        { value: "waiting", label: "Waiting for a score", count: counts.data?.waiting }, { value: "applied", label: "Applied" },
        { value: "filtered", label: "Left out by rules" }, { value: "skipped", label: "Skipped or expired" }]} />
      {tab === "waiting" && (counts.data?.waiting ?? 0) > 0 && (
        <div className="mb-4 flex flex-wrap items-center gap-3 rounded-md border border-line bg-raised px-4 py-3 text-sm">
          <span className="min-w-0 flex-1">These passed your rules and are waiting for the AI to score how well they fit you.
            Scheduled searches score overnight at half price; you can score them now instead.</span>
          <button className="btn-primary" onClick={() => scoreNow.mutate()} disabled={scoreNow.isPending}>Score them now</button>
        </div>
      )}
      {tab === "filtered" && (
        <p className="mb-4 text-sm text-muted">Each job shows the rule that left it out. To let more through, add job titles or places in{" "}
          <Link href="/settings?tab=preferences" className="link">Preferences</Link>. Jobs here get a second look whenever you save.</p>
      )}
      {isLoading ? <Loading /> : !data?.jobs.length ? <Empty action={<FindJobs />}>No jobs match these filters. Clear a filter, or search now.</Empty> : (
        <ul className="panel">
          {data.jobs.map((j) => (
            <li key={j.id} className="row items-start">
              <CompanyMark name={j.company} />
              <div className="min-w-0 flex-1">
                <a href={j.url ?? "#"} target="_blank" rel="noreferrer noopener" className="block truncate font-medium hover:text-blue">{j.title}</a>
                <p className="truncate text-sm text-muted">{[j.company, j.location, jobType(j.job_type), j.source, ago(j.found_at)].filter(Boolean).join(", ")}</p>
                {j.route && <div className="mt-1.5 flex flex-wrap items-center gap-2"><RouteChip job={j} />
                  {j.route_url && <a href={j.route_url} target="_blank" rel="noreferrer noopener" className="text-xs text-muted hover:text-blue">company page</a>}</div>}
                {j.filter_reason && <p className="mt-0.5 text-sm text-bad">{j.filter_reason}</p>}
                {j.safety_flags.length > 0 && <p className="mt-0.5 text-sm text-bad">Ad contained text aimed at AI: removed before reading</p>}
              </div>
              <div className="flex shrink-0 flex-col items-end gap-1">
                {pay(j) && <span className="text-sm font-medium">{pay(j)}</span>}
                <span className="chip border-line bg-raised text-muted">{j.lane === "coach" ? "IT" : "Auto"}</span>
                {j.score !== null && <span className="text-xs tabular-nums text-muted">{Math.round(j.score * 100)}% fit</span>}
              </div>
            </li>
          ))}
        </ul>
      )}
      {data && data.total > data.jobs.length && <p className="mt-3 text-sm text-muted">Showing {data.jobs.length} of {data.total}.</p>}
    </div>
  );
}

export default function JobsPage() {
  return <Suspense fallback={<Loading />}><Inner /></Suspense>;
}
