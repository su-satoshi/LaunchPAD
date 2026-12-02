"use client";
import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import toast from "react-hot-toast";
import clsx from "clsx";
import { ChevronLeft } from "lucide-react";
import { Empty, Loading, Section, Tabs } from "@/components/ui";
import { api, type Job, type Session } from "@/lib/api";
import { day } from "@/lib/format";

const AUDIENCES = ["recruiter", "hiring manager", "technical", "panel"];

function Score({ n }: { n?: number | null }) {
  if (n === null || n === undefined) return null;
  return (
    <span className="flex items-center gap-1" aria-label={`${n} out of 5`}>
      {[1, 2, 3, 4, 5].map((i) => <span key={i} className={clsx("h-1.5 w-4 rounded-full", i <= Math.round(n) ? "bg-purple" : "bg-line")} />)}
      <span className="ml-1 text-xs font-semibold text-purpledark">{n}/5</span>
    </span>
  );
}

function Practice({ jobId }: { jobId: number }) {
  const qc = useQueryClient();
  const [audience, setAudience] = useState("hiring manager");
  const [session, setSession] = useState<Session | null>(null);
  const [answer, setAnswer] = useState("");
  const end = useRef<HTMLDivElement>(null);
  const past = useQuery({ queryKey: ["sessions", jobId], queryFn: () => api.get<Session[]>(`/interview/sessions?job_id=${jobId}`) });
  const start = useMutation({
    mutationFn: () => api.post<Session>("/interview/sessions", { job_id: jobId, audience }),
    onSuccess: (s) => setSession(s), onError: (e: Error) => toast.error(e.message),
  });
  const send = useMutation({
    mutationFn: () => api.post<Session>(`/interview/sessions/${session!.id}/answer`, { answer }),
    onSuccess: (s) => { setSession(s); setAnswer(""); qc.invalidateQueries({ queryKey: ["sessions", jobId] }); },
    onError: (e: Error) => toast.error(e.message),
  });
  useEffect(() => { end.current?.scrollIntoView({ behavior: "smooth", block: "nearest" }); }, [session?.turns.length]);
  const last = session?.turns[session.turns.length - 1];

  if (!session) {
    return (
      <div>
        <div className="panel flex flex-wrap items-end gap-3 p-5">
          <label className="block text-sm font-medium">Who's interviewing you
            <select className="input mt-1.5 w-52" value={audience} onChange={(e) => setAudience(e.target.value)}>
              {AUDIENCES.map((a) => <option key={a}>{a}</option>)}
            </select></label>
          <button className="btn-primary" onClick={() => start.mutate()} disabled={start.isPending}>{start.isPending ? "Starting..." : "Start practice interview"}</button>
        </div>
        {!!past.data?.length && (
          <ul className="mt-4 panel">
            {past.data.map((s) => (
              <li key={s.id} className="row">
                <button className="flex flex-1 items-center gap-4 text-left" onClick={() => setSession(s)}>
                  <span className="w-16 text-sm text-muted">{day(s.created_at)}</span>
                  <span className="flex-1 text-sm capitalize">{s.audience}, {s.turns.filter((t) => t.a).length} answers</span>
                  <Score n={s.score} />
                </button>
              </li>
            ))}
          </ul>
        )}
      </div>
    );
  }
  return (
    <div className="panel p-5">
      <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
        <p className="text-sm text-muted capitalize">{session.audience} round</p>
        <div className="flex items-center gap-3"><Score n={session.score} />
          <button className="btn-ghost" onClick={() => setSession(null)}>End</button></div>
      </div>
      <ol className="space-y-5">
        {session.turns.map((t, i) => (
          <li key={i}>
            <p className="flex gap-3 font-medium"><span className="flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-ink text-[11px] text-white">{i + 1}</span>{t.q}</p>
            {t.a && <p className="ml-9 mt-2 whitespace-pre-line rounded-xl bg-raised px-3.5 py-2.5 text-[15px]">{t.a}</p>}
            {t.feedback && (
              <div className="ml-9 mt-2 rounded-xl border border-tintline bg-tint px-3.5 py-2.5 text-sm text-purpledark">
                <div className="mb-1"><Score n={t.score} /></div>
                {t.feedback}{t.hint && <span className="mt-1 block font-medium">Try: {t.hint}</span>}
              </div>
            )}
          </li>
        ))}
      </ol>
      {last && !last.a && (
        <form className="ml-9 mt-4" onSubmit={(e) => { e.preventDefault(); send.mutate(); }}>
          <textarea className="input min-h-[120px]" placeholder="Answer as you would out loud. Use a real example." value={answer} onChange={(e) => setAnswer(e.target.value)} />
          <button className="btn-primary mt-2" disabled={!answer.trim() || send.isPending}>{send.isPending ? "Scoring..." : "Send answer"}</button>
        </form>
      )}
      <div ref={end} />
    </div>
  );
}

