"use client";
import { useEffect, useRef } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import toast from "react-hot-toast";
import clsx from "clsx";
import { Check, LogIn } from "lucide-react";
import { api } from "@/lib/api";

export type SignIn = { key: string; name: string; signed_in: boolean; how: "checked" | "you" | "unchecked"; checkable: boolean; at: string | null; pending: boolean };
type State = { sites: SignIn[]; window_open: boolean };

// One source of truth for site sign-ins. Polls quickly while the sign-in window is open,
// and says so the moment a site is connected.
export function useSignIns() {
  const qc = useQueryClient();
  const q = useQuery({ queryKey: ["signins"], queryFn: () => api.get<State>("/settings/signins"),
    refetchInterval: (query) => (query.state.data?.window_open ? 2500 : 30_000) });
  const prev = useRef<Record<string, boolean>>({});
  useEffect(() => {
    for (const s of q.data?.sites ?? []) {
      if (prev.current[s.key] === false && s.signed_in) {
        toast.success(`${s.name} connected`);
        qc.invalidateQueries({ queryKey: ["checklist"] });
      }
      prev.current[s.key] = s.signed_in;
    }
  }, [q.data, qc]);
  const open = useMutation({
    mutationFn: (site: string) => api.post<{ detail: string }>("/settings/login", { site }),
    onSuccess: (r) => { toast(r.detail, { duration: 7000 }); qc.invalidateQueries({ queryKey: ["signins"] }); },
    onError: (e: Error) => toast.error(e.message),
  });
  const mark = useMutation({
    mutationFn: ({ site, on }: { site: string; on: boolean }) => api.post(`/settings/signins/${site}/mark`, { signed_in: on }),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ["signins"] }); qc.invalidateQueries({ queryKey: ["checklist"] }); },
  });
  const close = useMutation({
    mutationFn: () => api.post("/settings/signins/close"),
    onSuccess: () => setTimeout(() => qc.invalidateQueries({ queryKey: ["signins"] }), 1500),
  });
  return { data: q.data, open, mark, close };
}

// A site's status and its one action, for a card or a list row.
export function SignInControl({ site, compact }: { site: string; compact?: boolean }) {
  const { data, open, mark } = useSignIns();
  const s = data?.sites.find((x) => x.key === site);
  if (!s) return null;
  if (s.signed_in) return (
    <span className="inline-flex items-center gap-1.5 text-sm text-fg">
      <span className="flex h-5 w-5 items-center justify-center rounded-full bg-blue text-white"><Check size={12} strokeWidth={3} aria-hidden="true" /></span>
      Signed in{s.how === "you" && !compact ? <button className="btn-ghost ml-1 min-h-0 text-xs" onClick={() => mark.mutate({ site, on: false })}>Undo</button> : null}
    </span>
  );
  if (s.pending) return (
    <span className="inline-flex items-center gap-2 text-sm text-orangeink">
      <span className="h-2 w-2 animate-pulse rounded-full bg-orange motion-reduce:animate-none" aria-hidden="true" />
      Waiting for you to sign in{!s.checkable && <button className="btn-ghost min-h-0 text-xs" onClick={() => mark.mutate({ site, on: true })}>I'm signed in</button>}
    </span>
  );
  return (
    <span className="inline-flex flex-wrap items-center gap-2">
      <button className="btn-quiet" onClick={() => open.mutate(site)} disabled={open.isPending}><LogIn size={14} aria-hidden="true" />Sign in</button>
      {!s.checkable && !compact && <button className="btn-ghost text-xs" onClick={() => mark.mutate({ site, on: true })}>Already signed in</button>}
    </span>
  );
}

// The full list (Settings > Connections).
export function SignInList() {
  const { data, close } = useSignIns();
  if (!data) return null;
  return (
    <div>
      {data.window_open && (
        <div className="mb-3 flex flex-wrap items-center gap-3 rounded-md border border-[#FAD3BD] bg-orangetint px-4 py-3 text-sm">
          <span className="flex-1">The sign-in window is open on your Mac. It closes by itself once you're signed in.</span>
          <button className="btn-quiet" onClick={() => close.mutate()}>I'm done, close it</button>
        </div>
      )}
      <ul className="panel">
        {data.sites.map((s) => (
          <li key={s.key} className="row">
            <span className="w-28 shrink-0 font-medium">{s.name}</span>
            <span className={clsx("flex-1 text-xs", s.signed_in ? "text-muted" : "text-muted")}>
              {s.signed_in ? (s.how === "checked" ? "Checked in the LaunchPAD browser" : "You marked this as signed in")
                : s.checkable ? "Not signed in" : "LaunchPAD can't check this site. Mark it once you've signed in."}</span>
            <SignInControl site={s.key} />
          </li>
        ))}
      </ul>
    </div>
  );
}
