"use client";
import { Suspense, useState } from "react";
import { useSearchParams } from "next/navigation";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import toast from "react-hot-toast";
import { ExternalLink, Image as ImageIcon } from "lucide-react";
import { Empty, LaneSwitch, Loading, PageHead, Status, Tabs } from "@/components/ui";
import FindJobs from "@/components/FindJobs";
import { SearchProgress } from "@/components/Search";
import { useLanes } from "@/lib/hooks";
import { api, type QueueItem } from "@/lib/api";
import { day, jobType, pay, time } from "@/lib/format";

type Tab = "today" | "needs" | "history";

function Answers({ item, onDone }: { item: QueueItem; onDone: () => void }) {
  const [vals, setVals] = useState<Record<string, string>>({});
  const save = useMutation({
    mutationFn: () => api.post(`/runner/items/${item.id}/answers`, { answers: vals }),
    onSuccess: () => { toast.success("Saved to your answers. Retrying in a couple of minutes."); onDone(); },
    onError: (e: Error) => toast.error(e.message),
  });
  return (
    <form className="mt-4 space-y-3" onSubmit={(e) => { e.preventDefault(); save.mutate(); }}>
      <p className="text-sm text-muted">Your answers are saved, so LaunchPAD won't ask again.</p>
      {item.unanswered.map((u) => (
        <label key={u.label} className="block">
          <span className="text-sm font-medium">{u.label}</span>
          {u.options.length > 0 ? (
            <select className="input mt-1.5" value={vals[u.label] ?? ""} onChange={(e) => setVals({ ...vals, [u.label]: e.target.value })}>
              <option value="">Choose…</option>
              {u.options.map((o) => <option key={o}>{o}</option>)}
            </select>
          ) : (
            <input className="input mt-1.5" value={vals[u.label] ?? ""} onChange={(e) => setVals({ ...vals, [u.label]: e.target.value })} />
          )}
        </label>
      ))}
      <button className="btn-primary" disabled={save.isPending || Object.values(vals).every((v) => !v)}>Save answers and retry</button>
    </form>
  );
}

function ItemRow({ q, open, onToggle }: { q: QueueItem; open: boolean; onToggle: () => void }) {
  const qc = useQueryClient();
  const refresh = () => { qc.invalidateQueries({ queryKey: ["queue"] }); qc.invalidateQueries({ queryKey: ["today"] }); };
  const act = useMutation({
    mutationFn: (path: string) => api.post<{ detail?: string }>(`/runner/items/${q.id}/${path}`),
    onSuccess: (r, path) => {
      toast(r.detail ?? ({ run: "Applying now", submitted: "Marked as applied", skip: "Skipped" } as Record<string, string>)[path] ?? "Done");
      refresh();
    },
    onError: (e: Error) => toast.error(e.message),
  });
  const j = q.job;
  return (
    <li className="border-b border-line last:border-b-0">
      <button className="flex w-full items-center gap-4 px-5 py-3.5 text-left hover:bg-raised" onClick={onToggle} aria-expanded={open}>
        <span className="w-14 shrink-0 text-sm tabular-nums text-muted">{q.status === "planned" ? time(q.planned_for) : day(q.planned_for)}</span>
        <span className="min-w-0 flex-1">
          <span className="block truncate font-medium">{j.title}</span>
          <span className="block truncate text-sm text-muted">
            {[j.company, j.location, jobType(j.job_type), pay(j)].filter(Boolean).join(", ")}
          </span>
        </span>
        <Status status={q.status} />
      </button>
      {open && (
        <div className="border-t border-line bg-raised/60 px-5 py-4 sm:pl-[92px]">
          {q.message && <p className="text-sm">{q.message}</p>}
          {j.reasons.length > 0 && <p className="mt-1 text-sm text-muted">Why it fits: {j.reasons.join("; ")}</p>}
          {j.route_note && <p className="mt-1 text-sm text-muted">How: {q.mode === "email" ? `by email to ${j.route_email}` : j.route_note}{j.source && `. Found on ${j.source}.`}</p>}
          <div className="mt-3 flex flex-wrap gap-2">
            {j.url && <a className="btn-quiet" href={j.url} target="_blank" rel="noreferrer noopener"><ExternalLink size={14} />Job ad</a>}
            {j.route_url && <a className="btn-quiet" href={j.route_url} target="_blank" rel="noreferrer noopener"><ExternalLink size={14} />Company page</a>}
            {q.mode === "email" && q.status === "needs_you" && <a className="btn-primary" href="/inbox?tab=cold">Approve the email</a>}
            {q.has_screenshot && <a className="btn-quiet" href={`/api/files/screenshot/${q.id}`} target="_blank" rel="noreferrer"><ImageIcon size={14} />Screenshot</a>}
            {q.status === "planned" && <button className="btn-primary" onClick={() => act.mutate("run")}>Apply now</button>}
            {q.status === "needs_you" && ["captcha", "login"].includes(q.blocker) && (
              <a className="btn-primary" href="/checks">Solve in Human check</a>
            )}
            {q.status === "needs_you" && q.unanswered.length === 0 && !["captcha", "login"].includes(q.blocker) && (
              <button className="btn-primary" onClick={() => act.mutate("open")}>Open prefilled form</button>
            )}
            {["needs_you", "failed", "filled_dry_run"].includes(q.status) && (
              <button className="btn-quiet" onClick={() => act.mutate("submitted")}>I submitted it</button>
            )}
            {!["applied", "skipped"].includes(q.status) && <button className="btn-ghost" onClick={() => act.mutate("skip")}>Skip</button>}
          </div>
          {q.status === "needs_you" && q.unanswered.length > 0 && <Answers item={q} onDone={refresh} />}
          {q.filled.length > 0 && <p className="mt-3 text-xs text-muted">Filled: {q.filled.join(", ")}</p>}
        </div>
      )}
    </li>
  );
}

