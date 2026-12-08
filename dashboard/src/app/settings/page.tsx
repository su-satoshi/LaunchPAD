"use client";
import Link from "next/link";
import { Suspense, useEffect, useState } from "react";
import SaveBar from "@/components/SaveBar";
import { useSearchParams } from "next/navigation";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import toast from "react-hot-toast";
import { Check, ChevronDown, Circle, Loader2, Plus, Rocket, Trash2, X } from "lucide-react";
import clsx from "clsx";
import { Empty, Field, Loading, PageHead, Section, Tabs, Toggle } from "@/components/ui";
import { api } from "@/lib/api";
import { ago } from "@/lib/format";
import { useLanes } from "@/lib/hooks";
import { useAuth } from "@/components/AuthGate";

type Tab = "profile" | "preferences" | "sources" | "connections" | "security";

// ── Optimise and start ──────────────────────────────────────────────────────
const STEPS: [string, string][] = [["profile", "Read your profile"], ["optimise", "Optimise wording and keywords"], ["lanes", "Switch on what you chose"],
  ["search", "Search the job sites"], ["plan", "Plan today's applications"], ["packs", "Prepare IT jobs"]];

function Kickoff({ beforeStart, ready }: { beforeStart: () => Promise<unknown>; ready: boolean }) {
  const qc = useQueryClient();
  const [lanes, setLanes] = useState({ runner: true, coach: true });
  const { data: k } = useQuery({ queryKey: ["kickoff"], queryFn: () => api.get<any>("/settings/kickoff"),
    refetchInterval: (q) => ((q.state.data as any)?.running ? 2500 : false) });
  const start = useMutation({
    mutationFn: async () => { await beforeStart(); return api.post("/settings/profile/start", lanes); },
    onSuccess: () => { toast("Started. Each step shows below."); qc.invalidateQueries({ queryKey: ["kickoff"] }); },
    onError: (e: Error) => toast.error(e.message),
  });
  const undo = useMutation({ mutationFn: () => api.post("/settings/profile/undo-optimise"),
    onSuccess: () => { toast.success("Previous profile restored"); qc.invalidateQueries({ queryKey: ["profile"] }); qc.invalidateQueries({ queryKey: ["kickoff"] }); },
    onError: (e: Error) => toast.error(e.message) });
  const steps = k?.steps;
  return (
    <section className="rounded-3xl bg-ink p-6 text-white">
      <div className="flex flex-wrap items-start justify-between gap-5">
        <div className="max-w-md">
          <h2 className="font-display text-[22px] font-semibold">Optimise and start applying</h2>
          <p className="mt-1.5 text-sm text-white/65">Tightens your summary, bullets and keywords (facts only, nothing invented, and you can undo it),
            then searches, plans today's applications and prepares your IT jobs.</p>
        </div>
        <div className="flex flex-col gap-2">
          {([["runner", "Auto-apply part-time and casual"], ["coach", "Prepare IT jobs"]] as const).map(([key, l]) => (
            <label key={key} className="flex items-center justify-between gap-5 text-sm">{l}
              <Toggle on={lanes[key]} onChange={(v) => setLanes({ ...lanes, [key]: v })} label={l} /></label>
          ))}
        </div>
      </div>
      <div className="mt-5 flex flex-wrap items-center gap-2.5">
        <button className="btn bg-purple text-white hover:bg-[#7C3AED]" onClick={() => start.mutate()} disabled={!ready || k?.running || start.isPending}>
          <Rocket size={15} />{k?.running ? "Working..." : "Optimise and start"}</button>
        {k?.can_undo && !k?.running && <button className="btn border border-white/20 text-white hover:bg-white/10" onClick={() => undo.mutate()}>Undo optimising</button>}
        {!ready && <span className="text-sm text-white/60">Add your name, email and experience first (or upload a resume).</span>}
      </div>
      {steps && (
        <ol className="mt-5 grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
          {STEPS.map(([key, label]) => {
            const st = steps[key] ?? { state: "waiting" };
            return (
              <li key={key} className="flex items-start gap-2.5 rounded-xl border border-white/10 px-3 py-2.5 text-sm">
                {st.state === "done" ? <Check size={16} className="mt-0.5 shrink-0 text-purplesoft" /> : st.state === "running" ? <Loader2 size={16} className="mt-0.5 shrink-0 animate-spin text-white" />
                  : st.state === "failed" ? <X size={16} className="mt-0.5 shrink-0 text-[#FF8FA3]" /> : <Circle size={16} className="mt-0.5 shrink-0 text-white/30" />}
                <span><span className={clsx(st.state === "waiting" ? "text-white/50" : "text-white")}>{label}</span>
                  {st.detail && <span className="block text-xs text-white/55">{st.detail}</span>}</span>
              </li>
            );
          })}
        </ol>
      )}
    </section>
  );
}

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
      <Kickoff ready={!!(m.name && m.email && (m.experience?.length || m.education?.length)) || !!data.has_resume_text}
        beforeStart={() => api.put("/settings/profile", { master: m })} />
      <Section title="Your resume" note={data.resume_filename ? `Current: ${data.resume_filename}` : "PDF, DOCX or text"}>
        <div className="panel flex flex-wrap items-center gap-3 p-5">
          <label className="btn-quiet cursor-pointer">Upload resume
            <input type="file" accept=".pdf,.docx,.txt,.md" className="sr-only" onChange={(e) => e.target.files?.[0] && upload.mutate(e.target.files[0])} />
          </label>
          <button className="btn-primary" onClick={() => build.mutate()} disabled={!data.has_resume_text || build.isPending}>
            {build.isPending ? "Building, about a minute…" : "Build my profile from it"}
          </button>
          <span className="text-sm text-muted">Your answers and links are kept when you rebuild.</span>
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
              <p className="text-muted">{e.start} to {e.end || "present"}{e.tags?.length ? `. Used for: ${e.tags.join(", ")}` : ""}</p></div></li>))}</ul>
        )}
      </Section>

      <Section title="Your writing voice" note="Paste two or three messages or paragraphs you wrote yourself. Every letter, email and post is rewritten to sound like you, not like AI.">
        <textarea className="input min-h-[120px] leading-relaxed" placeholder="e.g. a LinkedIn message or email you sent recently"
          value={m.writing_sample ?? ""} onChange={(e) => set("writing_sample", e.target.value)} />
      </Section>

      <Section title="Answers to application questions" note="LaunchPAD uses these to fill in application forms. Anything it can't answer here, it asks you, then saves your reply.">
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
        <button className="btn-ghost" onClick={() => setAdvanced(!advanced)}>{advanced ? "Hide" : "Edit everything"} (experience, skills, certificates)</button>
      </div>
      {advanced && <textarea className="input mt-3 min-h-[420px] font-[ui-monospace,monospace] text-xs" value={raw} onChange={(e) => setRaw(e.target.value)} spellCheck={false} />}
      <SaveBar label="Save profile" saving={save.isPending}
        dirty={advanced ? raw !== JSON.stringify(data.master, null, 2) : JSON.stringify(m) !== JSON.stringify(data.master)}
        onReset={() => { setM(data.master); setRaw(JSON.stringify(data.master, null, 2)); }}
        onSave={() => { try { save.mutate(advanced ? JSON.parse(raw) : m); } catch { toast.error("That text isn't valid JSON. Check the brackets and commas."); } }} />
    </div>
  );
}

