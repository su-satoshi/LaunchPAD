"use client";
import Link from "next/link";
import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import toast from "react-hot-toast";
import { Empty, Loading, PageHead, Status, Tabs } from "@/components/ui";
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
    onSuccess: () => { toast("Preparing today's packs. They appear here as each one finishes."); setTimeout(() => qc.invalidateQueries({ queryKey: ["packs"] }), 4000); },
  });
  return (
    <div>
      <PageHead title="IT coach" action={<button className="btn-quiet" onClick={() => build.mutate()} disabled={build.isPending}>Prepare today's packs</button>}>
        For each strong IT role the Coach checks your fit, writes a tailored resume and cover letter, has a second
        reviewer check every line against your profile, and finds people to ask for a referral. You review and apply.
      </PageHead>
      <Tabs value={tab} onChange={setTab} tabs={[{ value: "ready", label: "To review" }, { value: "applied", label: "Applied" }, { value: "other", label: "Dismissed" }]} />
      {isLoading ? <Loading /> : !data?.length ? (
        <Empty action={<Link href="/jobs" className="text-sm underline">See all jobs found</Link>}>
          {tab === "ready" ? "No packs to review. The Coach prepares up to your daily number each morning." : "Nothing here yet."}
        </Empty>
      ) : (
        <div className="grid gap-4 md:grid-cols-2">
          {data.map((p) => (
            <Link key={p.id} href={`/coach/${p.id}`} className="panel block p-5 transition-colors hover:border-slate/40">
              <div className="flex items-start justify-between gap-3">
                <div className="min-w-0">
                  <h3 className="truncate font-semibold">{p.job.title}</h3>
                  <p className="truncate text-sm text-slate">{[p.job.company, p.job.location].filter(Boolean).join(", ")}</p>
                </div>
                <Status status={p.status} />
              </div>
              {p.summary && <p className="mt-3 line-clamp-3 text-sm leading-relaxed">{p.summary}</p>}
              {p.error && <p className="mt-3 text-sm text-hold">{p.error}</p>}
              <p className="mt-3 text-sm text-slate">
                {[p.verdict && `${p.verdict} fit`, jobType(p.job.job_type), pay(p.job), ago(p.created_at)].filter(Boolean).join(", ")}
              </p>
            </Link>
          ))}
        </div>
      )}
    </div>
  );
}
