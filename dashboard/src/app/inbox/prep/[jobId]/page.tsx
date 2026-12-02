"use client";
import Link from "next/link";
import { useParams } from "next/navigation";
import { useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { Empty, Loading, Section } from "@/components/ui";
import { api, type Job } from "@/lib/api";

type Turn = { q: string; a?: string; feedback?: string; hint?: string };

function Mock({ jobId }: { jobId: string }) {
  const [turns, setTurns] = useState<Turn[]>([]);
  const [answer, setAnswer] = useState("");
  const [audience, setAudience] = useState("hiring manager");
  const ask = useMutation({
    mutationFn: (history: Turn[]) => api.post<any>(`/prep/${jobId}/mock`, { history, audience }),
    onSuccess: (r, history) => {
      const next = [...history];
      if (next.length && next[next.length - 1].a) next[next.length - 1] = { ...next[next.length - 1], feedback: r.feedback, hint: r.better_answer_hint };
      if (r.next_question) next.push({ q: r.next_question });
      setTurns(next);
    },
  });
  const last = turns[turns.length - 1];
  return (
    <div className="panel p-5">
      {turns.length === 0 ? (
        <div className="flex flex-wrap items-end gap-3">
          <label className="block text-sm font-medium">Interviewer
            <select className="input mt-1.5 w-48" value={audience} onChange={(e) => setAudience(e.target.value)}>
              <option>recruiter</option><option>hiring manager</option><option>technical</option><option>panel</option>
            </select></label>
          <button className="btn-primary" onClick={() => ask.mutate([])} disabled={ask.isPending}>Start a practice interview</button>
        </div>
      ) : (
        <div className="space-y-5">
          {turns.map((t, i) => (
            <div key={i}>
              <p className="font-medium">{t.q}</p>
              {t.a && <p className="mt-1.5 whitespace-pre-line text-[15px] text-muted">{t.a}</p>}
              {t.feedback && <p className="mt-2 rounded-lg bg-raised px-3 py-2 text-sm">{t.feedback}{t.hint && <span className="block text-muted">Try: {t.hint}</span>}</p>}
            </div>
          ))}
          {last && !last.a && (
            <form onSubmit={(e) => { e.preventDefault(); const h = [...turns]; h[h.length - 1] = { ...last, a: answer }; setTurns(h); setAnswer(""); ask.mutate(h); }}>
              <textarea className="input min-h-[120px]" placeholder="Answer as you would out loud" value={answer} onChange={(e) => setAnswer(e.target.value)} />
              <button className="btn-primary mt-2" disabled={!answer.trim() || ask.isPending}>{ask.isPending ? "Thinking…" : "Answer"}</button>
            </form>
          )}
        </div>
      )}
    </div>
  );
}

export default function PrepPage() {
  const { jobId } = useParams<{ jobId: string }>();
  const { data, isLoading, error } = useQuery({ queryKey: ["prep", jobId], queryFn: () => api.get<{ job: Job; content: any }>(`/prep/${jobId}`), retry: false,
    refetchInterval: (q) => (q.state.error ? 8000 : false) });
  if (isLoading) return <Loading />;
  if (error || !data) return <Empty>Your interview notes are being prepared. This page updates when they're ready.</Empty>;
  const c = data.content;
  return (
    <div className="max-w-3xl">
      <Link href="/inbox" className="text-sm text-muted hover:text-fg">Email</Link>
      <h1 className="h1 mt-2">Interview notes: {data.job.title}</h1>
      <p className="mt-1.5 text-[15px] text-muted">{data.job.company}</p>
      {c.overview && <p className="mt-5 leading-relaxed">{c.overview}</p>}
      {c.rounds?.length > 0 && <Section title="What to expect">
        <ol className="panel">{c.rounds.map((r: any, i: number) => (
          <li key={i} className="row items-start text-sm"><span className="w-6 shrink-0 font-semibold">{i + 1}</span>
            <div><p className="font-medium capitalize">{r.round} with {r.audience}</p><p className="text-muted">{r.focus}</p>
              {r.tips?.length > 0 && <ul className="mt-1 list-disc pl-5 text-muted">{r.tips.map((t: string) => <li key={t}>{t}</li>)}</ul>}</div></li>))}
        </ol></Section>}
      {c.questions?.length > 0 && <Section title="Likely questions">
        <ul className="space-y-3">{c.questions.map((q: any, i: number) => (
          <li key={i} className="panel px-5 py-4"><p className="font-medium">{q.question}</p>
            <p className="mt-1 text-sm text-muted">{q.why_they_ask}</p><p className="mt-2 text-sm">{q.answer_plan}</p></li>))}</ul></Section>}
      {c.technical_topics?.length > 0 && <Section title="What to study">
        <ul className="panel">{c.technical_topics.map((t: any, i: number) => (
          <li key={i} className="row items-start text-sm"><span className="w-40 shrink-0 font-medium">{t.topic}</span>
            <span className="text-muted">{t.study}{t.free_resource && `. Free: ${t.free_resource}`}</span></li>))}</ul></Section>}
      {c.stories?.length > 0 && <Section title="Your stories">
        <ul className="space-y-3">{c.stories.map((s: any, i: number) => (
          <li key={i} className="panel px-5 py-4 text-sm"><p className="font-medium">{s.title}</p>
            <dl className="mt-2 grid grid-cols-[88px_1fr] gap-y-1 text-muted">
              {[["Situation", s.situation], ["Task", s.task], ["Action", s.action], ["Result", s.result]].map(([k, v]) => <div key={k} className="contents"><dt className="text-fg">{k}</dt><dd>{v}</dd></div>)}
            </dl></li>))}</ul></Section>}
      {c.questions_to_ask?.length > 0 && <Section title="Questions to ask them">
        <ul className="list-disc space-y-1 pl-5">{c.questions_to_ask.map((q: string) => <li key={q}>{q}</li>)}</ul></Section>}
      <Section title="Practice interview"><Mock jobId={jobId} /></Section>
    </div>
  );
}
