"use client";
import Link from "next/link";
import { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import toast from "react-hot-toast";
import clsx from "clsx";
import { Check, ExternalLink, Lock } from "lucide-react";
import { Loading } from "@/components/ui";
import { api } from "@/lib/api";

type Setup = {
  anthropic_key: boolean; profile_ready: boolean; answers: number; secure_store: string;
  email: { connected: boolean; mode: string | null; address: string };
};

const QUESTIONS: [string, string][] = [
  ["Do you have the right to work in Australia?", "e.g. Yes, student visa with work rights"],
  ["Do you require visa sponsorship?", "e.g. No"],
  ["How many hours per week are you available?", "e.g. Up to 24 during semester, full time in breaks"],
  ["Are you available to work weekends?", "e.g. Yes"],
  ["When can you start?", "e.g. Immediately"],
  ["Do you hold a current driver's licence?", "e.g. Yes, full Victorian licence"],
  ["What are your salary or pay expectations?", "e.g. Award rate or above"],
];

const STEPS = ["AI key", "Resume", "Quick answers", "Email", "Start"] as const;

function Shell({ step, setStep, done, children }: { step: number; setStep: (n: number) => void; done: boolean[]; children: React.ReactNode }) {
  return (
    <div className="mx-auto max-w-2xl">
      <h1 className="h1">Set up LaunchPAD</h1>
      <p className="mt-2 text-[15px] text-muted">Five short steps, about five minutes. You can skip any step and come back.</p>
      <ol className="mt-7 grid grid-cols-5 gap-2" aria-label="Setup steps">
        {STEPS.map((s, i) => (
          <li key={s}>
            <button onClick={() => setStep(i)} aria-current={i === step ? "step" : undefined}
              className="group flex w-full flex-col gap-2 text-left">
              <span className={clsx("h-1.5 rounded-full", done[i] ? "bg-purple" : i === step ? "bg-ink" : "bg-line")} />
              <span className={clsx("flex items-center gap-1 text-xs", i === step ? "font-semibold text-fg" : "text-muted group-hover:text-fg")}>
                {done[i] && <Check size={12} className="text-purple" aria-label="done" />}{s}</span>
            </button>
          </li>
        ))}
      </ol>
      <section className="panel mt-6 p-6 sm:p-8">{children}</section>
    </div>
  );
}

function Nav({ onBack, onNext, nextLabel = "Continue", nextDisabled, skip }: {
  onBack?: () => void; onNext: () => void; nextLabel?: string; nextDisabled?: boolean; skip?: () => void;
}) {
  return (
    <div className="mt-8 flex flex-wrap items-center gap-2 border-t border-line pt-6">
      {onBack && <button className="btn-ghost" onClick={onBack}>Back</button>}
      <span className="flex-1" />
      {skip && <button className="btn-ghost" onClick={skip}>Skip for now</button>}
      <button className="btn-primary" onClick={onNext} disabled={nextDisabled}>{nextLabel}</button>
    </div>
  );
}

function KeyStep({ s, next }: { s: Setup; next: () => void }) {
  const qc = useQueryClient();
  const [key, setKey] = useState("");
  const save = useMutation({
    mutationFn: () => api.put<{ where: string }>("/settings/anthropic-key", { key: key.trim() }),
    onSuccess: (r) => { setKey(""); toast.success(`Key checked and saved in your ${r.where}`); qc.invalidateQueries({ queryKey: ["setup"] }); next(); },
    onError: (e: Error) => toast.error(e.message),
  });
  const remove = useMutation({
    mutationFn: () => api.del("/settings/anthropic-key"),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["setup"] }),
  });
  return (
    <>
      <h2 className="h2">Add your Anthropic API key</h2>
      <p className="mt-2 text-sm leading-relaxed text-muted">
        LaunchPAD uses it to score jobs, tailor your resume and write letters and emails. AI spend stops at your
        monthly limit ($40 by default).
      </p>
      {s.anthropic_key ? (
        <div className="mt-5 flex flex-wrap items-center gap-3 rounded-xl bg-tint px-4 py-3 text-sm">
          <Lock size={15} className="text-purple" aria-hidden="true" />
          <span className="flex-1">A key is saved{s.secure_store === "Keychain" ? " in your Mac's Keychain" : ""}. It's never shown again.</span>
          <button className="btn-ghost text-[13px]" onClick={() => remove.mutate()}>Remove it</button>
        </div>
      ) : (
        <>
          <ol className="mt-5 list-decimal space-y-1.5 pl-5 text-sm">
            <li>Open <a className="font-medium text-purple hover:underline" href="https://console.anthropic.com/settings/keys" target="_blank" rel="noopener noreferrer">
              console.anthropic.com/settings/keys<ExternalLink size={12} className="ml-1 inline" aria-hidden="true" /></a> and sign in.</li>
            <li>Press <b>Create key</b>, name it LaunchPAD, and copy it. It starts with <code>sk-ant-api03-</code>.</li>
            <li>Paste it here. Only paste it here, never in a chat or email.</li>
          </ol>
          <form className="mt-5 flex flex-col gap-2 sm:flex-row" onSubmit={(e) => { e.preventDefault(); save.mutate(); }}>
            <label htmlFor="key" className="sr-only">Anthropic API key</label>
            <input id="key" type="password" autoComplete="off" spellCheck={false} className="input font-mono"
              placeholder="sk-ant-api03-..." value={key} onChange={(e) => setKey(e.target.value)} />
            <button className="btn-primary shrink-0" disabled={!key.trim() || save.isPending}>{save.isPending ? "Checking..." : "Check and save"}</button>
          </form>
          <p className="mt-3 flex items-start gap-2 text-xs text-muted"><Lock size={13} className="mt-0.5 shrink-0" aria-hidden="true" />
            {s.secure_store === "Keychain"
              ? "Saved in your Mac's Keychain, unlocked only by your Mac login. It never goes into a file, a log, GitHub or back to this page, and is only ever sent to Anthropic."
              : `Saved in ${s.secure_store}. It never goes into a log, GitHub or back to this page, and is only ever sent to Anthropic.`}</p>
        </>
      )}
      {s.anthropic_key ? <Nav onNext={next} /> : <SkipOnly onSkip={next} />}
    </>
  );
}