// ── Preferences ─────────────────────────────────────────────────────────────
function Num({ label, value, onChange, hint, step = 1 }: { label: string; value: number; onChange: (n: number) => void; hint?: string; step?: number }) {
  return <Field label={label} hint={hint}><input type="number" step={step} className="input w-32" value={value} onChange={(e) => onChange(Number(e.target.value))} /></Field>;
}

// Editable list of short phrases (job titles, search terms, places)
function Chips({ value, onChange, placeholder, lower }: { value: string[]; onChange: (v: string[]) => void; placeholder: string; lower?: boolean }) {
  const [add, setAdd] = useState("");
  const push = () => {
    const parts = add.split(",").map((x) => (lower ? x.trim().toLowerCase() : x.trim())).filter((x) => x && !value.includes(x));
    if (parts.length) onChange([...value, ...parts]);
    setAdd("");
  };
  return (
    <div>
      <ul className="flex flex-wrap gap-1.5">
        {value.map((v) => (
          <li key={v} className="flex items-center gap-1 rounded-full border border-tintline bg-tint py-0.5 pl-3 pr-1 text-sm text-purpledark">{v}
            <button type="button" className="rounded-full p-0.5 hover:bg-white" onClick={() => onChange(value.filter((x) => x !== v))} aria-label={`Remove ${v}`}><X size={12} /></button></li>
        ))}
        {value.length === 0 && <li className="text-sm text-muted">None yet</li>}
      </ul>
      <div className="mt-2 flex gap-2">
        <input className="input max-w-sm" placeholder={placeholder} value={add} onChange={(e) => setAdd(e.target.value)}
          onKeyDown={(e) => { if (e.key === "Enter") { e.preventDefault(); push(); } }} />
        <button type="button" className="btn-quiet" onClick={push}><Plus size={14} />Add</button>
      </div>
    </div>
  );
}

const VARIANTS: [string, string][] = [["it", "IT and security"], ["retail", "Customer-facing"], ["warehouse", "Warehouse"], ["design", "Design"], ["annotation", "Data and AI"]];

function newGroup(cats: any[]) {
  let n = cats.length + 1;
  while (cats.some((c) => c.key === `custom_${n}`)) n++;
  return { key: `custom_${n}`, label: "New group", lane: "runner", enabled: true, variant: "retail", titles: [], queries: [], _open: true };
}

