"use client";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import clsx from "clsx";
import {
  BriefcaseBusiness, Building2, CalendarClock, Columns3, Gauge, GraduationCap, Laptop, Mail, Menu, MessagesSquare, Mic, Pause,
  Play, Radar, Settings, ShieldAlert, Wallet, X,
} from "lucide-react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import toast from "react-hot-toast";
import { SearchBadge } from "@/components/Search";
import { api, type Dashboard } from "@/lib/api";

const GROUPS = [
  { name: "Apply", links: [
    { href: "/", label: "Dashboard", icon: Gauge },
    { href: "/applications", label: "Auto-apply", icon: BriefcaseBusiness, note: "Part-time and casual" },
    { href: "/coach", label: "IT jobs", icon: Laptop },
    { href: "/checks", label: "Human check", icon: ShieldAlert },
    { href: "/pipeline", label: "Pipeline", icon: Columns3 },
    { href: "/jobs", label: "All jobs", icon: GraduationCap },
  ] },
  { name: "Get ahead", links: [
    { href: "/signals", label: "Hiring signals", icon: Radar },
    { href: "/grads", label: "Grad programs", icon: CalendarClock },
    { href: "/agencies", label: "Agencies", icon: Building2 },
  ] },
  { name: "Reach out", links: [
    { href: "/social", label: "Social", icon: MessagesSquare },
    { href: "/inbox", label: "Email", icon: Mail },
  ] },
  { name: "Prepare", links: [{ href: "/interview", label: "Interview coach", icon: Mic }] },
  { name: "Account", links: [
    { href: "/costs", label: "Costs", icon: Wallet },
    { href: "/settings", label: "Settings", icon: Settings },
  ] },
];

export function Logo() {
  // eslint-disable-next-line @next/next/no-img-element
  return <img src="/logo.png" alt="" width={32} height={32} className="h-8 w-8 shrink-0" />;
}

function Links({ onPick }: { onPick?: () => void }) {
  const path = usePathname();
  const { data } = useQuery({ queryKey: ["dashboard"], queryFn: () => api.get<Dashboard>("/dashboard"), refetchInterval: 30_000 });
  const badge: Record<string, number | undefined> = data ? {
    "/applications": data.waiting - data.checks, "/coach": data.packs.ready, "/checks": data.checks,
    "/social": Object.values(data.social).reduce((n, s) => n + s.drafts + s.new_replies, 0),
    "/inbox": data.email.inbox_pending + data.email.drafts, "/interview": data.coach.upcoming.length,
    "/signals": data.signals?.open, "/grads": data.grads?.filter((g) => g.state === "open").length,
    "/agencies": data.agencies_due?.length,
  } : {};
  const active = (href: string) => (href === "/" ? path === "/" : path.startsWith(href));
  return (
    <nav aria-label="Main" className="flex flex-col gap-4">
      {GROUPS.map((g) => (
        <div key={g.name}>
          <p className="mb-1.5 px-3 text-[11px] font-medium text-white/55">{g.name}</p>
          <ul className="flex flex-col gap-0.5">
            {g.links.map((l) => {
              const on = active(l.href);
              const n = badge[l.href];
              return (
                <li key={l.href}>
                  <Link href={l.href} onClick={onPick} aria-current={on ? "page" : undefined}
                    className={clsx("flex min-h-[44px] items-center gap-3 rounded-md px-3 py-1.5 lg:min-h-[36px] text-sm transition-colors",
                      on ? "bg-white/10 font-medium text-white" : "text-white/65 hover:bg-white/5 hover:text-white")}>
                    <l.icon size={17} className={on ? "text-bluesoft" : ""} aria-hidden="true" />
                    <span className="flex-1">{l.label}</span>
                    {!!n && n > 0 && <span className={clsx("min-w-[20px] rounded-full px-1.5 text-center text-[11px] font-semibold",
                      "bg-orange text-ink")}>{n}</span>}
                  </Link>
                </li>
              );
            })}
          </ul>
        </div>
      ))}
    </nav>
  );
}

