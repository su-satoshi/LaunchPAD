"use client";
import Link from "next/link";
import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import clsx from "clsx";
import { Check } from "lucide-react";
import { api, type Checklist } from "@/lib/api";

// First-run setup, in the order that matters. Hides itself once everything is done (or you dismiss it).
export default function SetupChecklist() {
  const qc = useQueryClient();
  const [all, setAll] = useState(false);
  const { data } = useQuery({ queryKey: ["checklist"], queryFn: () => api.get<Checklist>("/checklist"), refetchInterval: 60_000 });
  const tick = useMutation({
    mutationFn: (b: Record<string, boolean>) => api.post("/checklist", b),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["checklist"] }),
  });
  if (!data || data.dismissed || data.done === data.total) return null;
  const next = data.items.find((i) => !i.done);
  // show the next three steps only (fewer choices), the rest on request
  const shown = all ? data.items : data.items.filter((i) => !i.done).slice(0, 3);
  return (
    <section className="panel mb-6 p-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="h2">Finish setting up</h2>
          <p className="text-sm text-muted">{data.done} of {data.total} done. Each step makes the next one work.</p>
        </div>
        <button className="btn-ghost text-[13px]" onClick={() => tick.mutate({ dismissed: true })}>Hide</button>
      </div>
      <div className="mt-3 h-1.5 rounded-full bg-raised"><div className="h-1.5 rounded-full bg-blue" style={{ width: `${(data.done / data.total) * 100}%` }} /></div>
      <ol className={clsx("mt-4 grid gap-x-6 gap-y-1", all && "md:grid-cols-2")}>
        {shown.map((i) => (
          <li key={i.key} className="flex items-center gap-3 py-1.5">
            <button type="button" disabled={!i.manual} onClick={() => i.manual && tick.mutate({ [i.key]: !i.done })}
              aria-label={i.manual ? `Mark "${i.label}" ${i.done ? "not done" : "done"}` : undefined}
              className={clsx("flex h-5 w-5 shrink-0 items-center justify-center rounded-full border",
                i.done ? "border-blue bg-blue text-white" : i === next ? "border-2 border-orange" : "border-[#CFCFCF]", i.manual && "cursor-pointer")}>
              {i.done && <Check size={12} strokeWidth={3} />}
            </button>
            <Link href={i.href} className={clsx("text-sm", i.done ? "text-muted line-through" : i === next ? "font-medium text-fg hover:text-blue" : "text-fg hover:text-blue")}>{i.label}</Link>
          </li>
        ))}
      </ol>
      <button className="mt-2 text-[13px] font-medium text-blue hover:underline" onClick={() => setAll(!all)}>
        {all ? "Show only the next steps" : `Show all ${data.total} steps`}</button>
    </section>
  );
}