function Group({ c, onChange, onRemove }: { c: any; onChange: (c: any) => void; onRemove: () => void }) {
  const [open, setOpen] = useState(!!c._open);
  const set = (k: string, v: any) => onChange({ ...c, [k]: v });
  return (
    <li className="border-b border-line last:border-b-0">
      <div className="flex items-center gap-4 px-5 py-3.5">
        <Toggle on={c.enabled} onChange={(v) => set("enabled", v)} label={`Look for ${c.label}`} />
        <button type="button" className="min-w-0 flex-1 text-left" onClick={() => setOpen(!open)} aria-expanded={open}>
          <p className="font-medium">{c.label}</p>
          <p className="truncate text-sm text-muted">{c.titles.length} job titles, {c.queries.length} searches</p>
        </button>
        <span className={clsx("chip", c.lane === "runner" ? "border-ink bg-ink text-white" : "border-tintline bg-tint text-purpledark")}>
          {c.lane === "runner" ? "Applied for you" : "You apply"}</span>
        <button type="button" className="btn-ghost px-2" onClick={() => setOpen(!open)} aria-label={open ? "Close" : "Open"}>
          <ChevronDown size={16} className={clsx("transition-transform", open && "rotate-180")} /></button>
      </div>
      {open && (
        <div className="grid gap-5 border-t border-line bg-raised/50 px-5 py-5">
          <div className="grid gap-4 sm:grid-cols-3">
            <Field label="Name"><input className="input" value={c.label} onChange={(e) => set("label", e.target.value)} /></Field>
            <Field label="Who applies">
              <select className="input" value={c.lane} onChange={(e) => set("lane", e.target.value)}>
                <option value="runner">Applied for you (Auto-apply)</option><option value="coach">You apply (IT jobs)</option>
              </select></Field>
            <Field label="Resume to send">
              <select className="input" value={c.variant ?? "retail"} onChange={(e) => set("variant", e.target.value)}>
                {VARIANTS.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
              </select></Field>
          </div>
          <Field label="Job titles it matches" hint="A job joins this group when its title contains one of these. Be specific: 'night fill' rather than 'night'.">
            <Chips value={c.titles} onChange={(v) => set("titles", v)} placeholder="e.g. stock replenishment, night fill" lower />
          </Field>
          <Field label="Searches typed into job sites" hint="What LaunchPAD searches Seek, LinkedIn, Indeed and the rest for. Each search runs on every site, so 3 to 8 is plenty.">
            <Chips value={c.queries} onChange={(v) => set("queries", v)} placeholder="e.g. casual night fill" />
          </Field>
          <div><button type="button" className="btn-ghost text-bad" onClick={() => { if (window.confirm(`Remove ${c.label}?`)) onRemove(); }}><Trash2 size={14} />Remove group</button></div>
        </div>
      )}
    </li>
  );
}

function Places({ value, onChange }: { value: string[]; onChange: (v: string[]) => void }) {
  const [add, setAdd] = useState("");
  const push = () => { const v = add.trim().toLowerCase(); if (v && !value.includes(v)) onChange([...value, v]); setAdd(""); };
  return (
    <div>
      <ul className="flex flex-wrap gap-2">
        {value.map((v) => (
          <li key={v} className="flex items-center gap-1 rounded-full border border-tintline bg-tint py-1 pl-3 pr-1.5 text-sm capitalize text-purpledark">{v}
            <button className="rounded-full p-0.5 hover:bg-white" onClick={() => onChange(value.filter((x) => x !== v))} aria-label={`Remove ${v}`}><X size={13} /></button></li>
        ))}
      </ul>
      <form className="mt-3 flex gap-2" onSubmit={(e) => { e.preventDefault(); push(); }}>
        <input className="input max-w-xs" placeholder="Add a suburb, city or state" value={add} onChange={(e) => setAdd(e.target.value)} />
        <button className="btn-quiet"><Plus size={14} />Add</button>
      </form>
    </div>
  );
}

function PreferencesTab() {
  const qc = useQueryClient();
  const { lanes, set: setLane } = useLanes();
  const { data } = useQuery({ queryKey: ["prefs"], queryFn: () => api.get<any>("/settings/preferences") });
  const [p, setP] = useState<any>(null);
  useEffect(() => { if (data) setP(data); }, [data]);
  const save = useMutation({ mutationFn: () => api.put("/settings/preferences", { ...p, categories: p.categories.map(({ _open, ...c }: any) => c) }),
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
      <Section title="On or off" className="mt-0" note="Switch either side off any time. Planned applications go back to the pool.">
        <div className="panel grid gap-3 p-5 sm:grid-cols-2">
          {([["runner", "Auto-apply", "Part-time and casual, non-IT, plus IT volunteering. Applied for you."], ["coach", "IT jobs", "Part-time to full-time, grad and internships. Tailored, you apply."]] as const).map(([k, n, note]) => (
            <label key={k} className="flex items-start justify-between gap-4 rounded-xl bg-raised p-4">
              <span><span className="block font-medium">{n}</span><span className="mt-0.5 block text-sm text-muted">{note}</span></span>
              <Toggle on={lanes[k]} onChange={(v) => { setLane({ [k]: v }); upd(["lanes", k], v); }} label={`${n} on or off`} />
            </label>
          ))}
        </div>
      </Section>

      <Section title="What to look for" note="Open a group to see exactly which job titles it matches and what it searches for. Add your own roles or a whole new group."
        action={<button className="btn-quiet" onClick={() => setP({ ...p, categories: [...p.categories, newGroup(p.categories)] })}><Plus size={14} />Add a group</button>}>
        <ul className="panel">{p.categories.map((c: any, i: number) => (
          <Group key={c.key} c={c} onChange={(next) => { const cats = [...p.categories]; cats[i] = next; setP({ ...p, categories: cats }); }}
            onRemove={() => setP({ ...p, categories: p.categories.filter((_: any, j: number) => j !== i) })} />
        ))}</ul>
        <p className="mt-2 text-xs text-muted">Changes apply from the next search, once saved.</p>
      </Section>

      <Section title="Where" note="Jobs outside these places are left out (remote roles too, unless you include them).">
        <div className="panel p-5">
          <Places value={p.locations} onChange={(v) => upd(["locations"], v)} />
          <label className="mt-4 flex items-center gap-2 text-sm"><input type="checkbox" className="h-4 w-4 accent-[#6C2BD9]" checked={p.remote_ok} onChange={(e) => upd(["remote_ok"], e.target.checked)} />Include remote roles</label>
        </div>
      </Section>

      <Section title="Pay range" note="Per hour. Annual salaries are converted. 0 means no limit.">
        <div className="panel grid gap-5 p-5 sm:grid-cols-3">
          <Num label="Auto-apply minimum ($/hr)" value={p.pay.min_hourly_non_it} step={0.5} onChange={(n) => upd(["pay", "min_hourly_non_it"], n)} hint="Volunteering has no pay rule" />
          <Num label="IT jobs minimum ($/hr)" value={p.pay.min_hourly_it ?? 0} step={0.5} onChange={(n) => upd(["pay", "min_hourly_it"], n)} hint="0 = any pay" />
          <Num label="Maximum ($/hr)" value={p.pay.max_hourly ?? 0} step={1} onChange={(n) => upd(["pay", "max_hourly"], n)} hint="Leaves out senior roles. 0 = none" />
          <label className="flex items-center gap-2 text-sm sm:col-span-3"><input type="checkbox" className="h-4 w-4 accent-[#6C2BD9]" checked={p.pay.casual_unknown_pay_ok} onChange={(e) => upd(["pay", "casual_unknown_pay_ok"], e.target.checked)} />Keep casual roles that don't state pay (award casual rates clear $30/hr)</label>
          <div className="sm:col-span-3"><Field label="Never apply when the ad mentions" hint="Comma separated"><input className="input" value={p.exclude_keywords.join(", ")} onChange={(e) => upd(["exclude_keywords"], list(e.target.value))} /></Field></div>
        </div>
      </Section>

      <Section title="How fast to apply" note="Applications go out spread through your window, never in a burst.">
        <div className="panel grid gap-5 p-5 sm:grid-cols-3">
          <Num label="Applications per day" value={p.runner.daily_target} onChange={(n) => upd(["runner", "daily_target"], n)} />
          <Num label="Start hour" value={p.runner.window_start} onChange={(n) => upd(["runner", "window_start"], n)} />
          <Num label="End hour" value={p.runner.window_end} onChange={(n) => upd(["runner", "window_end"], n)} />
          <Num label="Per company, per week" value={p.runner.company_weekly_cap} onChange={(n) => upd(["runner", "company_weekly_cap"], n)} />
          <Num label="Most per hour" value={p.runner.max_per_hour} onChange={(n) => upd(["runner", "max_per_hour"], n)} />
          <Num label="Forms for you, per day" value={p.runner.max_assisted_per_day} onChange={(n) => upd(["runner", "max_assisted_per_day"], n)} hint="Company sites that need you to submit (Workday, PageUp)" />
          <Num label="Minimum match (%)" hint="Jobs scored below this are left out" value={Math.round(p.runner.min_score * 100)} step={5} onChange={(n) => upd(["runner", "min_score"], Math.min(100, Math.max(0, n)) / 100)} />
          <Num label="Ignore ads older than (days)" value={p.runner.max_job_age_days} onChange={(n) => upd(["runner", "max_job_age_days"], n)} />
          <label className="flex items-start gap-2 text-sm sm:col-span-3"><input type="checkbox" className="mt-0.5 h-4 w-4 accent-[#6C2BD9]" checked={!!p.runner.email_without_asking} onChange={(e) => upd(["runner", "email_without_asking"], e.target.checked)} />
            <span>Send application emails without asking<span className="block text-xs text-muted">When an employer can only be applied to by email. Off: each one waits in Email for your approval. Only in live mode, within the daily email limit.</span></span></label>
          <label className="flex items-center gap-2 self-end text-sm"><input type="checkbox" className="h-4 w-4 accent-[#6C2BD9]" checked={p.runner.adaptive} onChange={(e) => upd(["runner", "adaptive"], e.target.checked)} />Adjust the target weekly from results</label>
        </div>
      </Section>

      <Section title="Busy seasons" note="Casual hiring peaks at the same times each year. In each window the daily target goes up by the boost (never past your daily maximum) and the seasonal searches run.">
        <ul className="panel">{(p.seasons ?? []).map((se: any, i: number) => (
          <li key={se.name} className="flex flex-wrap items-center gap-4 border-t border-line px-5 py-3.5 first:border-t-0">
            <span className="min-w-0 flex-1"><span className="block text-sm font-medium">{se.name}</span>
              <span className="block text-xs text-muted">{se.start} to {se.end} (month-day). Searches: {se.queries.join(", ")}</span></span>
            <label className="flex items-center gap-2 text-xs text-muted">Boost
              <select className="input w-auto py-1.5" value={se.boost} onChange={(e) => upd(["seasons", String(i), "boost"], Number(e.target.value))}>
                {[1, 1.1, 1.2, 1.25, 1.3, 1.5].map((b) => <option key={b} value={b}>{b === 1 ? "none" : `+${Math.round((b - 1) * 100)}%`}</option>)}
              </select></label>
            <Toggle on={se.enabled !== false} onChange={(v) => upd(["seasons", String(i), "enabled"], v)} label={`${se.name} on or off`} />
          </li>
        ))}</ul>
      </Section>

      <Section title="IT jobs">
        <div className="panel grid gap-5 p-5 sm:grid-cols-3">
          <Num label="IT jobs prepared per day" value={p.coach.daily_packs} onChange={(n) => upd(["coach", "daily_packs"], n)} />
          <Num label="Minimum match (%)" hint="IT jobs scored below this aren't prepared" value={Math.round(p.coach.min_score * 100)} step={5} onChange={(n) => upd(["coach", "min_score"], Math.min(100, Math.max(0, n)) / 100)} />
          <Num label="Most years of experience asked" value={p.coach.max_years_required} onChange={(n) => upd(["coach", "max_years_required"], n)} />
          <div className="sm:col-span-3"><Field label="Subreddits for referral posts and hiring threads" hint="Comma separated, without r/">
            <input className="input" value={p.forums.subreddits.join(", ")} onChange={(e) => upd(["forums", "subreddits"], list(e.target.value))} /></Field></div>
        </div>
      </Section>
      <SaveBar label="Save preferences" saving={save.isPending} onSave={() => save.mutate()} onReset={() => setP(data)}
        dirty={JSON.stringify({ ...p, categories: p.categories.map(({ _open, ...c }: any) => c) }) !== JSON.stringify(data)} />
    </div>
  );
}

// ── Sources ─────────────────────────────────────────────────────────────────

type Src = any;
const KIND_LABEL: Record<string, string> = { jobspy: "Job board", seek: "Job board", browser: "Job board or page", ats: "Company careers feed", platform: "Sign-up" };
const BOARDS_ONLY = ["linkedin", "seek", "indeed", "jora"];

function SourceRow({ d }: { d: Src }) {
  const qc = useQueryClient();
  const refresh = () => qc.invalidateQueries({ queryKey: ["dirs"] });
  const [test, setTest] = useState<any>(null);
  const upd = useMutation({ mutationFn: (body: any) => api.put(`/settings/directories/${d.id}`, body), onSuccess: refresh, onError: (e: Error) => toast.error(e.message) });
  const del = useMutation({ mutationFn: () => api.del(`/settings/directories/${d.id}`), onSuccess: () => { toast("Removed"); refresh(); } });
  const run = useMutation({ mutationFn: () => api.post<any>(`/settings/directories/${d.id}/test`), onSuccess: setTest, onError: (e: Error) => toast.error(e.message) });
  const board = BOARDS_ONLY.includes(d.name.toLowerCase());
  return (
    <li className="border-b border-line last:border-b-0">
      <div className="flex flex-wrap items-center gap-4 px-5 py-3.5">
        <Toggle on={d.enabled && d.mode !== "off"} onChange={(v) => upd.mutate(v ? { enabled: true, mode: d.mode === "off" ? "search" : d.mode } : { enabled: false })} label={`Use ${d.name}`} />
        <div className="min-w-0 flex-1">
          <p className="font-medium">{d.name}</p>
          <p className="truncate text-sm text-muted">
            {d.kind === "ats" ? `${d.config.ats} careers feed: applies directly` : board ? "Finds jobs only. Applies on the company's site or by email" : KIND_LABEL[d.kind] ?? d.kind}
            {d.lanes?.length === 1 && (d.lanes[0] === "coach" ? ", IT jobs" : ", Auto-apply")}
            {d.last_run_at && `, ${d.last_count} new ${ago(d.last_run_at)}`}
          </p>
          {d.last_error && <p className="truncate text-sm text-bad">Last run: {d.last_error}</p>}
        </div>
        <button className="btn-quiet" onClick={() => run.mutate()} disabled={run.isPending}>{run.isPending ? "Testing..." : "Test"}</button>
        <button className="btn-ghost px-2" aria-label={`Remove ${d.name}`} onClick={() => { if (window.confirm(`Remove ${d.name}?`)) del.mutate(); }}><Trash2 size={15} /></button>
      </div>
      {test && (
        <div className={clsx("mx-5 mb-4 rounded-xl px-4 py-3 text-sm", test.ok ? "bg-tint text-purpledark" : "bg-[#FDF0F2] text-bad")}>
          {test.ok ? <>Found {test.count} job{test.count === 1 ? "" : "s"}{test.query && <> for "{test.query}"</>}:
            <ul className="mt-1 list-disc pl-5">{test.sample.map((j: any, i: number) => <li key={i}>{j.title}{j.company && j.company !== "Unknown" && `, ${j.company}`}</li>)}</ul></>
            : <>Nothing found{test.query && <> for "{test.query}"</>}. {test.detail || "The search URL may be wrong, or the site needs you signed in (Connections > Sign in once)."}</>}
        </div>
      )}
    </li>
  );
}

function LanePick({ lanes, setLanes }: { lanes: string[]; setLanes: (l: string[]) => void }) {
  return (
    <div className="flex flex-wrap gap-4 text-sm">
      {([["runner", "Auto-apply (part-time, casual, volunteer)"], ["coach", "IT jobs"]] as const).map(([k, l]) => (
        <label key={k} className="flex items-center gap-2"><input type="checkbox" className="h-4 w-4 accent-[#6C2BD9]" checked={lanes.includes(k)}
          onChange={(e) => setLanes(e.target.checked ? [...lanes, k] : lanes.filter((x) => x !== k))} />{l}</label>
      ))}
    </div>
  );
}

function AddSource() {
  const qc = useQueryClient();
  const refresh = () => { qc.invalidateQueries({ queryKey: ["dirs"] }); qc.invalidateQueries({ queryKey: ["presets"] }); };
  const [tab, setTab] = useState<"popular" | "board" | "company" | "list">("popular");
  const [f, setF] = useState({ name: "", url: "", queries: "", text: "" });
  const [lanes, setLanes] = useState<string[]>(["runner", "coach"]);
  const presets = useQuery({ queryKey: ["presets"], queryFn: () => api.get<any[]>("/settings/source-presets") });
  const done = (msg: string) => { toast.success(msg); setF({ name: "", url: "", queries: "", text: "" }); refresh(); };
  const preset = useMutation({ mutationFn: (name: string) => api.post("/settings/directories/preset", { name }), onSuccess: (_, n) => done(`Added ${n}. Press Test to check it.`), onError: (e: Error) => toast.error(e.message) });
  const board = useMutation({ mutationFn: () => api.post("/settings/directories/board", { name: f.name, url: f.url, lanes, queries: f.queries.split(",").map((x) => x.trim()).filter(Boolean) }),
    onSuccess: () => done(`Added ${f.name}. Press Test to check it.`), onError: (e: Error) => toast.error(e.message) });
  const company = useMutation({ mutationFn: () => api.post<any>("/settings/directories", { name: f.name, url: f.url, lanes }),
    onSuccess: (d) => done(d.kind === "ats" ? `Found ${f.name}'s ${d.config.ats} job feed` : `Added ${f.name} as a page to read`), onError: (e: Error) => toast.error(e.message) });
  const bulk = useMutation({ mutationFn: () => api.post<any>("/settings/directories/bulk", { text: f.text, lanes }),
    onSuccess: (r) => done(`Added ${r.added} (${r.feeds} with a careers feed)${r.skipped.length ? `, skipped ${r.skipped.length}` : ""}`), onError: (e: Error) => toast.error(e.message) });
  const groups = (presets.data ?? []).reduce<Record<string, any[]>>((m, p) => ({ ...m, [p.group]: [...(m[p.group] ?? []), p] }), {});

  return (
    <div className="panel p-5">
      <Tabs value={tab} onChange={setTab} tabs={[{ value: "popular", label: "Popular boards" }, { value: "board", label: "Custom job board" },
        { value: "company", label: "Company careers page" }, { value: "list", label: "List of websites" }]} />
      {tab === "popular" && (
        <div className="grid gap-5 sm:grid-cols-2">
          {Object.entries(groups).map(([g, list]) => (
            <div key={g}>
              <p className="mb-2 text-sm font-medium">{g}</p>
              <ul className="flex flex-col gap-2">{list.map((p) => (
                <li key={p.name} className="flex items-center justify-between gap-3 rounded-xl bg-raised px-3.5 py-2.5 text-sm">
                  <span className="min-w-0"><span className="block truncate font-medium">{p.name}</span>
                    <span className="block text-xs text-muted">{p.lanes.length === 2 ? "Both" : p.lanes[0] === "coach" ? "IT jobs" : "Auto-apply"}</span></span>
                  {p.added ? <span className="chip border-tintline bg-tint text-purpledark"><Check size={12} />Added</span>
                    : <button className="btn-quiet" onClick={() => preset.mutate(p.name)} disabled={preset.isPending}><Plus size={14} />Add</button>}
                </li>))}</ul>
            </div>
          ))}
        </div>
      )}
      {tab === "board" && (
        <form className="grid gap-4" onSubmit={(e) => { e.preventDefault(); board.mutate(); }}>
          <p className="text-sm text-muted">Search for anything on the board, then copy the results page address and replace your search words with <code className="rounded bg-raised px-1">{"{q}"}</code>. Example: https://web3.career/{"{slug}"}-jobs or https://site.com/jobs?keywords={"{q}"}. A page without {"{q}"} is read as it is.</p>
          <div className="grid gap-4 sm:grid-cols-[200px_1fr]">
            <Field label="Name"><input className="input" required value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} placeholder="Web3.career" /></Field>
            <Field label="Search page URL"><input className="input" required value={f.url} onChange={(e) => setF({ ...f, url: e.target.value })} placeholder="https://site.com/jobs?keywords={q}" /></Field>
          </div>
          <Field label="Searches to run here" hint="Optional, comma separated. Leave empty to use the searches from your job groups.">
            <input className="input" value={f.queries} onChange={(e) => setF({ ...f, queries: e.target.value })} placeholder="security, support, designer" /></Field>
          <LanePick lanes={lanes} setLanes={setLanes} />
          <div><button className="btn-primary" disabled={board.isPending}>Add job board</button></div>
        </form>
      )}
      {tab === "company" && (
        <form className="grid gap-4" onSubmit={(e) => { e.preventDefault(); company.mutate(); }}>
          <p className="text-sm text-muted">Paste a company's careers page. Greenhouse, Lever, SmartRecruiters, Ashby, Workable and Workday are read directly and applied to on the company's own form.</p>
          <div className="grid gap-4 sm:grid-cols-[200px_1fr]">
            <Field label="Company"><input className="input" required value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} placeholder="CyberCX" /></Field>
            <Field label="Careers page URL"><input className="input" required value={f.url} onChange={(e) => setF({ ...f, url: e.target.value })} placeholder="https://jobs.lever.co/company" /></Field>
          </div>
          <LanePick lanes={lanes} setLanes={setLanes} />
          <div><button className="btn-primary" disabled={company.isPending}>Add company</button></div>
        </form>
      )}
      {tab === "list" && (
        <form className="grid gap-4" onSubmit={(e) => { e.preventDefault(); bulk.mutate(); }}>
          <p className="text-sm text-muted">One website per line: a company careers page, a job board listing, or a directory page. Add a name first if you like: <code className="rounded bg-raised px-1">CyberCX, https://cybercx.com.au/careers</code></p>
          <textarea className="input min-h-[160px] font-mono text-[13px]" required value={f.text} onChange={(e) => setF({ ...f, text: e.target.value })}
            placeholder={"https://jobs.lever.co/canva\nTelstra, https://careers.telstra.com\nhttps://www.ethicaljobs.com.au/members"} />
          <LanePick lanes={lanes} setLanes={setLanes} />
          <div><button className="btn-primary" disabled={bulk.isPending}>Add all</button></div>
        </form>
      )}
    </div>
  );
}

