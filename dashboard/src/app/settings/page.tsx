"use client";
import { Suspense, useEffect, useState } from "react";
import { useSearchParams } from "next/navigation";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import toast from "react-hot-toast";
import { Plus, Trash2 } from "lucide-react";
import { Field, Loading, PageHead, Section, Tabs } from "@/components/ui";
import { api } from "@/lib/api";
import { ago } from "@/lib/format";

type Tab = "profile" | "preferences" | "sources" | "connections";

// ── Profile ─────────────────────────────────────────────────────────────────
function ProfileTab() {
  const qc = useQueryClient();
  const { data } = useQuery({ queryKey: ["profile"], queryFn: () => api.get<any>("/settings/profile") });
  const [m, setM] = useState<any>(null);
  const [raw, setRaw] = useState("");
  const [advanced, setAdvanced] = useState(false);
  useEffect(() => { if (data) { setM(data.master); setRaw(JSON.stringify(data.master, null, 2)); } }, [data]);
  const upload = useMutation({ mutationFn: (f: File) => api.upload<any>("/settings/resume", f),
    onSuccess: (r) => { toast.success(`Resume read (${r.chars} characters)`); qc.invalidateQueries({ queryKey: ["profile"] }); },
    onError: (e: Error) => toast.error(e.message) });
  const build = useMutation({ mutationFn: () => api.post<any>("/settings/profile/build"),
    onSuccess: () => { toast.success("Profile built from your resume. Check it below."); qc.invalidateQueries({ queryKey: ["profile"] }); qc.invalidateQueries({ queryKey: ["today"] }); },
    onError: (e: Error) => toast.error(e.message) });
  const save = useMutation({ mutationFn: (master: any) => api.put("/settings/profile", { master }),
    onSuccess: () => { toast.success("Profile saved"); qc.invalidateQueries({ queryKey: ["profile"] }); qc.invalidateQueries({ queryKey: ["today"] }); },
    onError: (e: Error) => toast.error(e.message) });
  if (!m) return <Loading />;
  const set = (k: string, v: any) => setM({ ...m, [k]: v });
  const answers: [string, string][] = Object.entries(m.answers ?? {});

  return (
    <div className="max-w-3xl">
      <Section title="Your resume" className="mt-0" note={data.resume_filename ? `Current: ${data.resume_filename}` : "PDF, DOCX or text"}>
        <div className="panel flex flex-wrap items-center gap-3 p-5">
          <label className="btn-quiet cursor-pointer">Upload resume
            <input type="file" accept=".pdf,.docx,.txt,.md" className="sr-only" onChange={(e) => e.target.files?.[0] && upload.mutate(e.target.files[0])} />
          </label>
          <button className="btn-primary" onClick={() => build.mutate()} disabled={!data.has_resume_text || build.isPending}>
            {build.isPending ? "Building, about a minute…" : "Build my profile from it"}
          </button>
          <span className="text-sm text-slate">Your answers and links are kept when you rebuild.</span>
        </div>
      </Section>

      <Section title="About you" note="Every resume, letter and form answer is written from this, and only this.">
        <div className="panel grid gap-4 p-5 sm:grid-cols-2">
          {[["name", "Full name"], ["email", "Email"], ["phone", "Phone"], ["location", "Location"],
            ["work_rights", "Work rights"], ["availability", "Availability"]].map(([k, l]) => (
            <Field key={k} label={l}><input className="input" value={m[k] ?? ""} onChange={(e) => set(k, e.target.value)} /></Field>
          ))}
          {[["linkedin", "LinkedIn URL"], ["github", "GitHub URL"], ["portfolio", "Portfolio URL"]].map(([k, l]) => (
            <Field key={k} label={l}><input className="input" value={m.links?.[k] ?? ""} onChange={(e) => set("links", { ...m.links, [k]: e.target.value })} /></Field>
          ))}
          <div className="sm:col-span-2"><Field label="Summary"><textarea className="input min-h-[90px]" value={m.summary ?? ""} onChange={(e) => set("summary", e.target.value)} /></Field></div>
        </div>
        {m.experience?.length > 0 && (
          <ul className="panel mt-4">{m.experience.map((e: any, i: number) => (
            <li key={i} className="row items-start text-sm"><div className="flex-1"><p className="font-medium">{e.title}, {e.company}</p>
              <p className="text-slate">{e.start} to {e.end || "present"}{e.tags?.length ? `. Used for: ${e.tags.join(", ")}` : ""}</p></div></li>))}</ul>
        )}
      </Section>

      <Section title="Your writing voice" note="Paste two or three messages or paragraphs you wrote yourself. Every letter, email and post is rewritten to sound like you, not like AI.">
        <textarea className="input min-h-[120px] leading-relaxed" placeholder="e.g. a LinkedIn message or email you sent recently"
          value={m.writing_sample ?? ""} onChange={(e) => set("writing_sample", e.target.value)} />
      </Section>

      <Section title="Answers to application questions" note="The Runner uses these for form questions. Anything it can't answer here, it asks you, then saves your reply.">
        <ul className="panel">
          {answers.map(([q, a], i) => (
            <li key={i} className="row items-start">
              <input className="input flex-[3]" value={q} onChange={(e) => {
                const next = Object.fromEntries(answers.map(([k, v], j) => (j === i ? [e.target.value, v] : [k, v])));
                set("answers", next);
              }} />
              <input className="input flex-[2]" placeholder="Your answer" value={a} onChange={(e) => set("answers", { ...m.answers, [q]: e.target.value })} />
              <button className="btn-ghost px-2" aria-label="Remove" onClick={() => { const n = { ...m.answers }; delete n[q]; set("answers", n); }}><Trash2 size={15} /></button>
            </li>
          ))}
        </ul>
        <button className="btn-ghost mt-2" onClick={() => set("answers", { ...m.answers, "New question": "" })}><Plus size={15} />Add a question</button>
      </Section>

      <div className="mt-8 flex flex-wrap items-center gap-3">
        <button className="btn-primary" onClick={() => save.mutate(advanced ? JSON.parse(raw) : m)} disabled={save.isPending}>Save profile</button>
        <button className="btn-ghost" onClick={() => setAdvanced(!advanced)}>{advanced ? "Hide" : "Edit everything"} (experience, skills, certificates)</button>
      </div>
      {advanced && <textarea className="input mt-3 min-h-[420px] font-[ui-monospace,monospace] text-xs" value={raw} onChange={(e) => setRaw(e.target.value)} spellCheck={false} />}
    </div>
  );
}