// One button that stops everything going out (applications, posts, emails), and starts it again.
function PauseAll() {
  const qc = useQueryClient();
  const { data } = useQuery({ queryKey: ["pause"], queryFn: () => api.get<{ paused: boolean; until: string | null }>("/pause"), refetchInterval: 30_000 });
  const set = useMutation({
    mutationFn: (b: { paused: boolean; hours?: number }) => api.put<{ paused: boolean }>("/pause", b),
    onSuccess: (r) => {
      toast(r.paused ? "Paused. Nothing goes out until you resume." : "Resumed");
      qc.invalidateQueries({ queryKey: ["pause"] }); qc.invalidateQueries({ queryKey: ["dashboard"] });
    },
    onError: (e: Error) => toast.error(e.message),
  });
  const on = !!data?.paused;
  const until = data?.until ? new Date(data.until).toLocaleString("en-AU", { weekday: "short", hour: "numeric", minute: "2-digit" }) : null;
  if (on) return (
    <div className="rounded-md bg-orange px-3.5 py-3 text-ink">
      <p className="text-[13px] font-medium">Everything is paused</p>
      <p className="text-xs text-ink/75">{until ? `Until ${until}` : "Until you resume"}</p>
      <button className="mt-2 flex w-full items-center justify-center gap-1.5 rounded-sm bg-ink py-1.5 text-[13px] font-semibold text-white"
        onClick={() => set.mutate({ paused: false })}><Play size={13} />Resume</button>
    </div>
  );
  return (
    <div className="flex gap-1.5">
      <button className="flex flex-1 items-center justify-center gap-1.5 rounded-md border border-white/10 py-2 text-[13px] text-white/80 hover:border-white/25 hover:text-white"
        onClick={() => set.mutate({ paused: true })} title="Stop all applications, posts and emails"><Pause size={13} />Pause all</button>
      <button className="rounded-md border border-white/10 px-2.5 py-2 text-[12px] text-white/60 hover:border-white/25 hover:text-white"
        onClick={() => set.mutate({ paused: true, hours: 24 })} title="Pause for 24 hours">24h</button>
    </div>
  );
}

function Footer() {
  const { data } = useQuery({ queryKey: ["dashboard"], queryFn: () => api.get<Dashboard>("/dashboard"), refetchInterval: 30_000 });
  if (!data) return null;
  const live = data.mode === "live";
  const m = data.costs.month;
  return (
    <div className="flex flex-col gap-3">
      <SearchBadge />
      <PauseAll />
      <Link href="/settings?tab=connections" className="rounded-md border border-white/10 px-3.5 py-3 hover:border-white/25">
        <p className="flex items-center gap-2 text-[13px] font-medium text-white">
          <span className={clsx("h-2 w-2 rounded-full", live ? "bg-bluesoft" : "bg-orange")} />
          {live ? "Live: sending applications" : "Test mode: nothing is sent"}
        </p>
      </Link>
      <Link href="/costs" className="px-1">
        <span className="flex justify-between text-xs text-white/55"><span>AI spend this month</span>
          <span className="text-white">${m.spent.toFixed(2)} of ${m.cap.toFixed(0)}</span></span>
        <span className="mt-1.5 block h-1.5 rounded-full bg-white/10">
          <span className="block h-1.5 rounded-full bg-bluesoft" style={{ width: `${Math.min(100, m.pct)}%` }} /></span>
      </Link>
    </div>
  );
}

export default function Nav() {
  const [open, setOpen] = useState(false);
  const path = usePathname();
  useEffect(() => setOpen(false), [path]);
  return (
    <>
      <aside className="fixed inset-y-0 left-0 z-30 hidden w-[244px] flex-col gap-5 bg-ink px-3 py-5 lg:flex">
        <Link href="/" className="flex shrink-0 items-center gap-2.5 px-3 font-display text-[18px] font-semibold tracking-tight text-white"><Logo />LaunchPAD</Link>
        <div className="-mx-1 min-h-0 flex-1 overflow-y-auto px-1 [scrollbar-width:thin]"><Links /></div>
        <div className="shrink-0"><Footer /></div>
      </aside>

      <header className="sticky top-0 z-30 flex h-14 items-center gap-3 bg-ink px-4 lg:hidden">
        <Link href="/" className="flex items-center gap-2 font-display text-[17px] font-semibold text-white"><Logo />LaunchPAD</Link>
        <button className="ml-auto flex h-10 w-10 items-center justify-center rounded-md text-white hover:bg-white/10"
          onClick={() => setOpen(true)} aria-label="Open menu"><Menu size={20} /></button>
      </header>
      {open && (
        <div className="fixed inset-0 z-40 lg:hidden" role="dialog" aria-modal="true" aria-label="Menu">
          <button className="absolute inset-0 bg-black/40" onClick={() => setOpen(false)} aria-label="Close menu" />
          <div className="absolute inset-y-0 left-0 flex w-[280px] flex-col gap-6 overflow-y-auto bg-ink px-3 py-5">
            <div className="flex items-center justify-between px-3">
              <span className="flex items-center gap-2 font-display text-[17px] font-semibold text-white"><Logo />LaunchPAD</span>
              <button className="flex h-9 w-9 items-center justify-center rounded-sm text-white hover:bg-white/10" onClick={() => setOpen(false)}
                aria-label="Close menu"><X size={18} /></button>
            </div>
            <Links onPick={() => setOpen(false)} />
            <Footer />
          </div>
        </div>
      )}
    </>
  );
}