function SourcesTab() {
  const { data } = useQuery({ queryKey: ["dirs"], queryFn: () => api.get<Src[]>("/settings/directories") });
  if (!data) return <Loading />;
  const sources = data.filter((d) => d.kind !== "platform");
  const platforms = data.filter((d) => d.kind === "platform");
  return (
    <div className="max-w-4xl">
      <Section title="Add a source" className="mt-0" note="Job boards only find jobs. LaunchPAD applies on the employer's own careers page, or by email.">
        <AddSource />
      </Section>
      <Section title="Your sources" note={`${sources.filter((d) => d.enabled && d.mode !== "off").length} of ${sources.length} switched on`}>
        <ul className="panel">{sources.map((d) => <SourceRow key={d.id} d={d} />)}</ul>
      </Section>
      {platforms.length > 0 && (
        <Section title="Sign up once" note="Data-annotation platforms take one sign-up, not daily applications.">
          <ul className="panel">{platforms.map((d) => (
            <li key={d.id} className="row"><span className="flex-1 font-medium">{d.name}</span>
              <a className="text-sm font-medium text-purple hover:underline" href={d.config.url} target="_blank" rel="noreferrer noopener">Open sign-up</a></li>))}</ul>
        </Section>
      )}
    </div>
  );
}

// ── Security ────────────────────────────────────────────────────────────────
function Codes({ codes, onDone }: { codes: string[]; onDone: () => void }) {
  const download = () => {
    const blob = new Blob([`LaunchPAD recovery codes (each works once)\n\n${codes.join("\n")}\n`], { type: "text/plain" });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = "launchpad-recovery-codes.txt";
    a.click();
    URL.revokeObjectURL(a.href);
  };
  return (
    <div className="rounded-2xl border border-tintline bg-tint p-5">
      <p className="font-medium text-purpledark">Save these recovery codes now</p>
      <p className="mt-1 text-sm text-purpledark">Each one signs you in once if you lose your phone. They won't be shown again.</p>
      <ul className="mt-3 grid grid-cols-2 gap-1.5 font-mono text-sm sm:grid-cols-5">{codes.map((c) => <li key={c} className="rounded-lg bg-surface px-2 py-1 text-center">{c}</li>)}</ul>
      <div className="mt-4 flex gap-2"><button className="btn-quiet" onClick={download}>Download as a file</button><button className="btn-primary" onClick={onDone}>I've saved them</button></div>
    </div>
  );
}

