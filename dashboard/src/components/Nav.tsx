"use client";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import clsx from "clsx";
import { Menu, X } from "lucide-react";
import { useState } from "react";
import { api, type Today } from "@/lib/api";

const LINKS = [
  { href: "/", label: "Today" },
  { href: "/applications", label: "Applications" },
  { href: "/coach", label: "IT coach" },
  { href: "/outreach", label: "Outreach" },
  { href: "/inbox", label: "Inbox" },
  { href: "/insights", label: "Insights" },
  { href: "/settings", label: "Settings" },
];

export default function Nav() {
  const path = usePathname();
  const [open, setOpen] = useState(false);
  const { data } = useQuery({ queryKey: ["today"], queryFn: () => api.get<Today>("/today"), refetchInterval: 30_000 });
  const badge = (href: string) =>
    href === "/applications" ? data?.needs_you.length : href === "/outreach" ? data?.drafts_waiting :
    href === "/inbox" ? data?.inbox_pending : href === "/coach" ? data?.packs_ready.length : 0;
  const live = data?.runner_mode === "live";

  return (
    <header className="sticky top-0 z-30 border-b border-line bg-paper/90 backdrop-blur">
      <div className="mx-auto flex h-16 max-w-page items-center gap-5 px-5 sm:px-8">
        <Link href="/" className="flex shrink-0 items-center gap-2.5 font-semibold tracking-tight">
          <img src="/icon.svg" alt="" className="h-7 w-7" />
          LaunchPAD
        </Link>
        <nav className="hidden flex-1 items-center gap-0.5 lg:flex" aria-label="Main">
          {LINKS.map((l) => {
            const active = l.href === "/" ? path === "/" : path.startsWith(l.href);
            const n = badge(l.href);
            return (
              <Link key={l.href} href={l.href}
                className={clsx("relative whitespace-nowrap rounded-lg px-2.5 py-2 text-sm transition-colors",
                  active ? "bg-white font-medium text-ink shadow-[0_0_0_1px_#DFE3EA]" : "text-slate hover:text-ink")}>
                {l.label}
                {!!n && <span className="ml-1.5 rounded-full bg-ink px-1.5 py-0.5 text-[11px] font-medium text-white">{n}</span>}
              </Link>
            );
          })}
        </nav>
        <div className="ml-auto hidden items-center gap-3 text-sm sm:flex">
          {data && (
            <span title={live ? "The Runner submits applications" : "The Runner fills forms but never presses Submit"}
              className={clsx("flex items-center gap-2 whitespace-nowrap rounded-full px-3 py-1",
                live ? "bg-runway/20 text-ink" : "bg-white text-slate shadow-[0_0_0_1px_#DFE3EA]")}>
              <span className={clsx("h-2 w-2 rounded-full", live ? "bg-runway" : "bg-slate/40")} />
              {live ? "Live" : "Practice mode"}
            </span>
          )}
          {data && <span className="hidden whitespace-nowrap text-slate xl:inline">AI ${data.cost.month_usd.toFixed(2)} of ${data.cost.budget_usd.toFixed(0)}</span>}
        </div>
        <button className="btn-ghost ml-auto sm:ml-0 lg:hidden" onClick={() => setOpen(!open)} aria-label="Menu">
          {open ? <X size={18} /> : <Menu size={18} />}
        </button>
      </div>
      {open && (
        <nav className="border-t border-line bg-paper px-5 py-2 lg:hidden">
          {LINKS.map((l) => (
            <Link key={l.href} href={l.href} onClick={() => setOpen(false)} className="block rounded-lg px-3 py-2.5 text-sm">
              {l.label}
            </Link>
          ))}
        </nav>
      )}
    </header>
  );
}