// ── Preferences ─────────────────────────────────────────────────────────────
function Num({ label, value, onChange, hint, step = 1 }: { label: string; value: number; onChange: (n: number) => void; hint?: string; step?: number }) {
  return <Field label={label} hint={hint}><input type="number" step={step} className="input w-32" value={value} onChange={(e) => onChange(Number(e.target.value))} /></Field>;
}

function PreferencesTab() {
  const qc = useQueryClient();
  const { data } = useQuery({ queryKey: ["prefs"], queryFn: () => api.get<any>("/settings/preferences") });
  const [p, setP] = useState<any>(null);
  useEffect(() => { if (data) setP(data); }, [data]);
  const save = useMutation({ mutationFn: () => api.put("/settings/preferences", p),
    onSuccess: () => { toast.success("Preferences saved"); qc.invalidateQueries({ queryKey: ["prefs"] }); }, onError: (e: Error) => toast.error(e.message) });
  if (!p) return <Loading />;
  const upd = (path: string[], v: any) => {
    const next = structuredClone(p);
    let o = next;
    path.slice(0, -1).forEach((k) => (o = o[k]));
    o[path[path.length - 1]] = v;
    setP(next);
  };
  const list = (v: string) => v.split(",").map((s) => s.trim()).filter(Boolean);

  return (
    <div className="max-w-3xl">
      <Section title="What to look for" className="mt-0" note="Each kind of work goes to a lane: the Runner applies for you, the Coach prepares IT roles for you to review.">
        <ul className="panel">{p.categories.map((c: any, i: number) => (
          <li key={c.key} className="row">
            <input type="checkbox" className="h-4 w-4 accent-[#16213A]" checked={c.enabled} onChange={(e) => upd(["categories", String(i), "enabled"], e.target.checked)} aria-label={c.label} />
            <div className="min-w-0 flex-1"><p className="font-medium">{c.label}</p>
              <p className="truncate text-sm text-slate">Searches: {c.queries.join(", ")}</p></div>
            <span className="text-sm text-slate">{c.lane === "runner" ? "Runner applies" : "Coach prepares"}</span>
          </li>))}</ul>
      </Section>

      <Section title="Where and how much">
        <div className="panel grid gap-5 p-5 sm:grid-cols-2">
          <Field label="Places" hint="Comma separated"><input className="input" value={p.locations.join(", ")} onChange={(e) => upd(["locations"], list(e.target.value))} /></Field>
          <Num label="Minimum pay for non-IT roles ($/hr)" value={p.pay.min_hourly_non_it} step={0.5} onChange={(n) => upd(["pay", "min_hourly_non_it"], n)} hint="IT roles and volunteering have no pay rule" />
          <label className="flex items-center gap-2 text-sm"><input type="checkbox" className="h-4 w-4 accent-[#16213A]" checked={p.pay.casual_unknown_pay_ok} onChange={(e) => upd(["pay", "casual_unknown_pay_ok"], e.target.checked)} />Keep casual roles that don't state pay (award casual rates clear $30/hr)</label>
          <label className="flex items-center gap-2 text-sm"><input type="checkbox" className="h-4 w-4 accent-[#16213A]" checked={p.remote_ok} onChange={(e) => upd(["remote_ok"], e.target.checked)} />Include remote roles</label>
          <div className="sm:col-span-2"><Field label="Never apply when the ad mentions" hint="Comma separated"><input className="input" value={p.exclude_keywords.join(", ")} onChange={(e) => upd(["exclude_keywords"], list(e.target.value))} /></Field></div>
        </div>
      </Section>

      <Section title="Runner pace" note="Applications go out spread through your window, never in a burst.">
        <div className="panel grid gap-5 p-5 sm:grid-cols-3">
          <Num label="Daily target" value={p.runner.daily_target} onChange={(n) => upd(["runner", "daily_target"], n)} />
          <Num label="Start hour" value={p.runner.window_start} onChange={(n) => upd(["runner", "window_start"], n)} />
          <Num label="End hour" value={p.runner.window_end} onChange={(n) => upd(["runner", "window_end"], n)} />
          <Num label="Per company, per week" value={p.runner.company_weekly_cap} onChange={(n) => upd(["runner", "company_weekly_cap"], n)} />
          <Num label="Most per hour" value={p.runner.max_per_hour} onChange={(n) => upd(["runner", "max_per_hour"], n)} />
          <Num label="Forms for you, per day" value={p.runner.max_assisted_per_day} onChange={(n) => upd(["runner", "max_assisted_per_day"], n)} hint="LinkedIn, Seek, Workday" />
          <Num label="Minimum fit (0 to 1)" value={p.runner.min_score} step={0.05} onChange={(n) => upd(["runner", "min_score"], n)} />
          <Num label="Ignore ads older than (days)" value={p.runner.max_job_age_days} onChange={(n) => upd(["runner", "max_job_age_days"], n)} />
          <label className="flex items-center gap-2 self-end text-sm"><input type="checkbox" className="h-4 w-4 accent-[#16213A]" checked={p.runner.adaptive} onChange={(e) => upd(["runner", "adaptive"], e.target.checked)} />Adjust the target weekly from results</label>
        </div>
      </Section>

      <Section title="IT coach">
        <div className="panel grid gap-5 p-5 sm:grid-cols-3">
          <Num label="Packs per day" value={p.coach.daily_packs} onChange={(n) => upd(["coach", "daily_packs"], n)} />
          <Num label="Minimum fit (0 to 1)" value={p.coach.min_score} step={0.05} onChange={(n) => upd(["coach", "min_score"], n)} />
          <Num label="Most years of experience asked" value={p.coach.max_years_required} onChange={(n) => upd(["coach", "max_years_required"], n)} />
          <div className="sm:col-span-3"><Field label="Subreddits for referral posts and hiring threads" hint="Comma separated, without r/">
            <input className="input" value={p.forums.subreddits.join(", ")} onChange={(e) => upd(["forums", "subreddits"], list(e.target.value))} /></Field></div>
        </div>
      </Section>
      <button className="btn-primary mt-8" onClick={() => save.mutate()} disabled={save.isPending}>Save preferences</button>
    </div>
  );
}