function Inner() {
  const params = useSearchParams();
  const [tab, setTab] = useState<Tab>((params.get("tab") as Tab) || "today");
  const [open, setOpen] = useState<number | null>(Number(params.get("item")) || null);
  const qc = useQueryClient();
  const query = tab === "today" ? "?days=1" : tab === "needs" ? "?status=needs_you&days=30" : "?days=30&status=applied,filled_dry_run,failed,skipped";
  const { data, isLoading } = useQuery({ queryKey: ["queue", tab], queryFn: () => api.get<QueueItem[]>(`/runner/queue${query}`), refetchInterval: 20_000 });
  const plan = useMutation({
    mutationFn: () => api.post<{ planned: number; target: number }>("/runner/plan"),
    onSuccess: (r) => { toast(r.planned ? `Planned ${r.planned} more for today` : "Today's plan is already full, or nothing new qualifies"); qc.invalidateQueries({ queryKey: ["queue"] }); },
  });
  const { lanes, set } = useLanes();
  const items = (data ?? []).slice().sort((a, b) => tab === "today" ? a.planned_for.localeCompare(b.planned_for) : b.planned_for.localeCompare(a.planned_for));

  return (
    <div>
      <PageHead title="Auto-apply"
        action={<>
          <LaneSwitch name="Auto-apply" on={lanes.runner} onChange={(v) => set({ runner: v })} />
          <button className="btn-quiet" onClick={() => plan.mutate()} disabled={plan.isPending || !lanes.runner}>Top up today's plan</button>
        </>}>
        Applies to part-time, casual and IT volunteer jobs for you, spread through the day. At most one a day and
        three a week per company. CAPTCHAs and sign-ins go to Human check.
      </PageHead>
      <SearchProgress />
      <Tabs value={tab} onChange={(v) => { setTab(v); setOpen(null); }}
        tabs={[{ value: "today", label: "Today" }, { value: "needs", label: "Waiting for you" }, { value: "history", label: "Last 30 days" }]} />
      {isLoading ? <Loading /> : items.length === 0 ? (
        <Empty action={tab === "today" ? <FindJobs /> : undefined}>{tab === "needs" ? "Nothing is waiting for you." : tab === "today" ? "Nothing planned today yet. Plans fill after each search." : "No applications in the last 30 days."}</Empty>
      ) : (
        <ul className="panel">{items.map((q) => <ItemRow key={q.id} q={q} open={open === q.id} onToggle={() => setOpen(open === q.id ? null : q.id)} />)}</ul>
      )}
    </div>
  );
}

export default function ApplicationsPage() {
  return <Suspense fallback={<Loading />}><Inner /></Suspense>;
}
