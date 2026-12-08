"use client";
import Link from "next/link";
import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import toast from "react-hot-toast";
import { Chip, Empty, LaneSwitch, Loading, PageHead, Status, Tabs } from "@/components/ui";
import { SearchProgress } from "@/components/Search";
import { useLanes } from "@/lib/hooks";
import { CompanyMark, JobMeta } from "@/components/JobRow";
import { api, type Pack } from "@/lib/api";
import { ago, jobType, pay } from "@/lib/format";

type Tab = "ready" | "applied" | "other";
const Q: Record<Tab, string> = { ready: "ready,drafting", applied: "applied", other: "dismissed,failed" };

export default function CoachPage() {
  const [tab, setTab] = useState<Tab>("ready");
  const qc = useQueryClient();
  const { data, isLoading } = useQuery({ queryKey: ["packs", tab], queryFn: () => api.get<Pack[]>(`/packs?status=${Q[tab]}`), refetchInterval: 15_000 });
  const build = useMutation({
    mutationFn: () => api.post("/packs/build-today"),
    onSuccess: () => { toast("Preparing today's IT jobs. Each one appears here when it's ready."); setTimeout(() => qc.invalidateQueries({ queryKey: ["packs"] }), 4000); },
  });
  const { lanes, set } = useLanes();
  return (
    <div>
      <PageHead title="IT jobs" action={<>
        <LaneSwitch name="IT jobs" on={lanes.coach} onChange={(v) => set({ coach: v })} />
        <button className="btn-quiet" onClick={() => build.mutate()} disabled={build.isPending || !lanes.coach}>Prepare today's IT jobs</button>
      </>}>
        For each good IT job, LaunchPAD writes a resume and cover letter just for that job, checks every line is true,
        and finds people who could refer you. You read them and apply.
      </PageHead>
      <SearchProgress />
      <Tabs value={tab} onChange={setTab} tabs={[{ value: "ready", label: "Ready to apply" }, { value: "applied", label: "Applied" }, { value: "other", label: "Dismissed" }]} />
      {isLoading ? <Loading /> : !data?.length ? (
        <Empty action={<Link href="/jobs" className="text-sm underline">See all jobs found</Link>}>
          {tab === "ready" ? "No IT jobs ready yet. New ones are prepared every morning." : "Nothing here yet."}
        </Empty>
      ) : (
        <div className="grid gap-4 md:grid-cols-2">
          {data.map((p) => (
            <Link key={p.id} href={`/coach/${p.id}`} className="panel block p-5 transition-colors hover:border-bluesoft">
              <div className="flex items-start gap-3.5">
                <CompanyMark name={p.job.company} />
                <div className="min-w-0 flex-1">
                  <div className="flex items-start justify-between gap-3">
                    <h3 className="truncate font-semibold">{p.job.title}</h3>
                    <Status status={p.status} />
                  </div>
                  <JobMeta job={p.job} />
                </div>
              </div>
              {p.summary && <p className="mt-3 line-clamp-3 text-sm leading-relaxed">{p.summary}</p>}
              {p.error && <p className="mt-3 text-sm text-bad">{p.error}</p>}
              <div className="mt-3 flex flex-wrap items-center gap-2 text-[13px] text-muted">
                {p.verdict && <Chip tone={({ strong: "go", good: "wait", moderate: "runway" } as const)[p.verdict as "strong"] ?? "idle"}>{p.verdict[0].toUpperCase() + p.verdict.slice(1)} fit</Chip>}
                <span>{[jobType(p.job.job_type), pay(p.job), ago(p.created_at)].filter(Boolean).join(", ")}</span>
              </div>
            </Link>
          ))}
        </div>
      )}
    </div>
  );
}
