"use client";
import Link from "next/link";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import clsx from "clsx";
import { Check } from "lucide-react";
import { api, type Checklist } from "@/lib/api";

// First-run setup, in the order that matters. Hides itself once everything is done (or you dismiss it).
export default function SetupChecklist() {
  const qc = useQueryClient();
  const { data } = useQuery({ queryKey: ["checklist"], queryFn: () => api.get<Checklist>("/checklist"), refetchInterval: 60_000 });
  const tick = useMutation({
    mutationFn: (b: Record<string, boolean>) => api.post("/checklist", b),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["checklist"] }),
  });
  if (!data || data.dismissed || data.done === data.total) return null;
  const next = data.items.find((i) => !i.done);
  return (
    <section className="panel mb-6 p-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="h2">Finish setting up</h2>
          <p className="text-sm text-muted">{data.done} of {data.total} done. Each step makes the next one work.</p>
        </div>
        <button className="btn-ghost text-[13px]" onClick={() => tick.mutate({ dismissed: true })}>Hide</button>
      </div>
      <div className="mt-3 h-1.5 rounded-full bg-raised"><div className="h-1.5 rounded-full bg-purple" style={{ width: `${(data.done / data.total) * 100}%` }} /></div>
      <ol className="mt-4 grid gap-x-6 gap-y-1 md:grid-cols-2">
        {data.items.map((i) => (
          <li key={i.key} className="flex items-center gap-3 py-1.5">
            <button type="button" disabled={!i.manual} onClick={() => i.manual && tick.mutate({ [i.key]: !i.done })}
              aria-label={i.manual ? `Mark "${i.label}" ${i.done ? "not done" : "done"}` : undefined}
              className={clsx("flex h-5 w-5 shrink-0 items-center justify-center rounded-full border",
                i.done ? "border-purple bg-purple text-white" : "border-[#D6D4DE]", i.manual && "cursor-pointer")}>
              {i.done && <Check size={12} strokeWidth={3} />}
            </button>
            <Link href={i.href} className={clsx("text-sm", i.done ? "text-muted line-through" : i === next ? "font-medium text-fg hover:text-purple" : "text-fg hover:text-purple")}>{i.label}</Link>
          </li>
        ))}
      </ol>
    </section>
  );
}