// ── Sources ─────────────────────────────────────────────────────────────────
const MODE_HELP: Record<string, string> = { auto: "Runner applies", assisted: "You press Submit", search: "Find only", off: "Off" };

function SourcesTab() {
  const qc = useQueryClient();
  const { data } = useQuery({ queryKey: ["dirs"], queryFn: () => api.get<any[]>("/settings/directories") });
  const [name, setName] = useState("");
  const [url, setUrl] = useState("");
  const refresh = () => qc.invalidateQueries({ queryKey: ["dirs"] });
  const upd = useMutation({ mutationFn: ([id, body]: [number, any]) => api.put(`/settings/directories/${id}`, body), onSuccess: refresh, onError: (e: Error) => toast.error(e.message) });
  const del = useMutation({ mutationFn: (id: number) => api.del(`/settings/directories/${id}`), onSuccess: refresh });
  const add = useMutation({ mutationFn: () => api.post<any>("/settings/directories", { name, url }),
    onSuccess: (d) => { toast.success(d.kind === "ats" ? `Found their ${d.config.ats} job feed` : "Added as a page to read"); setName(""); setUrl(""); refresh(); },
    onError: (e: Error) => toast.error(e.message) });
  if (!data) return <Loading />;
  const boards = data.filter((d) => d.kind !== "platform");
  const platforms = data.filter((d) => d.kind === "platform");
  return (
    <div className="max-w-4xl">
      <Section title="Where LaunchPAD looks" className="mt-0" note="LinkedIn, Seek and Indeed don't allow automated applying, so the most they can be is 'You press Submit'.">
        <ul className="panel">{boards.map((d) => (
          <li key={d.id} className="row flex-wrap">
            <input type="checkbox" className="h-4 w-4 accent-[#16213A]" checked={d.enabled} onChange={(e) => upd.mutate([d.id, { enabled: e.target.checked }])} aria-label={`Use ${d.name}`} />
            <div className="min-w-0 flex-1">
              <p className="font-medium">{d.name}</p>
              <p className="truncate text-sm text-slate">{d.notes || d.kind}{d.last_run_at && `, ${d.last_count} new ${ago(d.last_run_at)}`}</p>
              {d.last_error && <p className="truncate text-sm text-hold">Last run: {d.last_error}</p>}
            </div>
            <select className="input w-44" value={d.mode} onChange={(e) => upd.mutate([d.id, { mode: e.target.value }])}>
              {["auto", "assisted", "search", "off"].map((m) => <option key={m} value={m}>{MODE_HELP[m]}</option>)}
            </select>
            {d.kind === "ats" && <button className="btn-ghost px-2" aria-label="Remove" onClick={() => del.mutate(d.id)}><Trash2 size={15} /></button>}
          </li>))}</ul>
      </Section>
      <Section title="Add a company" note="Paste its careers page. LaunchPAD recognises Greenhouse, Lever, SmartRecruiters, Ashby, Workable and Workday and reads their job feed directly.">
        <form className="panel flex flex-wrap items-end gap-3 p-5" onSubmit={(e) => { e.preventDefault(); add.mutate(); }}>
          <Field label="Company"><input className="input w-48" value={name} onChange={(e) => setName(e.target.value)} placeholder="JB Hi-Fi" /></Field>
          <div className="min-w-[260px] flex-1"><Field label="Careers page URL"><input className="input" value={url} onChange={(e) => setUrl(e.target.value)} placeholder="https://…" /></Field></div>
          <button className="btn-primary" disabled={!name || !url || add.isPending}>Add</button>
        </form>
      </Section>
      {platforms.length > 0 && (
        <Section title="Sign up once" note="Data-annotation platforms take one sign-up, not daily applications.">
          <ul className="panel">{platforms.map((d) => (
            <li key={d.id} className="row"><span className="flex-1 font-medium">{d.name}</span>
              <a className="text-sm underline" href={d.config.url} target="_blank" rel="noreferrer noopener">Open sign-up</a></li>))}</ul>
        </Section>
      )}
    </div>
  );
}

