"use client";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import clsx from "clsx";
import {
  BriefcaseBusiness, Gauge, GraduationCap, Laptop, Mail, Menu, MessagesSquare, Mic, Settings, ShieldAlert, Wallet, X,
} from "lucide-react";
import { api, type Dashboard } from "@/lib/api";

const GROUPS = [
  { name: "Apply", links: [
    { href: "/", label: "Dashboard", icon: Gauge },
    { href: "/applications", label: "Auto-apply", icon: BriefcaseBusiness, note: "Part-time and casual" },
    { href: "/coach", label: "IT jobs", icon: Laptop },
    { href: "/checks", label: "Human check", icon: ShieldAlert },
    { href: "/jobs", label: "All jobs", icon: GraduationCap },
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
  return (
    <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-purple">
      <svg aria-hidden="true" width="15" height="15" viewBox="0 0 24 24" fill="#FFFFFF"><path d="M12 2l7 12h-5v8h-4v-8H5z" /></svg>
    </span>
  );
}

function Links({ onPick }: { onPick?: () => void }) {
  const path = usePathname();
  const { data } = useQuery({ queryKey: ["dashboard"], queryFn: () => api.get<Dashboard>("/dashboard"), refetchInterval: 30_000 });
  const badge: Record<string, number | undefined> = data ? {
    "/applications": data.waiting - data.checks, "/coach": data.packs.ready, "/checks": data.checks,
    "/social": Object.values(data.social).reduce((n, s) => n + s.drafts + s.new_replies, 0),
    "/inbox": data.email.inbox_pending + data.email.drafts, "/interview": data.coach.upcoming.length,
  } : {};
  const active = (href: string) => (href === "/" ? path === "/" : path.startsWith(href));
  return (
    <nav aria-label="Main" className="flex flex-col gap-5">
      {GROUPS.map((g) => (
        <div key={g.name}>
          <p className="mb-1.5 px-3 text-[11px] font-medium text-white/40">{g.name}</p>
          <ul className="flex flex-col gap-0.5">
            {g.links.map((l) => {
              const on = active(l.href);
              const n = badge[l.href];
              return (
                <li key={l.href}>
                  <Link href={l.href} onClick={onPick} aria-current={on ? "page" : undefined}
                    className={clsx("flex items-center gap-3 rounded-xl px-3 py-2 text-sm transition-colors",
                      on ? "bg-white/10 font-medium text-white" : "text-white/65 hover:bg-white/5 hover:text-white")}>
                    <l.icon size={17} className={on ? "text-purplesoft" : ""} aria-hidden="true" />
                    <span className="flex-1">{l.label}</span>
                    {!!n && n > 0 && <span className={clsx("min-w-[20px] rounded-full px-1.5 text-center text-[11px] font-semibold",
                      l.href === "/checks" ? "bg-purple text-white" : "bg-white/15 text-white")}>{n}</span>}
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

function Footer() {
  const { data } = useQuery({ queryKey: ["dashboard"], queryFn: () => api.get<Dashboard>("/dashboard"), refetchInterval: 30_000 });
  if (!data) return null;
  const live = data.mode === "live";
  const m = data.costs.month;
  return (
    <div className="mt-auto flex flex-col gap-3">
      <Link href="/settings?tab=connections" className="rounded-xl border border-white/10 px-3.5 py-3 hover:border-white/25">
        <p className="flex items-center gap-2 text-[13px] font-medium text-white">
          <span className={clsx("h-2 w-2 rounded-full", live ? "bg-purplesoft" : "bg-white/40")} />
          {live ? "Live: sending applications" : "Test mode: nothing is sent"}
        </p>
      </Link>
      <Link href="/costs" className="px-1">
        <span className="flex justify-between text-xs text-white/55"><span>AI spend this month</span>
          <span className="text-white">${m.spent.toFixed(2)} of ${m.cap.toFixed(0)}</span></span>
        <span className="mt-1.5 block h-1.5 rounded-full bg-white/10">
          <span className="block h-1.5 rounded-full bg-purplesoft" style={{ width: `${Math.min(100, m.pct)}%` }} /></span>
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
      <aside className="fixed inset-y-0 left-0 z-30 hidden w-[244px] flex-col gap-7 overflow-y-auto bg-ink px-3 py-5 lg:flex">
        <Link href="/" className="flex items-center gap-2.5 px-3 font-display text-[18px] font-semibold tracking-tight text-white"><Logo />LaunchPAD</Link>
        <Links />
        <Footer />
      </aside>

      <header className="sticky top-0 z-30 flex h-14 items-center gap-3 bg-ink px-4 lg:hidden">
        <Link href="/" className="flex items-center gap-2 font-display text-[17px] font-semibold text-white"><Logo />LaunchPAD</Link>
        <button className="ml-auto flex h-10 w-10 items-center justify-center rounded-xl text-white hover:bg-white/10"
          onClick={() => setOpen(true)} aria-label="Open menu"><Menu size={20} /></button>
      </header>
      {open && (
        <div className="fixed inset-0 z-40 lg:hidden" role="dialog" aria-modal="true" aria-label="Menu">
          <button className="absolute inset-0 bg-black/40" onClick={() => setOpen(false)} aria-label="Close menu" />
          <div className="absolute inset-y-0 left-0 flex w-[280px] flex-col gap-6 overflow-y-auto bg-ink px-3 py-5">
            <div className="flex items-center justify-between px-3">
              <span className="flex items-center gap-2 font-display text-[17px] font-semibold text-white"><Logo />LaunchPAD</span>
              <button className="flex h-9 w-9 items-center justify-center rounded-lg text-white hover:bg-white/10" onClick={() => setOpen(false)}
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
