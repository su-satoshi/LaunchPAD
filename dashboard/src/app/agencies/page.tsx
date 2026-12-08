"use client";
import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import toast from "react-hot-toast";
import { ExternalLink } from "lucide-react";
import { Chip, Empty, Loading, PageHead, Toggle } from "@/components/ui";
import { CompanyMark } from "@/components/JobRow";
import { api, type Agency } from "@/lib/api";
import { ago } from "@/lib/format";

function Card({ a }: { a: Agency }) {
  const qc = useQueryClient();
  const [consultant, setConsultant] = useState(a.consultant);
  const [email, setEmail] = useState(a.consultant_email);
  const refresh = () => { qc.invalidateQueries({ queryKey: ["agencies"] }); qc.invalidateQueries({ queryKey: ["dashboard"] }); };
  const put = useMutation({
    mutationFn: (b: Record<string, unknown>) => api.put<Agency>(`/agencies/${a.id}`, b),
    onSuccess: refresh, onError: (e: Error) => toast.error(e.message),
  });
  const update = useMutation({
    mutationFn: () => api.post<{ detail: string }>(`/agencies/${a.id}/update-now`),
    onSuccess: (r) => { toast(r.detail); refresh(); }, onError: (e: Error) => toast.error(e.message),
  });
  const registered = !!a.registered_at;
  return (
    <li className="panel flex flex-col p-5">
      <div className="flex items-start gap-3.5">
        <CompanyMark name={a.name} />
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-2">
            <p className="font-display text-[16px] font-semibold">{a.name}</p>
            {a.update_due && <Chip tone="orange">Update due</Chip>}
          </div>
          <p className="text-[13px] text-muted">{a.focus}</p>
        </div>
        {a.url && <a href={a.url} target="_blank" rel="noopener noreferrer" className="btn-quiet shrink-0">{registered ? "Open" : "Register"}<ExternalLink size={13} /></a>}
      </div>
      <div className="mt-4 grid gap-3 border-t border-line pt-4 sm:grid-cols-2">
        <span className="flex items-center justify-between gap-3 text-sm">I've registered
          <Toggle on={registered} onChange={(v) => put.mutate({ registered: v })} label="I've registered" /></span>
        <span className="flex items-center justify-between gap-3 text-sm">Watch their job board
          <Toggle on={a.watching} onChange={(v) => put.mutate({ watching: v })} label="Watch their job board" /></span>
      </div>
      {registered && (
        <div className="mt-3 flex flex-col gap-2">
          <div className="grid gap-2 sm:grid-cols-2">
            <input className="input" placeholder="Your consultant's name" aria-label="Consultant name" value={consultant} onChange={(e) => setConsultant(e.target.value)}
              onBlur={() => consultant !== a.consultant && put.mutate({ consultant })} />
            <input className="input" placeholder="Their email" aria-label="Consultant email" value={email} onChange={(e) => setEmail(e.target.value)}
              onBlur={() => email !== a.consultant_email && put.mutate({ consultant_email: email })} />
          </div>
          <div className="flex flex-wrap items-center gap-2 text-[13px] text-muted">
            <span>Update every</span>
            <select className="input w-auto py-1.5" value={a.refresh_days} aria-label="How often to update"
              onChange={(e) => put.mutate({ refresh_days: Number(e.target.value) })}>
              {[14, 21, 30, 45, 60, 90].map((d) => <option key={d} value={d}>{d} days</option>)}
            </select>
            <span>{a.last_update_at ? `Last updated ${ago(a.last_update_at)}` : "Not updated yet"}</span>
            <button className="btn-quiet ml-auto py-1.5" onClick={() => update.mutate()} disabled={update.isPending}>
              {a.consultant_email ? "Draft an update email" : "Mark as updated"}</button>
          </div>
        </div>
      )}
    </li>
  );
}

export default function AgenciesPage() {
  const { data, isLoading } = useQuery({ queryKey: ["agencies"], queryFn: () => api.get<Agency[]>("/agencies") });
  const FIRST = ["Hays", "Robert Half", "Hudson"];
  const rank = (a: Agency) => (FIRST.includes(a.name) ? FIRST.indexOf(a.name) : 9);
  const list = (data ?? []).filter((a) => a.enabled).sort((a, b) => rank(a) - rank(b) || a.name.localeCompare(b.name));
  const reg = list.filter((a) => a.registered_at).length;
  return (
    <div>
      <PageHead title="Recruitment agencies">
        Register once with each agency (on their site, in your own browser). After that LaunchPAD watches their job
        board with your other sources, and every few weeks drafts a short email to your consultant with your latest
        resume attached, so you stay at the top of their list. {reg ? `Registered with ${reg} of ${list.length}.` : ""}
      </PageHead>
      {isLoading ? <Loading /> : !list.length ? <Empty>No agencies yet.</Empty>
        : <ul className="grid gap-3 xl:grid-cols-2">{list.map((a) => <Card key={a.id} a={a} />)}</ul>}
    </div>
  );
}
