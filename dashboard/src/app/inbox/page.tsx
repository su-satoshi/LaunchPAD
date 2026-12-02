"use client";
import Link from "next/link";
import { Suspense, useState } from "react";
import { useSearchParams } from "next/navigation";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import toast from "react-hot-toast";
import { ApproveAll, DraftCard, SentCard } from "@/components/Outreach";
import { Empty, Field, Loading, PageHead, Stat, Status, Tabs } from "@/components/ui";
import { api, type Outreach, type Reminder } from "@/lib/api";
import { ago, day, time } from "@/lib/format";

type Item = { id: number; sender: string; subject: string; snippet: string; received_at: string; category: string;
  company: string; job_id: number | null; suggestion: string; status: string };
type Tab = "replies" | "cold" | "write" | "reminders";
const LABEL: Record<string, string> = { interview: "Interview", assessment: "Assessment", rejected: "Unsuccessful", offer: "Offer" };

function WriteCold({ onDone }: { onDone: () => void }) {
  const [f, setF] = useState({ to: "", name: "", company: "", purpose: "" });
  const make = useMutation({
    mutationFn: () => api.post<Outreach>("/email/cold", f),
    onSuccess: () => { toast.success("Draft ready under Cold emails"); setF({ to: "", name: "", company: "", purpose: "" }); onDone(); },
    onError: (e: Error) => toast.error(e.message),
  });
  return (
    <form className="panel grid max-w-2xl gap-4 p-5 sm:grid-cols-2" onSubmit={(e) => { e.preventDefault(); make.mutate(); }}>
      <Field label="Their email"><input className="input" type="email" required value={f.to} onChange={(e) => setF({ ...f, to: e.target.value })} placeholder="jane@company.com.au" /></Field>
      <Field label="Their name" hint="Optional"><input className="input" value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} /></Field>
      <Field label="Company"><input className="input" required value={f.company} onChange={(e) => setF({ ...f, company: e.target.value })} /></Field>
      <Field label="What you're asking about"><input className="input" required value={f.purpose} onChange={(e) => setF({ ...f, purpose: e.target.value })} placeholder="graduate security roles" /></Field>
      <div className="sm:col-span-2">
        <button className="btn-primary" disabled={make.isPending}>{make.isPending ? "Writing..." : "Write the email"}</button>
        <p className="mt-2 text-xs text-muted">Written from your profile and checked for AI-sounding phrasing. Nothing is sent until you approve it. Daily limit applies.</p>
      </div>
    </form>
  );
}

