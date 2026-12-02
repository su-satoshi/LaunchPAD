"use client";
import toast from "react-hot-toast";
import type { QueryClient } from "@tanstack/react-query";
import { api } from "@/lib/api";

// Approved messages wait 30 seconds before they go out. This toast lets you take them back.
export function undoToast(ids: number[], what: string, qc: QueryClient, seconds = 30) {
  toast((t) => (
    <span className="flex items-center gap-3">
      <span>{what} in {seconds}s.</span>
      <button className="font-semibold text-purple underline-offset-2 hover:underline" onClick={async () => {
        toast.dismiss(t.id);
        try {
          const r = await api.post<{ undone: number[] }>("/outreach/undo", { ids });
          toast(`Back to drafts (${r.undone.length})`);
        } catch (e) { toast.error((e as Error).message); }
        qc.invalidateQueries({ queryKey: ["outreach"] });
        qc.invalidateQueries({ queryKey: ["dashboard"] });
      }}>Undo</button>
    </span>
  ), { duration: seconds * 1000 });
}
