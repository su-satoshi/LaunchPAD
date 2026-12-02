"use client";
import Link from "next/link";
import { useParams } from "next/navigation";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import toast from "react-hot-toast";
import { Copy, ExternalLink, FileText } from "lucide-react";
import { Loading, Section, Status } from "@/components/ui";
import { api, type Outreach, type Pack } from "@/lib/api";
import { jobType, pay } from "@/lib/format";

const MATCH: Record<string, string> = { strong: "text-ok", partial: "text-fg", none: "text-bad" };

function copy(text: string) {
  navigator.clipboard.writeText(text).then(() => toast.success("Copied"));
}

export default function PackPage() {
  const { id } = useParams<{ id: string }>();
  const qc = useQueryClient();
  const { data: p, isLoading } = useQuery({ queryKey: ["pack", id], queryFn: () => api.get<Pack>(`/packs/${id}`),
    refetchInterval: (q) => ((q.state.data as Pack | undefined)?.status === "drafting" ? 4000 : false) });
  const { data: emails } = useQuery({ queryKey: ["outreach", "pack", id], enabled: !!p,
    queryFn: async () => (await api.get<Outreach[]>("/outreach")).filter((o) => o.job_id === p?.job.id) });
  const act = useMutation({
    mutationFn: (path: string) => path === "rebuild" ? api.post(`/jobs/${p!.job.id}/pack`) : api.post(`/packs/${id}/${path}`),
    onSuccess: (_r, path) => {
      toast(path === "applied" ? "Marked as applied. Follow-up reminder in 7 days." : path === "rebuild" ? "Rewriting the resume and cover letter" : "Dismissed");
      qc.invalidateQueries({ queryKey: ["pack", id] });
      qc.invalidateQueries({ queryKey: ["packs"] });
    },
  });
  const prep = useMutation({ mutationFn: () => api.post(`/prep/${p!.job.id}`), onSuccess: () => toast("Preparing your interview notes") });
  if (isLoading || !p) return <Loading />;
  const fit = p.fit ?? {};
  const review = p.review ?? {};
  const ats = review.ats ?? {};
  const echo = review.echo ?? {};

  return (
    <div className="max-w-3xl">
      <Link href="/coach" className="text-sm text-muted hover:text-fg">IT jobs</Link>
      <div className="mt-2 flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="h1">{p.job.title}</h1>
          <p className="mt-1.5 text-[15px] text-muted">{[p.job.company, p.job.location, jobType(p.job.job_type), pay(p.job)].filter(Boolean).join(", ")}</p>
        </div>
        <Status status={p.status} />
      </div>

      <div className="mt-6 flex flex-wrap gap-2">
        {(p.job.route_url || p.job.apply_url) && <a className="btn-primary" href={p.job.route_url || p.job.apply_url || "#"} target="_blank" rel="noreferrer noopener"><ExternalLink size={15} />{p.job.route_url ? "Apply on the company's site" : "Open the job ad"}</a>}
        {p.job.route === "email" && <span className="self-center text-sm text-muted">Apply by email: {p.job.route_email}</span>}
        {p.has_resume && <a className="btn-quiet" href={`/api/files/pack/${p.id}/resume`} target="_blank" rel="noreferrer"><FileText size={15} />Resume PDF</a>}
        {p.has_cover && <a className="btn-quiet" href={`/api/files/pack/${p.id}/cover`} target="_blank" rel="noreferrer"><FileText size={15} />Cover letter PDF</a>}
        {p.status === "ready" && <button className="btn-quiet" onClick={() => act.mutate("applied")}>I applied</button>}
        <button className="btn-ghost" onClick={() => act.mutate("rebuild")}>Rewrite</button>
        {p.status !== "dismissed" && <button className="btn-ghost" onClick={() => act.mutate("dismiss")}>Not for me</button>}
      </div>
      {p.error && <p className="mt-4 text-sm text-bad">{p.error}</p>}
      {p.status === "drafting" && <p className="mt-4 text-sm text-muted">Writing your resume and cover letter. This takes a minute or two.</p>}

      {fit.summary && (
        <Section title={`${(fit.verdict ?? "").replace(/^./, (c: string) => c.toUpperCase())} fit`}>
          <p className="leading-relaxed">{fit.summary}</p>
          {fit.level_strategy && <p className="mt-3 text-sm leading-relaxed text-muted">{fit.level_strategy}</p>}
          {fit.legitimacy?.risk && fit.legitimacy.risk !== "low" && (
            <p className="mt-3 text-sm text-bad">Check this ad is real ({fit.legitimacy.risk} risk): {(fit.legitimacy.signals ?? []).join("; ")}</p>
          )}
        </Section>
      )}

      {fit.requirements?.length > 0 && (
        <Section title="What they ask for, and your evidence">
          <ul className="panel">
            {fit.requirements.map((r: any, i: number) => (
              <li key={i} className="row items-start">
                <span className={`w-16 shrink-0 text-sm font-medium capitalize ${MATCH[r.match] ?? ""}`}>{r.match}</span>
                <div className="min-w-0 flex-1 text-sm">
                  <p className="font-medium">{r.requirement}{r.importance === "nice" && <span className="font-normal text-muted"> (nice to have)</span>}</p>
                  {r.evidence && <p className="mt-0.5 text-muted">{r.evidence}</p>}
                </div>
              </li>
            ))}
          </ul>
          {fit.gaps?.length > 0 && (
            <div className="mt-4 text-sm"><p className="font-medium">Gaps to handle honestly</p>
              <ul className="mt-1 list-disc space-y-1 pl-5 text-muted">{fit.gaps.map((g: string) => <li key={g}>{g}</li>)}</ul></div>
          )}
        </Section>
      )}

      <Section title="Checks on your resume and letter">
        <ul className="panel text-sm">
          <li className="row"><span className="w-40 shrink-0 font-medium">Reviewer</span>
            <span className="text-muted">{(review.first_pass ?? []).length ? `${review.first_pass.length} ${review.first_pass.length === 1 ? "issue" : "issues"} found and rewritten` : "No issues found"}</span></li>
          <li className="row"><span className="w-40 shrink-0 font-medium">Copied from the ad</span>
            <span className="text-muted">{[...(echo.resume ?? []), ...(echo.letter ?? [])].length ? [...(echo.resume ?? []), ...(echo.letter ?? [])].map((x: string) => `"${x}"`).join(", ") : "None"}</span></li>
          <li className="row"><span className="w-40 shrink-0 font-medium">Applicant-tracking read</span>
            <span className="text-muted">{ats.ok ? "Reads cleanly" : (ats.problems ?? []).join(", ") || "Not checked"}{ats.keyword_coverage !== undefined && `, ${Math.round(ats.keyword_coverage * 100)}% of key terms`}</span></li>
          {ats.keywords_missing?.length > 0 && <li className="row"><span className="w-40 shrink-0 font-medium">Key terms not used</span>
            <span className="text-muted">{ats.keywords_missing.join(", ")} (left out because your profile doesn't show them)</span></li>}
        </ul>
      </Section>

      {p.cover_letter && (
        <Section title="Cover letter" action={<button className="btn-ghost" onClick={() => copy(p.cover_letter!)}><Copy size={14} />Copy</button>}>
          <div className="panel whitespace-pre-line px-6 py-5 text-[15px] leading-relaxed">{p.cover_letter}</div>
        </Section>
      )}

      {p.referral?.searches && (
        <Section title="Ask someone to refer you" note="Search LinkedIn, then send the note with your connection request">
          <ul className="panel">
            {p.referral.searches.map((s: any) => (
              <li key={s.url} className="row"><a className="flex-1 text-sm font-medium hover:underline" href={s.url} target="_blank" rel="noreferrer noopener">{s.label}</a><ExternalLink size={14} className="text-muted" /></li>
            ))}
          </ul>
          {p.referral.note && (
            <div className="mt-4 space-y-3">
              {[["Connection note", p.referral.note], ["After they accept", p.referral.follow_up]].filter(([, t]) => t).map(([k, t]) => (
                <div key={k} className="panel px-5 py-4">
                  <div className="flex items-center justify-between"><p className="text-sm font-medium">{k}</p>
                    <button className="btn-ghost" onClick={() => copy(t)}><Copy size={14} />Copy</button></div>
                  <p className="mt-1 text-[15px] leading-relaxed">{t}</p>
                </div>
              ))}
            </div>
          )}
        </Section>
      )}

      {emails && emails.length > 0 && (
        <Section title="Email to the employer" note="Address taken from the job ad. Nothing is sent until you approve it in Messages.">
          {emails.map((o) => (
            <div key={o.id} className="panel px-5 py-4">
              <p className="text-sm text-muted">To {o.target}: <span className="text-fg">{o.subject}</span></p>
              <p className="mt-2 whitespace-pre-line text-[15px] leading-relaxed">{o.body}</p>
              <div className="mt-3 flex items-center gap-3"><Status status={o.status} /><Link href="/outreach" className="text-sm underline">Approve in Messages</Link></div>
            </div>
          ))}
        </Section>
      )}

      {fit.stories?.length > 0 && (
        <Section title="Stories to have ready" action={<button className="btn-quiet" onClick={() => prep.mutate()}>Prepare for interview</button>}>
          <ul className="panel">{fit.stories.map((s: any, i: number) => (
            <li key={i} className="row items-start text-sm"><span className="w-40 shrink-0 font-medium">{s.theme}</span><span className="text-muted">{s.story}</span></li>
          ))}</ul>
          <p className="mt-2 text-sm text-muted"><Link className="underline" href={`/inbox/prep/${p.job.id}`}>Open interview notes</Link> once they're ready.</p>
        </Section>
      )}
    </div>
  );
}