function SkipOnly({ onBack, onSkip }: { onBack?: () => void; onSkip: () => void }) {
  return (
    <div className="mt-8 flex items-center gap-2 border-t border-line pt-6">
      {onBack && <button className="btn-ghost" onClick={onBack}>Back</button>}
      <span className="flex-1" />
      <button className="btn-ghost" onClick={onSkip}>Skip for now</button>
    </div>
  );
}

function ResumeStep({ s, back, next }: { s: Setup; back: () => void; next: () => void }) {
  const qc = useQueryClient();
  const { data: prof } = useQuery({ queryKey: ["profile"], queryFn: () => api.get<any>("/settings/profile") });
  const build = useMutation({ mutationFn: () => api.post("/settings/profile/build"),
    onSuccess: () => { toast.success("Profile built from your resume"); qc.invalidateQueries({ queryKey: ["profile"] }); qc.invalidateQueries({ queryKey: ["setup"] }); },
    onError: (e: Error) => toast.error(e.message) });
  const upload = useMutation({ mutationFn: (f: File) => api.upload<any>("/settings/resume", f),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ["profile"] }); if (s.anthropic_key) build.mutate(); else toast.success("Resume read. Add your AI key to build your profile from it."); },
    onError: (e: Error) => toast.error(e.message) });
  const busy = upload.isPending || build.isPending;
  return (
    <>
      <h2 className="h2">Upload your resume</h2>
      <p className="mt-2 text-sm leading-relaxed text-muted">
        LaunchPAD turns it into your profile. Every resume, letter and form answer is written only from it, so
        nothing is made up.
      </p>
      <label className={clsx("mt-5 flex cursor-pointer flex-col items-center justify-center gap-2 rounded-2xl border-2 border-dashed px-6 py-10 text-center transition-colors",
        busy ? "border-purple bg-tint" : "border-line hover:border-purple hover:bg-tint")}>
        <span className="text-sm font-medium">{busy ? (build.isPending ? "Building your profile, about a minute..." : "Reading...") : prof?.resume_filename ? `${prof.resume_filename}. Choose another to replace it` : "Choose your resume"}</span>
        <span className="text-xs text-muted">PDF, Word or text</span>
        <input type="file" accept=".pdf,.docx,.txt,.md" className="sr-only" disabled={busy}
          onChange={(e) => e.target.files?.[0] && upload.mutate(e.target.files[0])} />
      </label>
      {s.profile_ready && <p className="mt-4 flex items-center gap-2 text-sm"><Check size={15} className="text-purple" />Profile ready.
        <Link href="/settings?tab=profile" className="font-medium text-purple hover:underline">Check it</Link></p>}
      {prof?.resume_filename && !s.profile_ready && s.anthropic_key && !busy &&
        <button className="btn-quiet mt-4" onClick={() => build.mutate()}>Build my profile</button>}
      <Nav onBack={back} onNext={next} nextDisabled={busy} skip={s.profile_ready ? undefined : next} />
    </>
  );
}

