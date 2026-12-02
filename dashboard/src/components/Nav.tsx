"use client";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import clsx from "clsx";
import { Activity, BarChart3, GraduationCap, Inbox, ListChecks, Send, Settings } from "lucide-react";
import { api, type Today } from "@/lib/api";

const LINKS = [
  { href: "/", label: "Today", short: "Today", icon: Activity },
  { href: "/applications", label: "Auto-apply", short: "Auto-apply", icon: ListChecks },
  { href: "/coach", label: "IT jobs", short: "IT jobs", icon: GraduationCap },
  { href: "/outreach", label: "Messages", short: "Messages", icon: Send },
  { href: "/inbox", label: "Email", short: "Email", icon: Inbox },
  { href: "/insights", label: "Results", short: "Results", icon: BarChart3 },
  { href: "/settings", label: "Settings", short: "More", icon: Settings },
];
const MOBILE = ["/", "/applications", "/coach", "/inbox", "/settings"];

function Logo() {
  return (
    <span className="flex h-8 w-8 items-center justify-center rounded-[10px] bg-citrine">
      <svg aria-hidden="true" width="16" height="16" viewBox="0 0 24 24" fill="#1A1600"><path d="M12 2l7 12h-5v8h-4v-8H5z" /></svg>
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
  const spend = data ? Math.min(100, (data.cost.month_usd / Math.max(1, data.cost.budget_usd)) * 100) : 0;

  return (
    <>
      {/* desktop rail */}
      <aside className="sticky top-0 hidden h-screen w-[248px] shrink-0 flex-col gap-6 border-r border-line px-4 py-6 lg:flex">
        <Link href="/" className="flex items-center gap-2.5 px-2 font-display text-lg font-bold tracking-tight"><Logo />LaunchPAD</Link>
        <nav aria-label="Main" className="flex flex-col gap-0.5">
          {LINKS.map((l) => {
            const n = badge(l.href);
            const on = active(l.href);
            return (
              <Link key={l.href} href={l.href} aria-current={on ? "page" : undefined}
                className={clsx("flex items-center gap-3 rounded-xl px-3 py-2.5 text-sm transition-colors",
                  on ? "bg-raised font-semibold text-fg" : "text-muted hover:bg-raised/60 hover:text-fg")}>
                <l.icon size={18} className={on ? "text-citrine" : ""} aria-hidden="true" />
                <span className="flex-1">{l.label}</span>
                {!!n && <span className="min-w-[22px] rounded-full bg-line px-1.5 py-0.5 text-center text-[11px] font-semibold text-fg">{n}</span>}
              </Link>
            );
          })}
        </nav>
        {data && (
          <div className="mt-auto flex flex-col gap-3">
            <Link href="/settings?tab=connections" className="rounded-2xl border border-line bg-raised p-3.5 transition-colors hover:border-muted/50">
              <div className="flex items-center justify-between text-[13px] font-semibold">
                {live ? "Live" : "Test mode"}
                <span className={clsx("relative h-5 w-9 rounded-full", live ? "bg-citrine" : "bg-line")}>
                  <span className={clsx("absolute top-[3px] h-3.5 w-3.5 rounded-full transition-all", live ? "left-[19px] bg-oncitrine" : "left-[3px] bg-muted")} />
                </span>
              </div>
              <p className="mt-1.5 text-xs leading-snug text-muted">
                {live ? "Applications are being sent." : "Forms are filled but not sent. Go live when you're happy."}
              </p>
            </Link>
            <div className="px-1.5">
              <div className="flex justify-between text-xs text-muted"><span>AI spend</span>
                <span className="text-fg">${data.cost.month_usd.toFixed(2)} of ${data.cost.budget_usd.toFixed(0)}</span></div>
              <div className="mt-1.5 h-1.5 rounded-full bg-line"><div className="h-1.5 rounded-full bg-blush" style={{ width: `${spend}%` }} /></div>
            </div>
          </div>
        )}
      </aside>

      {/* phone: top bar + bottom tabs */}
      <header className="sticky top-0 z-30 flex h-14 items-center gap-2.5 border-b border-line bg-ground/90 px-5 backdrop-blur lg:hidden">
        <Logo /><span className="font-display text-[17px] font-bold">LaunchPAD</span>
        {data && <span className="ml-auto rounded-full border border-line px-2.5 py-1 text-xs text-muted">{live ? "Live" : "Test mode"}</span>}
      </header>
      <nav aria-label="Main" className="fixed inset-x-0 bottom-0 z-30 flex border-t border-line bg-surface/95 px-1 pb-[max(env(safe-area-inset-bottom),8px)] pt-1.5 backdrop-blur lg:hidden">
        {LINKS.filter((l) => MOBILE.includes(l.href)).map((l) => {
          const on = active(l.href);
          const n = badge(l.href);
          return (
            <Link key={l.href} href={l.href} aria-current={on ? "page" : undefined}
              className={clsx("relative flex min-h-[48px] flex-1 flex-col items-center justify-center gap-1 text-[11px] font-medium", on ? "text-citrine" : "text-muted")}>
              <l.icon size={20} aria-hidden="true" />
              {l.short}
              {!!n && <span className="absolute right-[22%] top-0.5 h-2 w-2 rounded-full bg-citrine" />}
            </Link>
          );
        })}
      </nav>
    </>
  );
}
