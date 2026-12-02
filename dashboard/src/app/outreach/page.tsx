"use client";
import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import toast from "react-hot-toast";
import { Empty, Field, Loading, PageHead, Section, Status, Tabs } from "@/components/ui";
import { api, type Outreach } from "@/lib/api";
import { ago } from "@/lib/format";

const KIND: Record<string, string> = { email: "Email", forum_post: "Post", forum_reply: "Reply to a thread", follow_up: "Follow-up email", referral_message: "Referral message" };
const PLACE: Record<string, string> = { gmail: "Gmail", reddit: "Reddit", linkedin: "LinkedIn", glassdoor: "Glassdoor" };

function Draft({ o }: { o: Outreach }) {
  const qc = useQueryClient();
  const [subject, setSubject] = useState(o.subject);
  const [body, setBody] = useState(o.body);
  const [target, setTarget] = useState(o.target);
  const changed = subject !== o.subject || body !== o.body || target !== o.target;
  const refresh = () => { qc.invalidateQueries({ queryKey: ["outreach"] }); qc.invalidateQueries({ queryKey: ["today"] }); };
  const save = useMutation({ mutationFn: () => api.put(`/outreach/${o.id}`, { subject, body, target }), onSuccess: () => { toast.success("Saved"); refresh(); } });
  const approve = useMutation({
    mutationFn: async () => { if (changed) await api.put(`/outreach/${o.id}`, { subject, body, target }); return api.post(`/outreach/${o.id}/approve`); },
    onSuccess: () => { toast(o.platform === "gmail" ? "Sending" : `Posting on ${PLACE[o.platform]}: a Chrome window opens on your Mac`); refresh(); },
    onError: (e: Error) => toast.error(e.message),
  });
  const dismiss = useMutation({ mutationFn: () => api.post(`/outreach/${o.id}/dismiss`), onSuccess: refresh });
  const editable = ["draft", "failed"].includes(o.status);
  const isThread = o.kind === "forum_reply";
  return (
    <article className="panel p-5">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="text-sm"><span className="font-medium">{KIND[o.kind] ?? o.kind}</span>
          <span className="text-slate"> on {PLACE[o.platform] ?? o.platform}{o.source_note && `, ${o.source_note}`}, {ago(o.created_at)}</span></p>
        <Status status={o.status} />
      </div>
      {o.result && o.status === "failed" && <p className="mt-2 text-sm text-hold">{o.result}</p>}
      <div className="mt-4 space-y-3">
        {isThread ? (
          <p className="text-sm">Thread: <a className="underline" href={o.target} target="_blank" rel="noreferrer noopener">{o.subject}</a></p>
        ) : (
          <div className="grid gap-3 sm:grid-cols-2">
            <Field label={o.platform === "gmail" ? "To" : o.platform === "reddit" ? "Subreddit" : "Where"}>
              <input className="input" value={target} onChange={(e) => setTarget(e.target.value)} disabled={!editable} />
            </Field>
            <Field label={o.platform === "gmail" ? "Subject" : "Title"}>
              <input className="input" value={subject} onChange={(e) => setSubject(e.target.value)} disabled={!editable} />
            </Field>
          </div>
        )}
        <textarea className="input min-h-[180px] leading-relaxed" value={body} onChange={(e) => setBody(e.target.value)} disabled={!editable} />
      </div>
      {editable && (
        <div className="mt-3 flex flex-wrap gap-2">
          <button className="btn-primary" onClick={() => approve.mutate()} disabled={approve.isPending}>
            {o.platform === "gmail" ? "Approve and send" : "Approve and post"}
          </button>
          {changed && <button className="btn-quiet" onClick={() => save.mutate()}>Save changes</button>}
          <button className="btn-ghost" onClick={() => dismiss.mutate()}>Dismiss</button>
        </div>
      )}
      {o.status === "posted" && o.result && <a className="mt-3 inline-block text-sm underline" href={o.result} target="_blank" rel="noreferrer noopener">View the post</a>}
    </article>
  );
}

export default function OutreachPage() {
  const [tab, setTab] = useState<"draft" | "done">("draft");
  const [platform, setPlatform] = useState("reddit");
  const [target, setTarget] = useState("");
  const qc = useQueryClient();
  const { data, isLoading } = useQuery({ queryKey: ["outreach", tab], queryFn: () => api.get<Outreach[]>(`/outreach?status=${tab === "draft" ? "draft,failed,approved,sending" : "sent,posted,dismissed"}`), refetchInterval: 10_000 });
  const newPost = useMutation({
    mutationFn: () => api.post("/outreach/forum-post", { platform, target }),
    onSuccess: () => { toast.success("Draft ready below"); qc.invalidateQueries({ queryKey: ["outreach"] }); },
    onError: (e: Error) => toast.error(e.message),
  });
  const threads = useMutation({
    mutationFn: () => api.post<{ drafted: number }>("/outreach/find-referral-threads"),
    onSuccess: (r) => { toast(r.drafted ? `Drafted ${r.drafted} replies` : "No new threads that fit"); qc.invalidateQueries({ queryKey: ["outreach"] }); },
    onError: (e: Error) => toast.error(e.message),
  });
  return (
    <div className="max-w-3xl">
      <PageHead title="Outreach">
        Emails to employers, posts asking for referrals, and replies to hiring threads. Everything starts as a
        draft and goes out only when you approve it. Emails are capped each day, and each community gets at most one
        post every few weeks.
      </PageHead>
      <Section title="Ask for referrals" className="mt-0">
        <div className="panel flex flex-wrap items-end gap-3 p-5">
          <Field label="Where">
            <select className="input w-40" value={platform} onChange={(e) => setPlatform(e.target.value)}>
              <option value="reddit">Reddit</option><option value="linkedin">LinkedIn</option><option value="glassdoor">Glassdoor</option>
            </select>
          </Field>
          {platform === "reddit" && <Field label="Subreddit"><input className="input w-48" placeholder="e.g. MelbourneJobs" value={target} onChange={(e) => setTarget(e.target.value)} /></Field>}
          <button className="btn-primary" onClick={() => newPost.mutate()} disabled={newPost.isPending || (platform === "reddit" && !target)}>
            {newPost.isPending ? "Writing…" : "Draft a post"}
          </button>
          <button className="btn-quiet" onClick={() => threads.mutate()} disabled={threads.isPending}>
            {threads.isPending ? "Looking…" : "Find hiring threads"}
          </button>
        </div>
      </Section>
      <Section title="Drafts and history">
        <Tabs value={tab} onChange={setTab} tabs={[{ value: "draft", label: "To approve" }, { value: "done", label: "Sent and posted" }]} />
        {isLoading ? <Loading /> : !data?.length ? <Empty>{tab === "draft" ? "No drafts waiting." : "Nothing sent yet."}</Empty> : (
          <div className="space-y-4">{data.map((o) => <Draft key={o.id + o.status} o={o} />)}</div>
        )}
      </Section>
    </div>
  );
}