function Notes({ c }: { c: any }) {
  return (
    <div className="max-w-3xl">
      {c.overview && <p className="leading-relaxed">{c.overview}</p>}
      {c.rounds?.length > 0 && <Section title="What to expect">
        <ol className="panel">{c.rounds.map((r: any, i: number) => (
          <li key={i} className="row items-start text-sm"><span className="w-6 shrink-0 font-semibold text-purple">{i + 1}</span>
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
      {c.stories?.length > 0 && <Section title="Your stories (STAR)">
        <ul className="space-y-3">{c.stories.map((s: any, i: number) => (
          <li key={i} className="panel px-5 py-4 text-sm"><p className="font-medium">{s.title}</p>
            <dl className="mt-2 grid grid-cols-[88px_1fr] gap-y-1 text-muted">
              {[["Situation", s.situation], ["Task", s.task], ["Action", s.action], ["Result", s.result]].map(([k, v]) => <div key={k} className="contents"><dt className="text-fg">{k}</dt><dd>{v}</dd></div>)}
            </dl></li>))}</ul></Section>}
      {c.questions_to_ask?.length > 0 && <Section title="Questions to ask them">
        <ul className="list-disc space-y-1 pl-5">{c.questions_to_ask.map((q: string) => <li key={q}>{q}</li>)}</ul></Section>}
    </div>
  );
}

export default function InterviewJobPage() {
  const { jobId } = useParams<{ jobId: string }>();
  const id = Number(jobId);
  const [tab, setTab] = useState<"practice" | "notes">("practice");
  const job = useQuery({ queryKey: ["job", id], queryFn: () => api.get<Job>(`/jobs/${id}`) });
  const prep = useQuery({ queryKey: ["prep", id], queryFn: () => api.get<{ job: Job; content: any }>(`/prep/${id}`), retry: false,
    refetchInterval: (q) => (q.state.error && making ? 6000 : false) });
  const [making, setMaking] = useState(false);
  const make = useMutation({ mutationFn: () => api.post(`/prep/${id}`), onSuccess: () => { setMaking(true); toast("Writing your notes. About a minute."); } });
  if (job.isLoading) return <Loading />;
  const j = job.data;
  return (
    <div>
      <Link href="/interview" className="flex items-center gap-1 text-sm text-muted hover:text-fg"><ChevronLeft size={15} />Interview coach</Link>
      <h1 className="h1 mt-2">{j?.title}</h1>
      <p className="mt-1 text-[15px] text-muted">{j?.company}{j?.location && `, ${j.location}`}</p>
      <div className="mt-6">
        <Tabs value={tab} onChange={setTab} tabs={[{ value: "practice", label: "Practice interview" }, { value: "notes", label: "Prep notes" }]} />
      </div>
      {tab === "practice" ? <Practice jobId={id} /> : prep.data ? <Notes c={prep.data.content} /> : (
        <Empty action={<button className="btn-primary" onClick={() => make.mutate()} disabled={make.isPending || making}>{making ? "Writing..." : "Make prep notes"}</button>}>
          No notes for this role yet. They cover the rounds, likely questions with answer plans, what to study and your best stories.
        </Empty>
      )}
    </div>
  );
}
