"use client";
import { useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import toast from "react-hot-toast";
import { undoToast } from "@/lib/undo";
import clsx from "clsx";
import { ExternalLink, MessageCircle } from "lucide-react";
import { Status } from "@/components/ui";
import { api, type Outreach } from "@/lib/api";
import { ago } from "@/lib/format";

export const SITE: Record<string, string> = { linkedin: "LinkedIn", reddit: "Reddit", x: "X", glassdoor: "Glassdoor", gmail: "Email" };
const KIND: Record<string, string> = { application_email: "Application", forum_post: "Post", forum_reply: "Reply", email: "Cold email", follow_up: "Follow-up", referral_message: "Referral message" };

function useRefresh() {
  const qc = useQueryClient();
  return () => { qc.invalidateQueries({ queryKey: ["outreach"] }); qc.invalidateQueries({ queryKey: ["dashboard"] }); qc.invalidateQueries({ queryKey: ["social"] }); };
}

// A draft waiting for approval: shows what it answers, lets you edit, then approve or dismiss.
export function DraftCard({ o }: { o: Outreach }) {
  const refresh = useRefresh();
  const qc = useQueryClient();
  const [subject, setSubject] = useState(o.subject);
  const [body, setBody] = useState(o.body);
  const [showPost, setShowPost] = useState(false);
  const changed = subject !== o.subject || body !== o.body;
  const approve = useMutation({
    mutationFn: async () => { if (changed) await api.put(`/outreach/${o.id}`, { subject, body, target: o.target }); return api.post(`/outreach/${o.id}/approve`); },
    onSuccess: () => { undoToast([o.id], o.platform === "gmail" ? "Sending from your Gmail" : `Posting on ${SITE[o.platform]}`, qc); refresh(); },
    onError: (e: Error) => toast.error(e.message),
  });
  const dismiss = useMutation({ mutationFn: () => api.post(`/outreach/${o.id}/dismiss`), onSuccess: refresh });
  const isEmail = o.platform === "gmail";
  return (
    <li className="panel p-5">
      <div className="flex flex-wrap items-center gap-2">
        <span className="chip border-ink bg-ink text-white">{SITE[o.platform] ?? o.platform}</span>
        <span className="chip border-line bg-raised text-muted">{KIND[o.kind] ?? o.kind}</span>
        {o.status !== "draft" && <Status status={o.status} />}
        <span className="ml-auto text-xs text-muted">{ago(o.created_at)}</span>
      </div>
      {isEmail ? <p className="mt-3 text-sm"><span className="text-muted">To </span><span className="font-medium">{o.target_name ? `${o.target_name} <${o.target}>` : o.target}</span></p> : (
        o.post_text ? (
          <div className="mt-3 rounded-xl bg-raised px-3.5 py-2.5 text-sm">
            <p className="flex items-center justify-between gap-2 font-medium">
              <span>Replying to {o.post_author || "a hiring post"}</span>
              {o.url && <a href={o.url} target="_blank" rel="noreferrer noopener" className="flex items-center gap-1 text-xs font-normal text-muted hover:text-purple">Open<ExternalLink size={12} /></a>}
            </p>
            <p className={clsx("mt-1 whitespace-pre-line text-muted", !showPost && "line-clamp-3")}>{o.post_text}</p>
            {o.post_text.length > 220 && <button className="mt-1 text-xs font-medium text-purple" onClick={() => setShowPost(!showPost)}>{showPost ? "Less" : "More"}</button>}
          </div>
        ) : o.target && <p className="mt-3 text-sm text-muted">{o.platform === "reddit" && !o.target.startsWith("http") ? `r/${o.target}` : o.target}</p>
      )}
      {o.source_note && <p className="mt-2 text-xs text-muted">Why: {o.source_note}</p>}
      {(isEmail || o.kind === "forum_post") && <input className="input mt-3" value={subject} onChange={(e) => setSubject(e.target.value)} aria-label="Subject or title" />}
      <textarea className="input mt-3 min-h-[120px]" value={body} onChange={(e) => setBody(e.target.value)} aria-label="Message" />
      {o.platform === "x" && <p className={clsx("mt-1 text-xs", body.length > 280 ? "text-bad" : "text-muted")}>{body.length}/280</p>}
      {o.status === "failed" && o.result && <p className="mt-2 text-sm text-bad">{o.result}</p>}
      <div className="mt-3 flex flex-wrap gap-2">
        <button className="btn-primary" onClick={() => approve.mutate()} disabled={approve.isPending || ["approved", "sending"].includes(o.status)}>
          {isEmail ? "Approve and send" : "Approve and post"}
        </button>
        <button className="btn-ghost" onClick={() => dismiss.mutate()}>Dismiss</button>
      </div>
    </li>
  );
}

// Something already sent or posted, with the replies it got.
export function SentCard({ o }: { o: Outreach }) {
  const refresh = useRefresh();
  const [open, setOpen] = useState(o.new_replies > 0);
  const seen = useMutation({ mutationFn: () => api.post(`/outreach/${o.id}/seen`), onSuccess: refresh });
  const toggle = () => { setOpen(!open); if (!open && o.new_replies) seen.mutate(); };
  return (
    <li className="panel">
      <button className="flex w-full items-start gap-3 p-5 text-left" onClick={toggle} aria-expanded={open}>
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-2">
            <span className="chip border-ink bg-ink text-white">{SITE[o.platform] ?? o.platform}</span>
            <span className="chip border-line bg-raised text-muted">{KIND[o.kind] ?? o.kind}</span>
            {o.auto && <span className="chip border-tintline bg-tint text-purpledark">Autopilot</span>}
            <span className="text-xs text-muted">{ago(o.sent_at)}</span>
          </div>
          <p className="mt-2 truncate font-medium">{o.platform === "gmail" ? `${o.subject} - ${o.target_name || o.target}` : (o.post_author ? `To ${o.post_author}: ` : "") + (o.subject || o.body.slice(0, 80))}</p>
          <p className="mt-0.5 line-clamp-2 text-sm text-muted">{o.body}</p>
        </div>
        <span className={clsx("flex shrink-0 items-center gap-1.5 rounded-full px-2.5 py-1 text-xs font-semibold",
          o.new_replies ? "bg-purple text-white" : o.reply_count ? "bg-tint text-purpledark" : "bg-raised text-muted")}>
          <MessageCircle size={13} />{o.new_replies ? `${o.new_replies} new` : o.reply_count ? `${o.reply_count}` : "No reply yet"}
        </span>
      </button>
      {open && (
        <div className="border-t border-line px-5 pb-5 pt-4">
          {o.replies.length === 0 ? <p className="text-sm text-muted">No replies yet. Checked {o.checked_at ? ago(o.checked_at) : "soon"}.</p> : (
            <ul className="space-y-2.5">
              {o.replies.map((r, i) => (
                <li key={i} className="rounded-xl bg-raised px-3.5 py-2.5 text-sm">
                  <p className="font-medium">{r.author || "Someone"}</p>
                  <p className="mt-0.5 whitespace-pre-line text-muted">{r.text}</p>
                </li>
              ))}
            </ul>
          )}
          <div className="mt-3 flex flex-wrap gap-2">
            {o.url && <a className="btn-quiet" href={o.url} target="_blank" rel="noreferrer noopener"><ExternalLink size={14} />Open on {SITE[o.platform]}</a>}
            {o.platform !== "gmail" && o.reply_count > 0 && <span className="self-center text-xs text-muted">Suggested answers are in To approve.</span>}
          </div>
        </div>
      )}
    </li>
  );
}

// Approve every draft in a list at once (each still waits 30 seconds, with Undo).
export function ApproveAll({ items }: { items: Outreach[] }) {
  const qc = useQueryClient();
  const ids = items.filter((o) => ["draft", "failed"].includes(o.status)).map((o) => o.id);
  const go = useMutation({
    mutationFn: () => api.post<{ approved: number[] }>("/outreach/approve-batch", { ids }),
    onSuccess: (r) => {
      undoToast(r.approved, `${r.approved.length} going out`, qc);
      qc.invalidateQueries({ queryKey: ["outreach"] }); qc.invalidateQueries({ queryKey: ["dashboard"] });
    },
    onError: (e: Error) => toast.error(e.message),
  });
  if (ids.length < 2) return null;
  return (
    <div className="mb-3 flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-line bg-raised px-4 py-3">
      <p className="text-sm text-muted">{ids.length} drafts. Read them first, then send them together.</p>
      <button className="btn-dark" onClick={() => go.mutate()} disabled={go.isPending}>Approve all {ids.length}</button>
    </div>
  );
}
