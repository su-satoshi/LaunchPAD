"use client";
import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { CalendarClock, Mic } from "lucide-react";
import { Empty, Loading, PageHead, Section } from "@/components/ui";
import { CompanyMark, JobMeta } from "@/components/JobRow";
import { api, type Job } from "@/lib/api";
import { day, time } from "@/lib/format";

type Row = { job: Job; has_prep: boolean; sessions: number; best_score: number | null; interview_at: string | null };

export default function InterviewPage() {
  const { data, isLoading } = useQuery({ queryKey: ["interview-jobs"], queryFn: () => api.get<Row[]>("/interview/jobs") });
  const { data: ins } = useQuery({ queryKey: ["insights"], queryFn: () => api.get<any>("/insights") });
  return (
    <div>
      <PageHead title="Interview coach">
        Pick a role. The coach reads the ad and what you sent, then gives you likely questions, what to study and your
        best stories, and runs practice interviews that score every answer out of 5.
      </PageHead>
      {isLoading ? <Loading /> : !data?.length ? (
        <Empty>Roles appear here once you've applied to IT jobs or got an interview invite.</Empty>
      ) : (
        <ul className="grid gap-3 md:grid-cols-2">
          {data.map((r) => (
            <li key={r.job.id}>
              <Link href={`/interview/${r.job.id}`} className="panel flex h-full flex-col p-5 transition-colors hover:border-purplesoft">
                <div className="flex items-start gap-3.5">
                  <CompanyMark name={r.job.company} />
                  <div className="min-w-0 flex-1">
                    <p className="truncate font-semibold">{r.job.title}</p>
                    <JobMeta job={r.job} />
                  </div>
                </div>
                <div className="mt-4 flex flex-wrap items-center gap-2 text-[13px]">
                  {r.interview_at && <span className="chip border-purple bg-purple text-white"><CalendarClock size={12} />{day(r.interview_at)} {time(r.interview_at)}</span>}
                  {r.job.outcome && <span className="chip border-ink bg-ink text-white capitalize">{r.job.outcome}</span>}
                  <span className="chip border-line bg-raised text-muted"><Mic size={12} />{r.sessions} practice{r.sessions === 1 ? "" : "s"}</span>
                  {r.best_score !== null && <span className="chip border-tintline bg-tint text-purpledark">Best {r.best_score}/5</span>}
                  {!r.has_prep && <span className="text-muted">Notes not made yet</span>}
                </div>
              </Link>
            </li>
          ))}
        </ul>
      )}
      <div className="grid gap-x-6 lg:grid-cols-2">
        <Section title="Certifications employers ask for" note="Share of the Melbourne IT ads found in the last 60 days. Check prices before booking.">
          {!ins?.certs?.length ? <Empty>Appears once IT ads have been collected.</Empty> : (
            <ul className="panel">{ins.certs.slice(0, 10).map((c: any) => (
              <li key={c.cert} className="row items-start text-sm">
                <span className="w-12 shrink-0 font-semibold tabular-nums text-purple">{Math.round(c.share * 100)}%</span>
                <div className="flex-1"><p className="font-medium">{c.cert}</p><p className="text-muted">{c.study_time}, {c.cost}</p></div>
              </li>))}</ul>
          )}
        </Section>
        <Section title="Skills to study" note="What the IT roles you matched most often asked for that your profile doesn't show">
          {!ins?.gaps?.length ? <Empty>Appears once IT roles have been scored.</Empty> : (
            <ul className="panel">{ins.gaps.slice(0, 10).map((g: any) => (
              <li key={g.skill} className="row text-sm"><span className="flex-1 capitalize">{g.skill}</span><span className="tabular-nums text-muted">{g.ads} ads</span></li>))}</ul>
          )}
        </Section>
      </div>
    </div>
  );
}
