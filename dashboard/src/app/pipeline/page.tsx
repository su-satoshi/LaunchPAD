"use client";
import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import toast from "react-hot-toast";
import clsx from "clsx";
import { Plus } from "lucide-react";
import { Loading, PageHead } from "@/components/ui";
import { CompanyMark } from "@/components/JobRow";
import { api, type Job, type PipeCol } from "@/lib/api";
import { ago } from "@/lib/format";

const OUTCOME: Record<string, string> = { applied: "", assessment: "assessment", interview: "interview", offer: "offer", rejected: "rejected" };

function AddForm({ onDone }: { onDone: () => void }) {
  const [f, setF] = useState({ title: "", company: "", url: "", lane: "coach" });
  const add = useMutation({
    mutationFn: () => api.post("/jobs/manual", f),
    onSuccess: () => { toast.success("Added to Applied"); onDone(); },
    onError: (e: Error) => toast.error(e.message),
  });
  return (
    <form className="panel mb-6 grid gap-3 p-5 sm:grid-cols-[1fr_1fr_1fr_auto_auto]" onSubmit={(e) => { e.preventDefault(); add.mutate(); }}>
      <input className="input" placeholder="Job title" aria-label="Job title" value={f.title} onChange={(e) => setF({ ...f, title: e.target.value })} required />
      <input className="input" placeholder="Company" aria-label="Company" value={f.company} onChange={(e) => setF({ ...f, company: e.target.value })} required />
      <input className="input" placeholder="Link (optional)" aria-label="Link" value={f.url} onChange={(e) => setF({ ...f, url: e.target.value })} />
      <select className="input w-auto" aria-label="Kind of job" value={f.lane} onChange={(e) => setF({ ...f, lane: e.target.value })}>
        <option value="coach">IT job</option><option value="runner">Part-time or casual</option>
      </select>
      <button className="btn-primary" disabled={add.isPending}>Add</button>
    </form>
  );
}

export default function PipelinePage() {
  const qc = useQueryClient();
  const [adding, setAdding] = useState(false);
  const [over, setOver] = useState<string | null>(null);
  const { data, isLoading } = useQuery({ queryKey: ["pipeline"], queryFn: () => api.get<PipeCol[]>("/pipeline") });
  const move = useMutation({
    mutationFn: ({ id, to }: { id: number; to: string }) => api.post(`/jobs/${id}/status`, { outcome: OUTCOME[to] }),
    onMutate: async ({ id, to }) => {       // move the card straight away
      const prev = qc.getQueryData<PipeCol[]>(["pipeline"]);
      if (prev) {
        const job = prev.flatMap((c) => c.jobs).find((j) => j.id === id);
        if (job) qc.setQueryData<PipeCol[]>(["pipeline"], prev.map((c) => ({
          ...c, jobs: c.key === to ? [job, ...c.jobs.filter((j) => j.id !== id)] : c.jobs.filter((j) => j.id !== id) })));
      }
      return { prev };
    },
    onError: (e: Error, _v, ctx) => { toast.error(e.message); if (ctx?.prev) qc.setQueryData(["pipeline"], ctx.prev); },
    onSettled: () => qc.invalidateQueries({ queryKey: ["dashboard"] }),
  });
  if (isLoading || !data) return <Loading />;
  const cols = data;
  return (
    <div>
      <PageHead title="Pipeline" action={<button className="btn-quiet" onClick={() => setAdding((v) => !v)}><Plus size={14} />Add one I sent myself</button>}>
        Every application from the last 60 days. Cards move by themselves when an email from the employer arrives. Drag a
        card, or use its menu, to move it yourself. This is what the interview and offer numbers on the dashboard count.
      </PageHead>
      {adding && <AddForm onDone={() => { setAdding(false); qc.invalidateQueries({ queryKey: ["pipeline"] }); }} />}
      <div className="flex gap-3 overflow-x-auto pb-4">
        {cols.map((c) => (
          <section key={c.key} aria-label={c.label}
            onDragOver={(e) => { e.preventDefault(); setOver(c.key); }} onDragLeave={() => setOver(null)}
            onDrop={(e) => { e.preventDefault(); setOver(null); const id = Number(e.dataTransfer.getData("text/plain")); if (id) move.mutate({ id, to: c.key }); }}
            className={clsx("flex min-w-[220px] flex-1 flex-col rounded-2xl border p-2.5 transition-colors",
              over === c.key ? "border-purple bg-tint" : "border-line bg-raised")}>
            <h2 className="flex items-center justify-between px-1.5 pb-2.5 pt-1 text-sm font-semibold">{c.label}
              <span className="font-normal text-muted">{c.jobs.length}</span></h2>
            <ul className="flex min-h-[80px] flex-col gap-2">
              {c.jobs.map((j: Job) => (
                <li key={j.id} draggable onDragStart={(e) => e.dataTransfer.setData("text/plain", String(j.id))}
                  className="cursor-grab rounded-xl border border-line bg-surface p-3 active:cursor-grabbing">
                  <div className="flex items-start gap-2.5">
                    <CompanyMark name={j.company} />
                    <div className="min-w-0 flex-1">
                      <p className="truncate text-[13px] font-medium">{j.title}</p>
                      <p className="truncate text-xs text-muted">{j.company}{j.applied_at ? `, ${ago(j.applied_at)}` : ""}</p>
                    </div>
                  </div>
                  <label className="sr-only" htmlFor={`m${j.id}`}>Move {j.title}</label>
                  <select id={`m${j.id}`} className="mt-2 w-full rounded-lg border border-line bg-surface px-2 py-1 text-xs text-muted"
                    value={c.key} onChange={(e) => move.mutate({ id: j.id, to: e.target.value })}>
                    {cols.map((o) => <option key={o.key} value={o.key}>{o.label}</option>)}
                  </select>
                </li>
              ))}
            </ul>
          </section>
        ))}
      </div>
    </div>
  );
}
