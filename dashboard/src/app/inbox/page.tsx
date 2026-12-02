"use client";
import Link from "next/link";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import toast from "react-hot-toast";
import { Empty, Loading, PageHead, Section, Status } from "@/components/ui";
import { api, type Job, type Reminder } from "@/lib/api";
import { ago, day, time } from "@/lib/format";

type Item = { id: number; sender: string; subject: string; snippet: string; received_at: string; category: string;
  company: string; job_id: number | null; suggestion: string; status: string };
const LABEL: Record<string, string> = { interview: "Interview", assessment: "Assessment", rejected: "Unsuccessful", offer: "Offer" };

export default function InboxPage() {
  const qc = useQueryClient();
  const { data, isLoading } = useQuery({ queryKey: ["inbox"], queryFn: () => api.get<{ items: Item[]; last_sync: string | null }>("/inbox") });
  const { data: reminders } = useQuery({ queryKey: ["reminders"], queryFn: () => api.get<Reminder[]>("/reminders") });
  const { data: preps } = useQuery({ queryKey: ["preps"], queryFn: () => api.get<{ id: number; job: Job; overview: string }[]>("/prep") });
  const { data: status } = useQuery({ queryKey: ["status"], queryFn: () => api.get<any>("/settings/status") });
  const refresh = () => ["inbox", "reminders", "today", "preps"].forEach((k) => qc.invalidateQueries({ queryKey: [k] }));
  const sync = useMutation({ mutationFn: () => api.post<any>("/inbox/sync"), onSuccess: (r) => { toast(r.skipped ?? `${r.new ?? 0} new emails`); refresh(); }, onError: (e: Error) => toast.error(e.message) });
  const act = useMutation({ mutationFn: ([id, a]: [number, string]) => api.post(`/inbox/${id}/${a}`), onSuccess: refresh });
  const done = useMutation({ mutationFn: (id: number) => api.post(`/reminders/${id}/done`), onSuccess: refresh });
  const pending = data?.items.filter((i) => i.status === "pending") ?? [];
  const other = data?.items.filter((i) => i.status !== "pending" && i.category !== "other").slice(0, 30) ?? [];

  return (
    <div className="max-w-3xl">
      <PageHead title="Inbox" action={status?.gmail_connected && <button className="btn-quiet" onClick={() => sync.mutate()} disabled={sync.isPending}>Check Gmail now</button>}>
        LaunchPAD reads job emails, works out what they mean, and suggests updates to your applications. Nothing
        changes until you accept. Interview invites also start an interview prep pack.
        {data?.last_sync && ` Last checked ${ago(data.last_sync)}.`}
      </PageHead>
      {status && !status.gmail_connected && (
        <Empty action={<Link className="btn-primary" href="/settings?tab=connections">Connect Gmail</Link>}>Gmail isn't connected yet.</Empty>
      )}
      <Section title="Suggested updates" className="mt-0">
        {isLoading ? <Loading /> : pending.length === 0 ? <Empty>No updates to review.</Empty> : (
          <ul className="panel">{pending.map((i) => (
            <li key={i.id} className="row items-start">
              <div className="min-w-0 flex-1">
                <p className="font-medium">{LABEL[i.suggestion] ?? i.suggestion}: {i.company || i.sender}</p>
                <p className="truncate text-sm text-slate">{i.subject}</p>
                <p className="mt-1 line-clamp-2 text-sm text-slate">{i.snippet}</p>
                {!i.job_id && <p className="mt-1 text-sm text-hold">Couldn't match this to an application.</p>}
              </div>
              <div className="flex shrink-0 gap-2">
                {i.job_id && <button className="btn-primary" onClick={() => act.mutate([i.id, "accept"])}>Accept</button>}
                <button className="btn-ghost" onClick={() => act.mutate([i.id, "dismiss"])}>Dismiss</button>
              </div>
            </li>))}
          </ul>
        )}
      </Section>
      <Section title="Reminders">
        {!reminders?.length ? <Empty>No reminders.</Empty> : (
          <ul className="panel">{reminders.map((r) => (
            <li key={r.id} className="row">
              <span className="w-24 shrink-0 text-sm text-slate">{day(r.due_at)} {time(r.due_at)}</span>
              <span className="flex-1 text-sm">{r.note}</span>
              <button className="btn-ghost" onClick={() => done.mutate(r.id)}>Done</button>
            </li>))}
          </ul>
        )}
      </Section>
      <Section title="Interview prep">
        {!preps?.length ? <Empty>Prep packs appear here when an interview or assessment comes in, or when you ask for one from an IT pack.</Empty> : (
          <ul className="panel">{preps.map((p) => (
            <li key={p.id} className="row">
              <div className="min-w-0 flex-1"><Link href={`/inbox/prep/${p.job.id}`} className="font-medium hover:underline">{p.job.title}</Link>
                <p className="truncate text-sm text-slate">{p.job.company}</p></div>
            </li>))}
          </ul>
        )}
      </Section>
      {other.length > 0 && (
        <Section title="Recent job emails">
          <ul className="panel">{other.map((i) => (
            <li key={i.id} className="row"><span className="min-w-0 flex-1 truncate text-sm">{i.subject}</span><span className="text-sm capitalize text-slate">{i.category}</span><Status status={i.status} /></li>))}
          </ul>
        </Section>
      )}
    </div>
  );
}
