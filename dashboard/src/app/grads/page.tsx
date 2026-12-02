"use client";
import Link from "next/link";
import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import toast from "react-hot-toast";
import clsx from "clsx";
import { CalendarClock, ExternalLink, RefreshCw } from "lucide-react";
import { Chip, Empty, Loading, PageHead } from "@/components/ui";
import { api, type Grad } from "@/lib/api";

const STATE = { open: "Open now", soon: "Opening within 30 days", later: "Coming up", unknown: "Dates unknown" } as const;
const fmt = (iso?: string) => (iso ? new Date(iso + "T00:00").toLocaleDateString("en-AU", { day: "numeric", month: "short" }) : "?");

function Dates({ g }: { g: Grad }) {
  const qc = useQueryClient();
  const [edit, setEdit] = useState(false);
  const [opens, setOpens] = useState(g.opens);
  const [closes, setCloses] = useState(g.closes);
  const save = useMutation({
    mutationFn: () => api.put(`/grads/${g.id}`, { opens, closes }),
    onSuccess: () => { setEdit(false); qc.invalidateQueries({ queryKey: ["grads"] }); },
    onError: (e: Error) => toast.error(e.message),
  });
  if (!edit) return (
    <button className="text-left text-[13px] text-muted hover:text-purple" onClick={() => setEdit(true)}>
      {fmt(g.window.opens)} to {fmt(g.window.closes)} {g.confirmed ? "(last year's dates)" : "(estimate)"}, edit
    </button>
  );
  return (
    <span className="flex flex-wrap items-center gap-2 text-[13px]">
      <label className="flex items-center gap-1.5">Opens <input className="input w-[84px] py-1.5" value={opens} onChange={(e) => setOpens(e.target.value)} placeholder="03-01" /></label>
      <label className="flex items-center gap-1.5">Closes <input className="input w-[84px] py-1.5" value={closes} onChange={(e) => setCloses(e.target.value)} placeholder="04-15" /></label>
      <button className="btn-quiet py-1.5" onClick={() => save.mutate()}>Save</button>
      <button className="btn-ghost py-1.5" onClick={() => setEdit(false)}>Cancel</button>
    </span>
  );
}

function Program({ g }: { g: Grad }) {
  const qc = useQueryClient();
  const refresh = () => { qc.invalidateQueries({ queryKey: ["grads"] }); qc.invalidateQueries({ queryKey: ["dashboard"] }); };
  const prepare = useMutation({
    mutationFn: () => api.post(`/grads/${g.id}/prepare`),
    onSuccess: () => { toast.success("Preparing your resume and cover letter. They appear in IT jobs."); refresh(); },
    onError: (e: Error) => toast.error(e.message),
  });
  const status = useMutation({ mutationFn: (s: string) => api.put(`/grads/${g.id}`, { status: s }), onSuccess: refresh });
  const w = g.window;
  return (
    <li className="panel p-5">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0">
          <p className="font-display text-[16px] font-semibold">{g.name}</p>
          <p className="text-[13px] text-muted">{g.org}{g.streams ? `. ${g.streams}` : ""}</p>
        </div>
        <div className="text-right">
          {w.state === "open" && <Chip tone="purple">Closes in {w.days} days</Chip>}
          {w.state === "soon" && <Chip tone="dark">Opens in {w.days} days</Chip>}
          {w.state === "later" && <Chip tone="idle">Opens in {w.days} days</Chip>}
          {g.page_state === "open" && w.state !== "open" && <p className="mt-1 text-xs text-purple">The page says it's open</p>}
        </div>
      </div>
      <div className="mt-2 flex flex-col gap-1">
        <Dates g={g} />
        <p className={clsx("text-[13px]", g.eligibility.startsWith("Australian citizens only") ? "text-bad" : "text-muted")}>{g.eligibility}</p>
      </div>
      <div className="mt-4 flex flex-wrap items-center gap-2 border-t border-line pt-4">
        {g.job_id ? <Link href="/coach" className="btn-primary">Open your application</Link>
          : <button className="btn-primary" onClick={() => prepare.mutate()} disabled={prepare.isPending}>Prepare now</button>}
        {g.url && <a href={g.url} target="_blank" rel="noopener noreferrer" className="btn-quiet">Program page<ExternalLink size={13} /></a>}
        {g.status !== "applied" ? <button className="btn-ghost" onClick={() => status.mutate("applied")}>I applied</button>
          : <Chip tone="purple">Applied</Chip>}
        <button className="btn-ghost ml-auto" onClick={() => status.mutate("hidden")}>Hide</button>
      </div>
    </li>
  );
}

export default function GradsPage() {
  const qc = useQueryClient();
  const { data, isLoading } = useQuery({ queryKey: ["grads"], queryFn: () => api.get<Grad[]>("/grads") });
  const check = useMutation({
    mutationFn: () => api.post("/grads/check"),
    onSuccess: () => { toast("Checking each program page for open or closed"); setTimeout(() => qc.invalidateQueries({ queryKey: ["grads"] }), 30_000); },
  });
  const shown = (data ?? []).filter((g) => g.status !== "hidden");
  const groups = (["open", "soon", "later", "unknown"] as const).map((k) => ({ k, items: shown.filter((g) => g.window.state === k) }));
  return (
    <div>
      <PageHead title="Graduate programs" action={<button className="btn-quiet" onClick={() => check.mutate()} disabled={check.isPending}><RefreshCw size={14} />Check pages</button>}>
        Government, Big 4, bank and security grad intakes open on roughly the same dates each year. Two weeks before each
        one opens, LaunchPAD reminds you and prepares the resume and cover letter so you can apply on day one. Dates are
        last year's or estimates, so press a date to correct it. Program pages are checked daily.
      </PageHead>
      {isLoading ? <Loading /> : !shown.length ? <Empty>No programs. They're added when LaunchPAD starts.</Empty> : (
        <div className="flex flex-col gap-8">
          {groups.filter((g) => g.items.length).map(({ k, items }) => (
            <section key={k}>
              <h2 className="h2 mb-3 flex items-center gap-2"><CalendarClock size={16} className="text-purple" />{STATE[k]}<span className="text-sm font-normal text-muted">{items.length}</span></h2>
              <ul className="grid gap-3 xl:grid-cols-2">{items.map((g) => <Program key={g.id} g={g} />)}</ul>
            </section>
          ))}
        </div>
      )}
    </div>
  );
}