function Inner() {
  const params = useSearchParams();
  const qc = useQueryClient();
  const [tab, setTab] = useState<Tab>((params.get("tab") as Tab) || "replies");
  const { data, isLoading } = useQuery({ queryKey: ["inbox"], queryFn: () => api.get<{ items: Item[]; last_sync: string | null }>("/inbox") });
  const { data: reminders } = useQuery({ queryKey: ["reminders"], queryFn: () => api.get<Reminder[]>("/reminders") });
  const { data: status } = useQuery({ queryKey: ["status"], queryFn: () => api.get<any>("/settings/status") });
  const { data: out } = useQuery({ queryKey: ["outreach", "all"], queryFn: () => api.get<Outreach[]>("/outreach"), refetchInterval: 15_000 });
  const refresh = () => ["inbox", "reminders", "dashboard", "outreach"].forEach((k) => qc.invalidateQueries({ queryKey: [k] }));
  const sync = useMutation({ mutationFn: () => api.post<any>("/inbox/sync"), onSuccess: (r) => { toast(r.skipped ?? `${r.new ?? 0} new emails`); refresh(); }, onError: (e: Error) => toast.error(e.message) });
  const act = useMutation({ mutationFn: ([id, a]: [number, string]) => api.post(`/inbox/${id}/${a}`), onSuccess: refresh });
  const done = useMutation({ mutationFn: (id: number) => api.post(`/reminders/${id}/done`), onSuccess: refresh });

  const pending = data?.items.filter((i) => i.status === "pending") ?? [];
  const recent = data?.items.filter((i) => i.status !== "pending" && i.category !== "other").slice(0, 30) ?? [];
  const mails = (out ?? []).filter((o) => o.platform === "gmail");
  const drafts = mails.filter((o) => ["draft", "failed", "approved", "sending"].includes(o.status));
  const sent = mails.filter((o) => o.status === "sent");
  const replied = sent.filter((o) => o.reply_count > 0).length;

  return (
    <div>
      <PageHead title="Email" action={status?.gmail_connected && <button className="btn-quiet" onClick={() => sync.mutate()} disabled={sync.isPending}>Check Gmail now</button>}>
        Reads your job emails, sorts them (interview, test, rejection, offer), and suggests the update to each
        application. Sends cold emails from your Gmail after you approve them, and tracks who replied.
        {data?.last_sync && ` Last checked ${ago(data.last_sync)}.`}
      </PageHead>
      {status && !status.gmail_connected && (
        <div className="mb-6"><Empty action={<Link className="btn-primary" href="/settings?tab=connections">Connect Gmail</Link>}>Gmail isn't connected yet, so nothing is read or sent.</Empty></div>
      )}
      <div className="mb-8 grid grid-cols-2 gap-3 md:grid-cols-4">
        <Stat label="Emails to confirm" value={pending.length} />
        <Stat label="Cold emails sent" value={sent.length} note="replies tracked" />
        <Stat label="Got a reply" value={replied} note={sent.length ? `${Math.round((replied / sent.length) * 100)}% reply rate` : "none sent yet"} />
        <Stat label="Waiting for approval" value={drafts.length} />
      </div>
      <Tabs value={tab} onChange={setTab} tabs={[
        { value: "replies", label: "Job emails", count: pending.length }, { value: "cold", label: "Cold emails", count: drafts.length },
        { value: "write", label: "Write a cold email" }, { value: "reminders", label: "Reminders", count: reminders?.length }]} />

      {tab === "replies" && (isLoading ? <Loading /> : (
        <div className="flex flex-col gap-6">
          {pending.length === 0 ? <Empty>No job emails to confirm.</Empty> : (
            <ul className="panel">{pending.map((i) => (
              <li key={i.id} className="row items-start">
                <div className="min-w-0 flex-1">
                  <p className="font-medium">{LABEL[i.suggestion] ?? i.suggestion}: {i.company || i.sender}</p>
                  <p className="truncate text-sm text-muted">{i.subject}</p>
                  <p className="mt-1 line-clamp-2 text-sm text-muted">{i.snippet}</p>
                  {!i.job_id && <p className="mt-1 text-sm text-bad">Couldn't match this to an application.</p>}
                </div>
                <div className="flex shrink-0 gap-2">
                  {i.job_id && <button className="btn-primary" onClick={() => act.mutate([i.id, "accept"])}>Update application</button>}
                  <button className="btn-ghost" onClick={() => act.mutate([i.id, "dismiss"])}>Dismiss</button>
                </div>
              </li>))}
            </ul>
          )}
          {recent.length > 0 && (
            <div>
              <h2 className="h2 mb-3">Recent job emails</h2>
              <ul className="panel">{recent.map((i) => (
                <li key={i.id} className="row"><span className="w-16 shrink-0 text-sm text-muted">{day(i.received_at)}</span>
                  <span className="min-w-0 flex-1 truncate text-sm">{i.subject}</span>
                  <span className="chip border-line bg-raised capitalize text-muted">{i.category}</span><Status status={i.status} /></li>))}
              </ul>
            </div>
          )}
        </div>
      ))}

      {tab === "cold" && (
        <div className="flex flex-col gap-6">
          {drafts.length > 0 && <ApproveAll items={drafts} />}
          {drafts.length > 0 && <ul className="flex flex-col gap-3">{drafts.map((o) => <DraftCard key={o.id} o={o} />)}</ul>}
          {sent.length === 0 && drafts.length === 0 ? <Empty action={<button className="btn-primary" onClick={() => setTab("write")}>Write one</button>}>No cold emails yet. They're also drafted when an IT job ad lists an email address.</Empty> : (
            sent.length > 0 && <div><h2 className="h2 mb-3">Sent</h2><ul className="flex flex-col gap-3">{sent.map((o) => <SentCard key={o.id} o={o} />)}</ul></div>
          )}
        </div>
      )}

      {tab === "write" && <WriteCold onDone={() => { refresh(); setTab("cold"); }} />}

      {tab === "reminders" && (!reminders?.length ? <Empty>No reminders. Follow-ups are added 7 days after you apply or email.</Empty> : (
        <ul className="panel">{reminders.map((r) => (
          <li key={r.id} className="row">
            <span className="w-28 shrink-0 text-sm text-muted">{day(r.due_at)} {time(r.due_at)}</span>
            <span className="flex-1 text-sm">{r.note}</span>
            {r.kind === "interview" && r.job_id && <Link className="btn-quiet" href={`/interview/${r.job_id}`}>Practise</Link>}
            <button className="btn-ghost" onClick={() => done.mutate(r.id)}>Done</button>
          </li>))}
        </ul>
      ))}
    </div>
  );
}

export default function InboxPage() {
  return <Suspense fallback={<Loading />}><Inner /></Suspense>;
}
