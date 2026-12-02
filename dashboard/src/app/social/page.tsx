"use client";
import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import toast from "react-hot-toast";
import { RefreshCw, Search } from "lucide-react";
import { ApproveAll, DraftCard, SentCard, SITE } from "@/components/Outreach";
import { Empty, Loading, PageHead, Tabs, Toggle } from "@/components/ui";
import { api, type Outreach, type SiteStats } from "@/lib/api";
import { usePrefs } from "@/lib/hooks";

const SITES = ["linkedin", "reddit", "x", "glassdoor"] as const;
const LOGIN: Record<string, string> = {
  linkedin: "https://www.linkedin.com/login", reddit: "https://www.reddit.com/login", x: "https://x.com/login",
  glassdoor: "https://www.glassdoor.com.au/profile/login_input.htm",
};
type Tab = "approve" | "replies" | "posted" | "write";

function SiteCard({ k, s, prefs }: { k: (typeof SITES)[number]; s?: SiteStats; prefs: any }) {
  const qc = useQueryClient();
  const social = prefs.social;
  const save = useMutation({
    mutationFn: (next: any) => api.put("/settings/preferences", { ...prefs, social: next }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["prefs"] }), onError: (e: Error) => toast.error(e.message),
  });
  const scan = useMutation({
    mutationFn: () => api.post(`/social/scan/${k}`),
    onSuccess: () => { toast(`Looking for hiring posts on ${SITE[k]}. Drafts appear in To approve.`); setTimeout(() => qc.invalidateQueries({ queryKey: ["outreach"] }), 20000); },
    onError: (e: Error) => toast.error(e.message),
  });
  const login = useMutation({
    mutationFn: () => api.post<{ detail: string }>("/settings/login", { url: LOGIN[k] }),
    onSuccess: (r) => toast(r.detail, { duration: 6000 }), onError: (e: Error) => toast.error(e.message),
  });
  const on = !!social.platforms[k];
  const auto = !!social.autopilot[k];
  const set = (path: "platforms" | "autopilot", v: boolean) => save.mutate({ ...social, [path]: { ...social[path], [k]: v } });
  return (
    <div className="panel flex min-w-0 flex-col p-5">
      <div className="flex items-center justify-between gap-3">
        <h2 className="h2">{SITE[k]}</h2>
        <Toggle on={on} onChange={(v) => set("platforms", v)} label={`Use ${SITE[k]}`} />
      </div>
      <p className="mt-1 text-sm text-muted">{s ? `${s.sent} sent, ${s.replies} repl${s.replies === 1 ? "y" : "ies"}${s.reply_rate !== null ? `, ${s.reply_rate}% answered` : ""}` : "-"}</p>
      <div className="mt-4 flex items-center justify-between gap-3 rounded-xl bg-raised px-3.5 py-2.5">
        <span className="text-sm"><span className="font-medium">Autopilot</span>
          <span className="block text-xs text-muted">{auto ? `Posts up to ${social.daily_cap[k]} a day without asking (${s?.auto_today ?? 0} today)` : "Every message waits for you"}</span></span>
        <Toggle on={auto} disabled={!on} onChange={(v) => {
          if (v && (k === "linkedin" || k === "x") && !window.confirm(`${SITE[k]} can restrict accounts it thinks are automated. Autopilot posts at most ${social.daily_cap[k]} a day, spaced out. Turn it on?`)) return;
          set("autopilot", v);
        }} label={`Autopilot on ${SITE[k]}`} />
      </div>
      <div className="mt-4 flex flex-wrap gap-2">
        <button className="btn-quiet" onClick={() => scan.mutate()} disabled={!on || scan.isPending}><Search size={14} />Find hiring posts</button>
        <button className="btn-ghost" onClick={() => login.mutate()}>Sign in</button>
      </div>
    </div>
  );
}