function AnswersStep({ back, next }: { back: () => void; next: () => void }) {
  const qc = useQueryClient();
  const { data: prof } = useQuery({ queryKey: ["profile"], queryFn: () => api.get<any>("/settings/profile") });
  const [a, setA] = useState<Record<string, string>>({});
  useEffect(() => { if (prof) setA(prof.master.answers ?? {}); }, [prof]);
  const save = useMutation({
    mutationFn: () => api.put("/settings/profile", { master: { ...prof.master, answers: a } }),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ["profile"] }); qc.invalidateQueries({ queryKey: ["setup"] }); next(); },
    onError: (e: Error) => toast.error(e.message),
  });
  if (!prof) return <Loading />;
  return (
    <>
      <h2 className="h2">Answer the usual application questions</h2>
      <p className="mt-2 text-sm text-muted">Forms ask these all the time. Answer once and LaunchPAD reuses them.</p>
      <div className="mt-5 grid gap-4">
        {QUESTIONS.map(([q, ph]) => (
          <label key={q} className="grid gap-1.5 text-sm">
            <span className="font-medium">{q}</span>
            <input className="input" placeholder={ph} value={a[q] ?? ""} onChange={(e) => setA({ ...a, [q]: e.target.value })} />
          </label>
        ))}
      </div>
      <Nav onBack={back} onNext={() => save.mutate()} nextLabel={save.isPending ? "Saving..." : "Save and continue"} nextDisabled={save.isPending} skip={next} />
    </>
  );
}

function EmailStep({ s, back, next }: { s: Setup; back: () => void; next: () => void }) {
  const qc = useQueryClient();
  const [f, setF] = useState({ address: "", app_password: "" });
  const save = useMutation({
    mutationFn: () => api.put("/settings/email", f),
    onSuccess: () => { setF({ address: "", app_password: "" }); toast.success("Gmail connected"); qc.invalidateQueries({ queryKey: ["setup"] }); next(); },
    onError: (e: Error) => toast.error(e.message),
  });
  const remove = useMutation({ mutationFn: () => api.del("/settings/email"), onSuccess: () => qc.invalidateQueries({ queryKey: ["setup"] }) });
  return (
    <>
      <h2 className="h2">Connect your Gmail (optional)</h2>
      <p className="mt-2 text-sm leading-relaxed text-muted">
        So LaunchPAD can spot interview invites and rejections, and send the cold emails you approve. It never sends
        anything you haven't approved.
      </p>
      {s.email.connected ? (
        <div className="mt-5 flex flex-wrap items-center gap-3 rounded-xl bg-tint px-4 py-3 text-sm">
          <Check size={15} className="text-purple" aria-hidden="true" />
          <span className="flex-1">Connected{s.email.address ? ` as ${s.email.address}` : ""}.</span>
          {s.email.mode === "app_password" && <button className="btn-ghost text-[13px]" onClick={() => remove.mutate()}>Disconnect</button>}
        </div>
      ) : (
        <>
          <ol className="mt-5 list-decimal space-y-1.5 pl-5 text-sm">
            <li>Turn on 2-Step Verification for your Google account, if it isn't already.</li>
            <li>Open <a className="font-medium text-purple hover:underline" href="https://myaccount.google.com/apppasswords" target="_blank" rel="noopener noreferrer">
              myaccount.google.com/apppasswords<ExternalLink size={12} className="ml-1 inline" aria-hidden="true" /></a>, name it LaunchPAD and press Create.</li>
            <li>Copy the 16-letter password Google shows and paste it below.</li>
          </ol>
          <form className="mt-5 grid gap-3" onSubmit={(e) => { e.preventDefault(); save.mutate(); }}>
            <label className="grid gap-1.5 text-sm"><span className="font-medium">Gmail address</span>
              <input className="input" type="email" autoComplete="email" value={f.address} onChange={(e) => setF({ ...f, address: e.target.value })} placeholder="you@gmail.com" /></label>
            <label className="grid gap-1.5 text-sm"><span className="font-medium">App password</span>
              <input className="input font-mono" type="password" autoComplete="off" spellCheck={false} value={f.app_password}
                onChange={(e) => setF({ ...f, app_password: e.target.value })} placeholder="abcd efgh ijkl mnop" /></label>
            <button className="btn-primary justify-self-start" disabled={!f.address || !f.app_password || save.isPending}>{save.isPending ? "Checking with Gmail..." : "Connect Gmail"}</button>
          </form>
          <p className="mt-3 flex items-start gap-2 text-xs text-muted"><Lock size={13} className="mt-0.5 shrink-0" aria-hidden="true" />
            The app password is saved in {s.secure_store === "Keychain" ? "your Mac's Keychain" : s.secure_store}. It works only for mail, and you can cancel it
            any time on the same Google page.</p>
        </>
      )}
      {s.email.connected ? <Nav onBack={back} onNext={next} /> : <SkipOnly onBack={back} onSkip={next} />}
    </>
  );
}

