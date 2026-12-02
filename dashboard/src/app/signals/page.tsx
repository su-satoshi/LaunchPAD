"use client";
import Link from "next/link";
import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import toast from "react-hot-toast";
import { ExternalLink, Radar } from "lucide-react";
import { Chip, Empty, Loading, PageHead, Tabs } from "@/components/ui";
import { CompanyMark } from "@/components/JobRow";
import { api, type Signal } from "@/lib/api";
import { ago } from "@/lib/format";

const KIND: Record<string, string> = {
  funding: "Raised money", office: "New office", acquisition: "Acquisition", expansion: "Expanding", hiring: "Hiring push",
  contract: "Big contract", other: "News",
};

function Row({ s }: { s: Signal }) {
  const qc = useQueryClient();
  const [email, setEmail] = useState(s.email);
  const refresh = () => { qc.invalidateQueries({ queryKey: ["signals"] }); qc.invalidateQueries({ queryKey: ["dashboard"] }); };
  const draft = useMutation({
    mutationFn: () => api.post<Signal>(`/signals/${s.id}/email`, { email }),
    onSuccess: () => { toast.success("Cold email drafted. Approve it in Email."); refresh(); },
    onError: (e: Error) => toast.error(e.message),
  });
  const dismiss = useMutation({ mutationFn: () => api.post(`/signals/${s.id}/dismiss`), onSuccess: refresh });
  return (
    <li className="panel p-5">
      <div className="flex items-start gap-3.5">
        <CompanyMark name={s.company} />
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-2">
            <p className="font-display text-[16px] font-semibold">{s.company}</p>
            <Chip tone="soft">{KIND[s.kind] ?? s.kind}</Chip>
            <span className="text-xs text-muted">Fit {s.score}/10</span>
            {s.published_at && <span className="text-xs text-muted">{ago(s.published_at)}</span>}
          </div>
          <p className="mt-1 text-sm">{s.title}</p>
          {s.why && <p className="mt-1.5 text-[13px] text-muted">{s.why}</p>}
          <div className="mt-2 flex flex-wrap gap-x-4 gap-y-1 text-[13px]">
            {s.url && <a href={s.url} target="_blank" rel="noopener noreferrer" className="flex items-center gap-1 text-muted hover:text-purple">{s.source || "Article"}<ExternalLink size={12} /></a>}
            {s.careers_url && <a href={s.careers_url} target="_blank" rel="noopener noreferrer" className="flex items-center gap-1 text-muted hover:text-purple">Careers page<ExternalLink size={12} /></a>}
            {s.status === "watching" && <span className="text-muted">Watching their job board for new roles</span>}
          </div>
        </div>
      </div>
      {s.status !== "dismissed" && (
        <div className="mt-4 flex flex-wrap items-center gap-2 border-t border-line pt-4">
          {s.outreach_id || s.status === "drafted" ? (
            <Link href="/inbox?tab=cold" className="btn-primary">Review the cold email</Link>
          ) : (
            <>
              <label className="sr-only" htmlFor={`e${s.id}`}>Email to write to</label>
              <input id={`e${s.id}`} className="input max-w-[280px]" placeholder={s.domain ? `careers@${s.domain}` : "careers@company.com.au"}
                value={email} onChange={(e) => setEmail(e.target.value)} />
              <button className="btn-primary" onClick={() => draft.mutate()} disabled={draft.isPending}>
                {draft.isPending ? "Writing..." : "Draft cold email"}</button>
            </>
          )}
          <button className="btn-ghost ml-auto" onClick={() => dismiss.mutate()}>Not interested</button>
        </div>
      )}
    </li>
  );
}

export default function SignalsPage() {
  const qc = useQueryClient();
  const [tab, setTab] = useState<"new" | "all">("new");
  const { data, isLoading } = useQuery({ queryKey: ["signals"], queryFn: () => api.get<Signal[]>("/signals"), refetchInterval: 30_000 });
  const scan = useMutation({
    mutationFn: () => api.post("/signals/scan"),
    onSuccess: () => { toast("Reading the news. New signals show up here in a minute or two."); setTimeout(() => qc.invalidateQueries({ queryKey: ["signals"] }), 60_000); },
  });
  const open = (data ?? []).filter((s) => s.status !== "dismissed");
  const list = tab === "new" ? open : data ?? [];
  return (
    <div>
      <PageHead title="Hiring signals" action={<button className="btn-quiet" onClick={() => scan.mutate()} disabled={scan.isPending}><Radar size={14} />Scan the news</button>}>
        Companies that just raised money, opened an office, bought another company or announced growth usually hire in the
        next 2 to 8 weeks, before the ad goes up. LaunchPAD reads Australian business news twice a day, scores each story
        for you, finds the company's careers page and mailbox, and drafts a cold email for the strong ones.
      </PageHead>
      <Tabs value={tab} onChange={setTab} tabs={[{ value: "new", label: "To act on", count: open.length }, { value: "all", label: "All" }]} />
      {isLoading ? <Loading /> : !list.length ? (
        <Empty action={<button className="btn-primary" onClick={() => scan.mutate()}>Scan now</button>}>No signals yet. The first scan runs within 12 hours, or start one now.</Empty>
      ) : <ul className="flex flex-col gap-3">{list.map((s) => <Row key={s.id} s={s} />)}</ul>}
    </div>
  );
}