// ── Connections ─────────────────────────────────────────────────────────────
const SIGN_INS = [["LinkedIn", "https://www.linkedin.com/login"], ["Seek", "https://www.seek.com.au/oauth/login"],
  ["Indeed", "https://secure.indeed.com/auth"], ["Reddit", "https://old.reddit.com/login"], ["Glassdoor", "https://www.glassdoor.com.au/profile/login_input.htm"]];

function ConnectionsTab() {
  const qc = useQueryClient();
  const { data: s } = useQuery({ queryKey: ["status"], queryFn: () => api.get<any>("/settings/status"), refetchInterval: 10_000 });
  const gmail = useMutation({ mutationFn: () => api.post<{ url: string }>("/settings/gmail/connect"),
    onSuccess: (r) => { window.open(r.url, "_blank", "noopener"); toast("Finish signing in in the new tab"); }, onError: (e: Error) => toast.error(e.message) });
  const login = useMutation({ mutationFn: (url: string) => api.post<any>("/settings/login", { url }), onSuccess: (r) => toast(r.detail), onError: (e: Error) => toast.error(e.message) });
  const alert = useMutation({ mutationFn: () => api.post<any>("/settings/test-alert"), onSuccess: (r) => toast(r.sent ? "Sent. Check your phone." : "Set NTFY_URL in .env first") });
  const mode = useMutation({ mutationFn: (m: string) => api.put("/settings/runner-mode", { mode: m }),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ["status"] }); qc.invalidateQueries({ queryKey: ["today"] }); } });
  if (!s) return <Loading />;
  const live = s.runner_mode === "live";
  return (
    <div className="max-w-3xl">
      <Section title="Runner mode" className="mt-0">
        <div className="panel flex flex-wrap items-center justify-between gap-4 p-5">
          <div className="max-w-md text-sm">
            <p className="font-medium">{live ? "Live: the Runner submits applications" : "Practice: the Runner fills forms but never presses Submit"}</p>
            <p className="mt-1 text-slate">{live ? "Switch back to practice any time." : "Check a few practice screenshots in Applications, then go live."}</p>
          </div>
          <button className={live ? "btn-quiet" : "btn bg-runway text-ink hover:bg-[#ffc83a]"} onClick={() => mode.mutate(live ? "dry_run" : "live")}>
            {live ? "Switch to practice" : "Go live"}
          </button>
        </div>
      </Section>
      <Section title="Connections">
        <ul className="panel text-sm">
          <li className="row"><span className="w-40 shrink-0 font-medium">AI</span>
            <span className="flex-1 text-slate">{s.anthropic_key ? `Connected. Fast work on ${s.models.fast}, writing on ${s.models.write}. Monthly cap $${s.budget_usd}.` : "Add ANTHROPIC_API_KEY to the .env file, then restart."}</span></li>
          <li className="row"><span className="w-40 shrink-0 font-medium">Gmail</span>
            <span className="flex-1 text-slate">{s.gmail_connected ? "Connected" : s.gmail_credentials_file ? "Ready to connect" : "Add gmail_credentials.json first (see the setup guide)"}</span>
            {!s.gmail_connected && s.gmail_credentials_file && <button className="btn-primary" onClick={() => gmail.mutate()}>Connect Gmail</button>}</li>
          <li className="row"><span className="w-40 shrink-0 font-medium">Phone alerts</span>
            <span className="flex-1 text-slate">{s.ntfy ? "Set up" : "Add NTFY_URL to .env and subscribe in the ntfy app"}</span>
            <button className="btn-quiet" onClick={() => alert.mutate()}>Send a test</button></li>
          <li className="row"><span className="w-40 shrink-0 font-medium">Browser</span>
            <span className="flex-1 text-slate">{s.browser.profile_exists ? "LaunchPAD Chrome profile ready" : "Created the first time you sign in below"}{s.browser.stagehand_installed ? ", smart browsing on" : ""}</span></li>
        </ul>
      </Section>
      <Section title="Sign in once" note="Opens the LaunchPAD Chrome window on your Mac. Sign in, then close the window. LaunchPAD never sees your password.">
        <div className="flex flex-wrap gap-2">{SIGN_INS.map(([n, u]) => (
          <button key={n} className="btn-quiet" onClick={() => login.mutate(u)} disabled={login.isPending}>{n}</button>))}</div>
      </Section>
    </div>
  );
}

function Inner() {
  const params = useSearchParams();
  const [tab, setTab] = useState<Tab>((params.get("tab") as Tab) || "profile");
  return (
    <div>
      <PageHead title="Settings" />
      <Tabs value={tab} onChange={setTab} tabs={[{ value: "profile", label: "Profile" }, { value: "preferences", label: "Preferences" },
        { value: "sources", label: "Job sites" }, { value: "connections", label: "Connections" }]} />
      {tab === "profile" && <ProfileTab />}
      {tab === "preferences" && <PreferencesTab />}
      {tab === "sources" && <SourcesTab />}
      {tab === "connections" && <ConnectionsTab />}
    </div>
  );
}

export default function SettingsPage() {
  return <Suspense fallback={<Loading />}><Inner /></Suspense>;
}