function GoStep({ s, back }: { s: Setup; back: () => void }) {
  const search = useMutation({ mutationFn: () => api.post("/search"), onSuccess: () => toast("Searching. Your dashboard fills up over the next few minutes.") });
  const items: [boolean, string][] = [[s.anthropic_key, "AI key"], [s.profile_ready, "Profile"], [s.answers >= 5, "Application answers"], [s.email.connected, "Gmail (optional)"]];
  return (
    <>
      <h2 className="h2">Find your first jobs</h2>
      <p className="mt-2 text-sm leading-relaxed text-muted">
        LaunchPAD starts in test mode: it fills in application forms but never submits them, so you can check its
        work first. Switch to live on the Auto-apply page when you're happy.
      </p>
      <ul className="mt-5 grid gap-2 sm:grid-cols-2">
        {items.map(([ok, label]) => (
          <li key={label} className="flex items-center gap-2 text-sm">
            <span className={clsx("flex h-5 w-5 items-center justify-center rounded-full", ok ? "bg-purple text-white" : "border border-line")}>{ok && <Check size={12} strokeWidth={3} />}</span>
            <span className={ok ? "" : "text-muted"}>{label}</span>
          </li>
        ))}
      </ul>
      <div className="mt-8 flex flex-wrap items-center gap-2 border-t border-line pt-6">
        <button className="btn-ghost" onClick={back}>Back</button>
        <span className="flex-1" />
        <Link href="/" className="btn-ghost">Go to the dashboard</Link>
        <button className="btn-primary" onClick={() => search.mutate()} disabled={!s.profile_ready || search.isPending}
          title={s.profile_ready ? undefined : "Upload your resume first"}>Find jobs now</button>
      </div>
    </>
  );
}

export default function StartPage() {
  const { data: s } = useQuery({ queryKey: ["setup"], queryFn: () => api.get<Setup>("/settings/setup") });
  const [step, setStep] = useState<number | null>(null);
  useEffect(() => {        // open at the first unfinished step
    if (s && step === null) setStep(!s.anthropic_key ? 0 : !s.profile_ready ? 1 : s.answers < 5 ? 2 : !s.email.connected ? 3 : 4);
  }, [s, step]);
  if (!s || step === null) return <Loading />;
  const done = [s.anthropic_key, s.profile_ready, s.answers >= 5, s.email.connected, false];
  const go = (n: number) => { setStep(n); window.scrollTo({ top: 0 }); };
  return (
    <Shell step={step} setStep={go} done={done}>
      {step === 0 && <KeyStep s={s} next={() => go(1)} />}
      {step === 1 && <ResumeStep s={s} back={() => go(0)} next={() => go(2)} />}
      {step === 2 && <AnswersStep back={() => go(1)} next={() => go(3)} />}
      {step === 3 && <EmailStep s={s} back={() => go(2)} next={() => go(4)} />}
      {step === 4 && <GoStep s={s} back={() => go(3)} />}
    </Shell>
  );
}
