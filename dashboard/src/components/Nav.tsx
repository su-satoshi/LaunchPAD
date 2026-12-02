"use client";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import clsx from "clsx";
import { Activity, GraduationCap, Inbox, ListChecks, Settings, Wallet } from "lucide-react";
import { api, type Today } from "@/lib/api";

const LINKS = [
  { href: "/", label: "Today", icon: Activity },
  { href: "/applications", label: "Auto-apply", icon: ListChecks },
  { href: "/coach", label: "IT jobs", icon: GraduationCap },
  { href: "/outreach", label: "Messages" },
  { href: "/inbox", label: "Email", icon: Inbox },
  { href: "/insights", label: "Results" },
  { href: "/settings", label: "Settings", icon: Settings },
];
const MOBILE = ["/", "/applications", "/coach", "/inbox", "/settings"];

export function Logo() {
  return (
    <span className="flex h-7 w-7 items-center justify-center rounded-lg bg-ink">
      <svg aria-hidden="true" width="14" height="14" viewBox="0 0 24 24" fill="#FDF4D2"><path d="M12 2l7 12h-5v8h-4v-8H5z" /></svg>
    </span>
  );
}

export default function Nav() {
  const path = usePathname();
  const { data } = useQuery({ queryKey: ["today"], queryFn: () => api.get<Today>("/today"), refetchInterval: 30_000 });
  const badge = (href: string) =>
    href === "/applications" ? data?.needs_you.length : href === "/outreach" ? data?.drafts_waiting :
    href === "/inbox" ? data?.inbox_pending : href === "/coach" ? data?.packs_ready.length : 0;
  const active = (href: string) => (href === "/" ? path === "/" : path.startsWith(href));
  const live = data?.runner_mode === "live";

  return (
    <>
      <header className="sticky top-0 z-30 border-b border-line bg-surface/95 backdrop-blur">
        <div className="flex h-14 items-center gap-3 px-5 sm:px-6">
          <Link href="/" className="flex items-center gap-2 font-display text-[17px] font-semibold tracking-tight"><Logo />LaunchPAD</Link>
          {data && (
            <div className="ml-auto flex items-center gap-2">
              <Link href="/settings?tab=connections"
                className={clsx("chip py-1", live ? "border-[#BFD9C8] bg-[#EAF4EE] text-ok" : "border-[#D9CFE6] bg-[#F1EDF6] text-plum")}>
                <span className={clsx("h-1.5 w-1.5 rounded-full", live ? "bg-ok" : "bg-lilac")} />
                {live ? "Live" : "Test mode"}
              </Link>
              <Link href="/settings?tab=connections" className="chip hidden border-line bg-surface py-1 text-muted hover:text-fg sm:inline-flex"
                title="AI spend this month">
                <Wallet size={13} aria-hidden="true" />${data.cost.month_usd.toFixed(2)} of ${data.cost.budget_usd.toFixed(0)}
              </Link>
            </div>
          )}
        </div>
        <nav aria-label="Main" className="hidden gap-1 overflow-x-auto px-3 sm:px-4 lg:flex">
          {LINKS.map((l) => {
            const n = badge(l.href);
            const on = active(l.href);
            return (
              <Link key={l.href} href={l.href} aria-current={on ? "page" : undefined}
                className={clsx("-mb-px flex items-center gap-1.5 whitespace-nowrap border-b-2 px-3 pb-2.5 pt-1.5 text-sm transition-colors",
                  on ? "border-ink font-medium text-fg" : "border-transparent text-muted hover:text-fg")}>
                {l.label}
                {!!n && <span className="rounded-full bg-[#E4EEF7] px-1.5 text-[11px] font-semibold text-skyink">{n}</span>}
              </Link>
            );
          })}
        </nav>
      </header>

      <nav aria-label="Main" className="fixed inset-x-0 bottom-0 z-30 flex border-t border-line bg-surface/95 px-1 pb-[max(env(safe-area-inset-bottom),8px)] pt-1.5 backdrop-blur lg:hidden">
        {LINKS.filter((l) => MOBILE.includes(l.href)).map((l) => {
          const on = active(l.href);
          const n = badge(l.href);
          const Icon = l.icon!;
          return (
            <Link key={l.href} href={l.href} aria-current={on ? "page" : undefined}
              className={clsx("relative flex min-h-[48px] flex-1 flex-col items-center justify-center gap-1 text-[11px] font-medium", on ? "text-fg" : "text-muted")}>
              <Icon size={20} aria-hidden="true" />
              {l.href === "/settings" ? "More" : l.label}
              {!!n && <span className="absolute right-[24%] top-0.5 h-2 w-2 rounded-full bg-[#6F9BC2]" />}
            </Link>
          );
        })}
      </nav>
    </>
  );
}
