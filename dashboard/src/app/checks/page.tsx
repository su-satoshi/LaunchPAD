"use client";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import toast from "react-hot-toast";
import { ExternalLink, Image as ImageIcon, ShieldCheck } from "lucide-react";
import { Empty, Loading, PageHead } from "@/components/ui";
import { CompanyMark, JobMeta } from "@/components/JobRow";
import { api, type QueueItem } from "@/lib/api";
import { ago } from "@/lib/format";

const WHAT: Record<string, string> = {
  captcha: "CAPTCHA",
  login: "Sign-in needed",
};

export default function ChecksPage() {
  const qc = useQueryClient();
  const { data, isLoading } = useQuery({ queryKey: ["checks"], queryFn: () => api.get<QueueItem[]>("/runner/checks"), refetchInterval: 10_000 });
  const act = useMutation({
    mutationFn: ({ id, path }: { id: number; path: string }) => api.post<{ detail?: string }>(`/runner/items/${id}/${path}`),
    onSuccess: (r, v) => {
      toast(r.detail ?? (v.path === "skip" ? "Skipped" : "Marked as applied"), { duration: 6000 });
      qc.invalidateQueries({ queryKey: ["checks"] });
      qc.invalidateQueries({ queryKey: ["dashboard"] });
    },
    onError: (e: Error) => toast.error(e.message),
  });
  return (
    <div>
      <PageHead title="Human check">
        The bot first waits a few minutes for you on the spot. If a CAPTCHA or sign-in still blocks it, the application
        lands here as a last resort. Press Solve, finish the check in the window that opens on your Mac, and the bot
        carries on filling and submitting by itself.
      </PageHead>
      {isLoading ? <Loading /> : !data?.length ? (
        <Empty><span className="flex items-center gap-2"><ShieldCheck size={16} className="text-purple" />Nothing is blocked. The bot is applying on its own.</span></Empty>
      ) : (
        <ul className="flex flex-col gap-3">
          {data.map((q) => (
            <li key={q.id} className="panel p-5">
              <div className="flex items-start gap-3.5">
                <CompanyMark name={q.job.company} />
                <div className="min-w-0 flex-1">
                  <div className="flex flex-wrap items-start justify-between gap-2">
                    <p className="min-w-0 truncate font-semibold">{q.job.title}</p>
                    <span className="chip border-ink bg-ink text-white">{WHAT[q.blocker] ?? "Check"}</span>
                  </div>
                  <JobMeta job={q.job} extra={<span>{ago(q.updated_at)}</span>} />
                  <p className="mt-2 text-sm text-muted">{q.message}</p>
                  <div className="mt-4 flex flex-wrap gap-2">
                    <button className="btn-primary" onClick={() => act.mutate({ id: q.id, path: "solve" })} disabled={act.isPending}>
                      Solve, then let the bot finish
                    </button>
                    {q.has_screenshot && <a className="btn-quiet" href={`/api/files/screenshot/${q.id}`} target="_blank" rel="noreferrer"><ImageIcon size={14} />What it saw</a>}
                    {q.job.apply_url && <a className="btn-quiet" href={q.job.apply_url} target="_blank" rel="noreferrer noopener"><ExternalLink size={14} />Job ad</a>}
                    <button className="btn-ghost" onClick={() => act.mutate({ id: q.id, path: "submitted" })}>I applied myself</button>
                    <button className="btn-ghost" onClick={() => act.mutate({ id: q.id, path: "skip" })}>Skip</button>
                  </div>
                </div>
              </div>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
