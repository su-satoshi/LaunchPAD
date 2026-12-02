"use client";
import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { Empty, Loading, PageHead, Section } from "@/components/ui";
import { api } from "@/lib/api";

type Funnel = { found: number; passed_rules: number; worth_applying: number; applied: number; interviews: number };

function FunnelBars({ title, f }: { title: string; f: Funnel }) {
  const steps: [string, number][] = [["Found", f.found], ["Passed your rules", f.passed_rules], ["Worth applying", f.worth_applying],
    ["Applied", f.applied], ["Interviews", f.interviews]];
  const max = Math.max(1, f.found);
  return (
    <div className="panel p-5">
      <h3 className="font-semibold">{title}</h3>
      <ol className="mt-4 space-y-2.5">
        {steps.map(([k, v]) => (
          <li key={k} className="grid grid-cols-[130px_1fr_48px] items-center gap-3 text-sm">
            <span className="text-muted">{k}</span>
            <span className="h-2.5 rounded-full bg-raised"><span className="block h-2.5 rounded-full bg-sky" style={{ width: `${Math.max(1.5, (v / max) * 100)}%` }} /></span>
            <span className="text-right tabular-nums">{v}</span>
          </li>
        ))}
      </ol>
      {f.applied > 0 && <p className="mt-4 text-sm text-muted">Interview rate {((f.interviews / f.applied) * 100).toFixed(1)}%</p>}
    </div>
  );
}

export default function InsightsPage() {
  const { data, isLoading } = useQuery({ queryKey: ["insights"], queryFn: () => api.get<any>("/insights") });
  if (isLoading || !data) return <Loading />;
  const t = data.runner_target ?? {};
  return (
    <div>
      <PageHead title="Results" action={<Link href="/jobs" className="btn-quiet">Everything found</Link>}>
        What's working over the last 30 days, which certifications Melbourne IT employers actually ask for, and
        what LaunchPAD is costing you.
      </PageHead>
      <div className="grid gap-4 md:grid-cols-2">
        <FunnelBars title="Part-time and casual jobs" f={data.funnel.runner} />
        <FunnelBars title="IT jobs" f={data.funnel.coach} />
      </div>
      {t.target && (
        <p className="mt-3 text-sm text-muted">
          Your daily target is {t.target} applications. It adjusts every Sunday: lower when fewer than 2% of applications lead to an
          interview, higher above 5%.
        </p>
      )}

      <div className="grid gap-x-8 lg:grid-cols-2">
        <Section title="Where interviews come from">
          {!data.funnel.by_source.length ? <Empty>No data yet.</Empty> : (
            <table className="panel w-full overflow-hidden text-sm">
              <thead><tr className="border-b border-line text-left text-muted"><th className="px-5 py-2.5 font-normal">Source</th>
                <th className="px-3 py-2.5 text-right font-normal">Found</th><th className="px-3 py-2.5 text-right font-normal">Applied</th><th className="px-5 py-2.5 text-right font-normal">Interviews</th></tr></thead>
              <tbody>{data.funnel.by_source.map((s: any) => (
                <tr key={s.source} className="border-b border-line last:border-0"><td className="px-5 py-2.5">{s.source}</td>
                  <td className="px-3 py-2.5 text-right tabular-nums">{s.found}</td><td className="px-3 py-2.5 text-right tabular-nums">{s.applied}</td>
                  <td className="px-5 py-2.5 text-right tabular-nums">{s.interviews}</td></tr>))}</tbody>
            </table>
          )}
        </Section>
        <Section title="Why jobs were left out">
          {!data.funnel.top_filter_reasons.length ? <Empty>No data yet.</Empty> : (
            <ul className="panel">{data.funnel.top_filter_reasons.map((r: any) => (
              <li key={r.reason} className="row text-sm"><span className="flex-1">{r.reason}</span><span className="tabular-nums text-muted">{r.count}</span></li>))}</ul>
          )}
        </Section>
      </div>

      <div className="grid gap-x-8 lg:grid-cols-2">
        <Section title="Certifications employers ask for" note="Share of the IT ads LaunchPAD found in the last 60 days. Check prices before booking.">
          {!data.certs.length ? <Empty>Appears once IT ads have been collected.</Empty> : (
            <ul className="panel">{data.certs.slice(0, 12).map((c: any) => (
              <li key={c.cert} className="row items-start text-sm">
                <span className="w-12 shrink-0 font-semibold tabular-nums">{Math.round(c.share * 100)}%</span>
                <div className="flex-1"><p className="font-medium">{c.cert}</p><p className="text-muted">{c.study_time}, {c.cost}</p></div>
              </li>))}</ul>
          )}
        </Section>
        <Section title="Skills you're most often missing" note="From the IT roles you scored against">
          {!data.gaps.length ? <Empty>Appears once IT roles have been scored.</Empty> : (
            <ul className="panel">{data.gaps.slice(0, 12).map((g: any) => (
              <li key={g.skill} className="row text-sm"><span className="flex-1 capitalize">{g.skill}</span><span className="tabular-nums text-muted">{g.ads} ads</span></li>))}</ul>
          )}
        </Section>
      </div>

      <Section title="AI cost this month" note={`$${data.cost.month_usd.toFixed(2)} of your $${data.cost.budget_usd.toFixed(0)} cap. AI work pauses at the cap and your phone gets an alert at 80%.`}>
        {!data.cost.by_task.length ? <Empty>No AI calls yet this month.</Empty> : (
          <ul className="panel">{data.cost.by_task.map((c: any) => (
            <li key={c.task} className="row text-sm"><span className="flex-1">{c.task.replace(/_/g, " ")}</span><span className="text-muted">{c.calls} call{c.calls === 1 ? "" : "s"}</span>
              <span className="w-20 text-right tabular-nums">${c.usd.toFixed(3)}</span></li>))}</ul>
        )}
      </Section>
    </div>
  );
}