function Write() {
  const qc = useQueryClient();
  const [platform, setPlatform] = useState("linkedin");
  const [target, setTarget] = useState("");
  const make = useMutation({
    mutationFn: () => api.post("/outreach/forum-post", { platform, target }),
    onSuccess: () => { toast.success("Draft ready in To approve"); qc.invalidateQueries({ queryKey: ["outreach"] }); },
    onError: (e: Error) => toast.error(e.message),
  });
  return (
    <div className="panel max-w-2xl p-5">
      <h2 className="h2">Ask for referrals</h2>
      <p className="mt-1 text-sm text-muted">Writes an "open to work" post from your profile. On Reddit it reads the community's rules first and posts at most once every few weeks per community.</p>
      <div className="mt-4 flex flex-wrap items-end gap-3">
        <label className="text-sm font-medium">Where
          <select className="input mt-1.5 w-44" value={platform} onChange={(e) => setPlatform(e.target.value)}>
            {SITES.map((s) => <option key={s} value={s}>{SITE[s]}</option>)}
          </select></label>
        {platform === "reddit" && <label className="text-sm font-medium">Subreddit
          <input className="input mt-1.5 w-52" placeholder="MelbourneJobs" value={target} onChange={(e) => setTarget(e.target.value)} /></label>}
        <button className="btn-primary" onClick={() => make.mutate()} disabled={make.isPending || (platform === "reddit" && !target)}>{make.isPending ? "Writing..." : "Write the post"}</button>
      </div>
    </div>
  );
}

export default function SocialPage() {
  const qc = useQueryClient();
  const [tab, setTab] = useState<Tab>("approve");
  const prefs = usePrefs();
  const stats = useQuery({ queryKey: ["social"], queryFn: () => api.get<Record<string, SiteStats>>("/social/summary"), refetchInterval: 30_000 });
  const all = useQuery({ queryKey: ["outreach", "all"], queryFn: () => api.get<Outreach[]>("/outreach"), refetchInterval: 15_000 });
  const check = useMutation({
    mutationFn: () => api.post("/social/check-replies"),
    onSuccess: () => { toast("Checking for replies"); setTimeout(() => qc.invalidateQueries({ queryKey: ["outreach"] }), 15000); },
  });
  const items = (all.data ?? []).filter((o) => o.platform !== "gmail");
  const drafts = items.filter((o) => ["draft", "failed", "approved", "sending"].includes(o.status));
  const posted = items.filter((o) => ["sent", "posted"].includes(o.status));
  const replied = posted.filter((o) => o.reply_count > 0).sort((a, b) => b.new_replies - a.new_replies || (b.last_reply_at ?? "").localeCompare(a.last_reply_at ?? ""));
  const newReplies = posted.reduce((n, o) => n + o.new_replies, 0);

  return (
    <div>
      <PageHead title="Social" action={<button className="btn-quiet" onClick={() => check.mutate()} disabled={check.isPending}><RefreshCw size={14} />Check for replies</button>}>
        Finds hiring and referral posts on LinkedIn, Reddit, X and Glassdoor, writes a reply from your profile, posts it
        once you approve (or by itself on autopilot), and tracks every reply. Uses the sites you're signed in to in the LaunchPAD browser.
      </PageHead>
      {prefs.data && (
        <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
          {SITES.map((k) => <SiteCard key={k} k={k} s={stats.data?.[k]} prefs={prefs.data} />)}
        </div>
      )}
      <div className="mt-8">
        <Tabs value={tab} onChange={setTab} tabs={[
          { value: "approve", label: "To approve", count: drafts.length }, { value: "replies", label: "Replies", count: newReplies },
          { value: "posted", label: "Posted" }, { value: "write", label: "New post" }]} />
      </div>
      {all.isLoading ? <Loading /> : tab === "write" ? <Write /> : (() => {
        const list = tab === "approve" ? drafts : tab === "replies" ? replied : posted;
        if (!list.length) return <Empty>{tab === "approve" ? "Nothing to approve. Use Find hiring posts, or wait for the next scan (every 6 hours)." : tab === "replies" ? "No replies yet. Replies are checked every 2 hours." : "Nothing posted yet."}</Empty>;
        return <>{tab === "approve" && <ApproveAll items={list} />}<ul className="flex flex-col gap-3">{list.map((o) => tab === "approve" ? <DraftCard key={o.id} o={o} /> : <SentCard key={o.id} o={o} />)}</ul></>;
      })()}
    </div>
  );
}