function SecurityTab() {
  const qc = useQueryClient();
  const { data: st } = useAuth();
  const [pw, setPw] = useState({ password: "", confirm: "", current: "", code: "" });
  const [setup, setSetup] = useState<any>(null);
  const [code, setCode] = useState("");
  const [codes, setCodes] = useState<string[] | null>(null);
  const refresh = () => qc.invalidateQueries({ queryKey: ["auth"] });
  const err = (e: Error) => toast.error(e.message);
  const setPassword = useMutation({ mutationFn: () => api.post("/auth/password", { password: pw.password, current: pw.current, code: pw.code }),
    onSuccess: () => { toast.success(st?.enabled ? "Password changed. Other devices were signed out." : "Sign-in is on"); setPw({ password: "", confirm: "", current: "", code: "" }); refresh(); }, onError: err });
  const start = useMutation({ mutationFn: () => api.post<any>("/auth/2fa/start"), onSuccess: setSetup, onError: err });
  const confirm = useMutation({ mutationFn: () => api.post<{ recovery_codes: string[] }>("/auth/2fa/confirm", { code }),
    onSuccess: (r) => { setCodes(r.recovery_codes); setSetup(null); setCode(""); refresh(); }, onError: err });
  const [check, setCheck] = useState({ password: "", code: "" });
  const off2fa = useMutation({ mutationFn: () => api.post("/auth/2fa/disable", check), onSuccess: () => { toast("Two-factor is off"); setCheck({ password: "", code: "" }); refresh(); }, onError: err });
  const newCodes = useMutation({ mutationFn: () => api.post<{ recovery_codes: string[] }>("/auth/recovery-codes", check), onSuccess: (r) => { setCodes(r.recovery_codes); setCheck({ password: "", code: "" }); refresh(); }, onError: err });
  const offAll = useMutation({ mutationFn: () => api.post("/auth/disable", check), onSuccess: () => { toast("Sign-in is off"); setCheck({ password: "", code: "" }); refresh(); }, onError: err });
  const sessions = useQuery({ queryKey: ["sessions"], queryFn: () => api.get<any[]>("/auth/sessions"), enabled: !!st?.enabled });
  const endOthers = useMutation({ mutationFn: () => api.post("/auth/sessions/end-others"), onSuccess: () => { toast("Signed out everywhere else"); sessions.refetch(); } });
  const logout = useMutation({ mutationFn: () => api.post("/auth/logout"), onSuccess: () => { qc.clear(); refresh(); } });
  if (!st) return <Loading />;
  const mismatch = pw.confirm && pw.password !== pw.confirm;

  return (
    <div className="max-w-3xl">
      <Section title="Sign-in" className="mt-0" note="LaunchPAD only answers this Mac. A password stops other people and programs on this Mac from using it.">
        <form className="panel grid gap-4 p-5 sm:grid-cols-2" onSubmit={(e) => { e.preventDefault(); if (!mismatch) setPassword.mutate(); }}>
          <p className="text-sm sm:col-span-2">{st.enabled ? <span className="chip border-purple bg-purple text-white">On</span> : <span className="chip border-line bg-raised text-muted">Off</span>}
            <span className="ml-2 text-muted">{st.enabled ? "Change your password below." : "Choose a password of 10 or more characters to switch it on."}</span></p>
          {st.enabled && <Field label="Current password"><input className="input" type="password" autoComplete="current-password" required value={pw.current} onChange={(e) => setPw({ ...pw, current: e.target.value })} /></Field>}
          {st.enabled && st.two_factor && <Field label="Authenticator code"><input className="input" inputMode="numeric" autoComplete="one-time-code" required value={pw.code} onChange={(e) => setPw({ ...pw, code: e.target.value })} /></Field>}
          <Field label={st.enabled ? "New password" : "Password"}><input className="input" type="password" autoComplete="new-password" minLength={10} required value={pw.password} onChange={(e) => setPw({ ...pw, password: e.target.value })} /></Field>
          <Field label="Type it again"><input className="input" type="password" autoComplete="new-password" required value={pw.confirm} onChange={(e) => setPw({ ...pw, confirm: e.target.value })} /></Field>
          {mismatch && <p className="text-sm text-bad sm:col-span-2">The passwords don't match.</p>}
          <div className="sm:col-span-2"><button className="btn-primary" disabled={setPassword.isPending || !!mismatch}>{st.enabled ? "Change password" : "Switch sign-in on"}</button></div>
        </form>
      </Section>

      {st.enabled && (
        <Section title="Two-factor sign-in" note="A 6-digit code from an authenticator app (Google Authenticator, 1Password, Authy, Microsoft Authenticator) as well as your password.">
          {codes ? <Codes codes={codes} onDone={() => setCodes(null)} /> : st.two_factor ? (
            <div className="panel p-5">
              <p className="text-sm"><span className="chip border-purple bg-purple text-white">On</span><span className="ml-2 text-muted">{st.recovery_left} recovery codes left.</span></p>
              <div className="mt-4 grid gap-3 sm:grid-cols-2">
                <Field label="Password"><input className="input" type="password" autoComplete="current-password" value={check.password} onChange={(e) => setCheck({ ...check, password: e.target.value })} /></Field>
                <Field label="Authenticator code"><input className="input" inputMode="numeric" autoComplete="one-time-code" value={check.code} onChange={(e) => setCheck({ ...check, code: e.target.value })} /></Field>
              </div>
              <div className="mt-3 flex flex-wrap gap-2">
                <button className="btn-quiet" onClick={() => newCodes.mutate()} disabled={!check.password || !check.code}>Make new recovery codes</button>
                <button className="btn-ghost text-bad" onClick={() => off2fa.mutate()} disabled={!check.password || !check.code}>Switch two-factor off</button>
              </div>
            </div>
          ) : setup ? (
            <div className="panel grid gap-5 p-5 sm:grid-cols-[auto_1fr]">
              {/* eslint-disable-next-line @next/next/no-img-element */}
              <img src={String(setup.qr).startsWith("data:image/svg+xml") ? setup.qr : ""} alt="QR code for your authenticator app"
                width={180} height={180} className="h-[180px] w-[180px] rounded-xl border border-line bg-white p-2" />
              <div>
                <p className="font-medium">Scan this with your authenticator app</p>
                <p className="mt-1 text-sm text-muted">Or type this key: <code className="break-all rounded bg-raised px-1">{setup.secret}</code></p>
                <form className="mt-4 flex flex-wrap gap-2" onSubmit={(e) => { e.preventDefault(); confirm.mutate(); }}>
                  <input className="input w-40 tracking-[0.3em]" inputMode="numeric" autoComplete="one-time-code" placeholder="123456" value={code} onChange={(e) => setCode(e.target.value)} />
                  <button className="btn-primary" disabled={confirm.isPending || code.length < 6}>Check code and switch on</button>
                </form>
              </div>
            </div>
          ) : <Empty action={<button className="btn-primary" onClick={() => start.mutate()}>Set up two-factor</button>}>Two-factor is off.</Empty>}
        </Section>
      )}

      {st.enabled && (
        <Section title="Where you're signed in" action={<div className="flex gap-2"><button className="btn-quiet" onClick={() => endOthers.mutate()}>Sign out everywhere else</button><button className="btn-ghost" onClick={() => logout.mutate()}>Sign out</button></div>}>
          <ul className="panel">{(sessions.data ?? []).map((s, i) => (
            <li key={i} className="row text-sm"><span className="min-w-0 flex-1 truncate">{s.device || "Browser"}</span>
              <span className="text-muted">{s.current ? "This window" : `Last used ${ago(s.last + "Z")}`}</span></li>))}</ul>
        </Section>
      )}

      {st.enabled && !st.two_factor && (
        <Section title="Switch sign-in off">
          <div className="panel flex flex-wrap items-end gap-3 p-5">
            <Field label="Password"><input className="input w-60" type="password" autoComplete="current-password" value={check.password} onChange={(e) => setCheck({ ...check, password: e.target.value })} /></Field>
            <button className="btn-ghost text-bad" onClick={() => offAll.mutate()} disabled={!check.password}>Switch sign-in off</button>
          </div>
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
      <Section title="Test or live" className="mt-0">
        <div className="panel flex flex-wrap items-center justify-between gap-4 p-5">
          <div className="max-w-md text-sm">
            <p className="font-medium">{live ? "Live: applications are sent" : "Test mode: forms are filled but not sent"}</p>
            <p className="mt-1 text-muted">{live ? "Switch back to test mode any time." : "Check a few screenshots in Auto-apply, then go live."}</p>
          </div>
          <button className={live ? "btn-quiet" : "btn-primary"} onClick={() => mode.mutate(live ? "dry_run" : "live")}>
            {live ? "Switch to test mode" : "Go live"}
          </button>
        </div>
      </Section>
      <Section title="Connections">
        <ul className="panel text-sm">
          <li className="row"><span className="w-40 shrink-0 font-medium">AI</span>
            <span className="flex-1 text-muted">{s.anthropic_key ? `Connected. Fast work on ${s.models.fast}, writing on ${s.models.write}. Monthly cap $${s.budget_usd}.` : "Not added yet."}</span>
            <Link href="/start" className="btn-quiet">{s.anthropic_key ? "Change" : "Add key"}</Link></li>
          <li className="row"><span className="w-40 shrink-0 font-medium">Gmail</span>
            <span className="flex-1 text-muted">{s.gmail_connected ? "Connected" : "Not connected. Takes two minutes with a Google app password."}</span>
            {s.gmail_connected ? <Link href="/start" className="btn-quiet">Change</Link>
              : <Link href="/start" className="btn-primary">Connect Gmail</Link>}
            {!s.gmail_connected && s.gmail_credentials_file && <button className="btn-ghost" onClick={() => gmail.mutate()}>Use Google sign-in instead</button>}</li>
          <li className="row"><span className="w-40 shrink-0 font-medium">Phone alerts</span>
            <span className="flex-1 text-muted">{s.ntfy ? "Set up" : "Add NTFY_URL to .env and subscribe in the ntfy app"}</span>
            <button className="btn-quiet" onClick={() => alert.mutate()}>Send a test</button></li>
          <li className="row"><span className="w-40 shrink-0 font-medium">Browser</span>
            <span className="flex-1 text-muted">{s.browser.profile_exists ? "LaunchPAD Chrome profile ready" : "Created the first time you sign in below"}{s.browser.stagehand_installed ? ", smart browsing on" : ""}</span></li>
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
        { value: "sources", label: "Sources" }, { value: "connections", label: "Connections" }, { value: "security", label: "Security" }]} />
      {tab === "profile" && <ProfileTab />}
      {tab === "preferences" && <PreferencesTab />}
      {tab === "sources" && <SourcesTab />}
      {tab === "connections" && <ConnectionsTab />}
      {tab === "security" && <SecurityTab />}
    </div>
  );
}

export default function SettingsPage() {
  return <Suspense fallback={<Loading />}><Inner /></Suspense>;
}
