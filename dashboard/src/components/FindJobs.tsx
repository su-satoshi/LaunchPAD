"use client";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import toast from "react-hot-toast";
import { RefreshCw } from "lucide-react";
import { api } from "@/lib/api";

// The one action every empty list leads to: run a search now.
export default function FindJobs({ label = "Find new jobs" }: { label?: string }) {
  const qc = useQueryClient();
  const go = useMutation({
    mutationFn: () => api.post<{ started: boolean }>("/search"),
    onSuccess: () => { toast("Searching. New jobs show up here in a few minutes."); qc.invalidateQueries({ queryKey: ["dashboard"] }); },
    onError: (e: Error) => toast.error(e.message),
  });
  return (
    <button className="btn-primary" onClick={() => go.mutate()} disabled={go.isPending}>
      <RefreshCw size={14} className={go.isPending ? "animate-spin" : ""} aria-hidden="true" />{label}
    </button>
  );
}
