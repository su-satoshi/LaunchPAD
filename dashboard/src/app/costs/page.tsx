"use client";
import { useQuery } from "@tanstack/react-query";
import clsx from "clsx";
import { Bar, Loading, PageHead, Section, Stat } from "@/components/ui";
import { api, type Costs } from "@/lib/api";
import { day } from "@/lib/format";

const usd = (n: number | null | undefined, d = 2) => (n === null || n === undefined ? "-" : `$${n.toFixed(d)}`);

export default function CostsPage() {
  const { data: c, isLoading } = useQuery({ queryKey: ["costs"], queryFn: () => api.get<Costs>("/costs"), refetchInterval: 60_000 });
  if (isLoading || !c) return <Loading />;
  const m = c.month;
  const maxDay = Math.max(0.01, ...c.daily.map((x) => x.usd));
  const maxGroup = Math.max(0.01, ...c.by_group.map((x) => x.usd));
  return (
    <div>
      <PageHead title="Costs">
        What LaunchPAD spends on AI, what it's spent on, and what each result costs you. Work pauses at your monthly cap
        and your phone gets an alert at 80%. Job searching, form filling and posting don't cost anything; only the AI does.
      </PageHead>

      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <Stat dark label="Spent this month" value={usd(m.spent)} note={`${m.pct}% of your $${m.cap.toFixed(0)} cap`} />
        <Stat label="Heading for" value={usd(m.projected, 0)} note={m.on_track ? `within the cap, ${m.days_left} days left` : "over the cap at this pace"} />
        <Stat label="Per application sent" value={usd(c.unit.per_application)} note={`${c.unit.applied} sent this month`} />
        <Stat label="Per interview" value={usd(c.unit.per_interview)} note={c.unit.interviews ? `${c.unit.interviews} this month` : "no interviews yet"} />
      </div>
      <div className="mt-3 h-2 rounded-full bg-raised" aria-label={`${m.pct}% of the monthly cap`}>
        <div className={clsx("h-2 rounded-full", m.on_track ? "bg-purple" : "bg-ink")} style={{ width: `${Math.min(100, m.pct)}%` }} />
      </div>

      <Section title="Last 30 days" note="AI spend per day">
        <div className="panel p-5">
          <div className="flex h-40 items-end gap-1" role="img" aria-label="AI spend per day for the last 30 days">
            {c.daily.map((x) => (
              <div key={x.day} className="flex h-full min-w-0 flex-1 items-end" title={`${day(x.day)}: ${usd(x.usd)}`}>
                <span className="block w-full rounded-t-[3px] bg-purple" style={{ height: `${(x.usd / maxDay) * 100}%`, minHeight: x.usd ? 2 : 0 }} />
              </div>
            ))}
          </div>
          <div className="mt-2 flex justify-between text-[11px] text-muted"><span>{day(c.daily[0].day)}</span><span>Today</span></div>
        </div>
      </Section>

      <div className="grid gap-4 lg:grid-cols-2">
        <Section title="Where it goes" note="This month, by kind of work">
          <ul className="panel flex flex-col gap-4 p-5">
            {c.by_group.length === 0 ? <li className="text-sm text-muted">No AI use yet this month.</li> : c.by_group.map((g) => (
              <li key={g.name} className="text-sm">
                <div className="mb-1 flex justify-between"><span className="font-medium">{g.name}</span>
                  <span className="text-muted">{usd(g.usd)} <span className="text-xs">({g.calls} call{g.calls === 1 ? "" : "s"})</span></span></div>
                <Bar value={g.usd} max={maxGroup} />
              </li>
            ))}
          </ul>
        </Section>
        <Section title="Which models" note="Fast for sorting and scoring, writing for resumes and messages">
          <div className="panel p-5">
            <ul className="flex flex-col gap-3">
              {c.by_model.map((x) => (
                <li key={x.name} className="flex items-center justify-between text-sm"><span>{x.name}</span><span className="font-medium">{usd(x.usd)}</span></li>
              ))}
            </ul>
            <div className="mt-5 grid grid-cols-2 gap-3 border-t border-line pt-4 text-sm">
              <div><p className="font-display text-[22px] font-semibold">{c.savings.cache_share}%</p><p className="text-xs text-muted">of input read from cache (90% cheaper)</p></div>
              <div><p className="font-display text-[22px] font-semibold">{c.savings.batch_share}%</p><p className="text-xs text-muted">of calls batched (50% cheaper)</p></div>
            </div>
            <div className="mt-4 grid grid-cols-2 gap-3 border-t border-line pt-4 text-sm">
              <div><p className="font-medium">{usd(c.unit.per_pack)}</p><p className="text-xs text-muted">per IT job prepared</p></div>
              <div><p className="font-medium">{usd(c.unit.per_message)}</p><p className="text-xs text-muted">per message sent or posted</p></div>
            </div>
          </div>
        </Section>
      </div>

      <Section title="Every task this month">
        <ul className="panel">
          {c.by_task.map((t) => (
            <li key={t.task} className="row text-sm"><span className="flex-1">{t.task.replace(/_/g, " ")}</span>
              <span className="text-muted">{t.calls} call{t.calls === 1 ? "" : "s"}</span><span className="w-20 text-right font-medium">{usd(t.usd, 3)}</span></li>
          ))}
        </ul>
      </Section>
    </div>
  );
}
