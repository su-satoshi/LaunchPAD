"use client";
import { Suspense, useState } from "react";
import { useSearchParams } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import { Empty, Loading, PageHead, Tabs } from "@/components/ui";
import { api, type Job } from "@/lib/api";
import { ago, jobType, pay } from "@/lib/format";

type Tab = "ready" | "filtered" | "skipped" | "applied";
const STATUS: Record<Tab, string> = { ready: "ready,queued,pack", filtered: "filtered", skipped: "skipped,expired", applied: "applied" };

function Inner() {
  const params = useSearchParams();
  const [tab, setTab] = useState<Tab>("ready");
  const [q, setQ] = useState(params.get("q") ?? "");
  const { data, isLoading } = useQuery({
    queryKey: ["jobs", tab, q],
    queryFn: () => api.get<{ total: number; jobs: Job[] }>(`/jobs?status=${STATUS[tab]}&limit=200${q ? `&q=${encodeURIComponent(q)}` : ""}`),
  });
  return (
    <div>
      <PageHead title="Everything found">
        Every posting LaunchPAD has seen, and why it was kept or left out. Rules run before any AI, so most
        jobs stop at the first step for free.
      </PageHead>
      <div className="mb-4 max-w-sm"><input className="input" placeholder="Search title or company" value={q} onChange={(e) => setQ(e.target.value)} /></div>
      <Tabs value={tab} onChange={setTab} tabs={[{ value: "ready", label: "Worth applying" }, { value: "applied", label: "Applied" },
        { value: "filtered", label: "Left out by rules" }, { value: "skipped", label: "Skipped or expired" }]} />
      {isLoading ? <Loading /> : !data?.jobs.length ? <Empty>Nothing here yet.</Empty> : (
        <ul className="panel">
          {data.jobs.map((j) => (
            <li key={j.id} className="row">
              <div className="min-w-0 flex-1">
                <a href={j.url ?? "#"} target="_blank" rel="noreferrer noopener" className="block truncate font-medium hover:underline">{j.title}</a>
                <p className="truncate text-sm text-muted">{[j.company, j.location, jobType(j.job_type), pay(j), j.source, ago(j.found_at)].filter(Boolean).join(", ")}</p>
                {j.filter_reason && <p className="mt-0.5 text-sm text-bad">{j.filter_reason}</p>}
                {j.safety_flags.length > 0 && <p className="mt-0.5 text-sm text-bad">Ad contained text aimed at AI: removed before reading</p>}
              </div>
              {j.score !== null && <span className="text-sm tabular-nums text-muted">{Math.round(j.score * 100)}% fit</span>}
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
