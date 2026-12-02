"use client";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import toast from "react-hot-toast";
import { api, type Lanes, type Prefs } from "@/lib/api";

export function usePrefs() {
  return useQuery({ queryKey: ["prefs"], queryFn: () => api.get<Prefs>("/settings/preferences") });
}

// The two switches: runner = Auto-apply (part-time / casual), coach = IT jobs.
export function useLanes() {
  const qc = useQueryClient();
  const prefs = usePrefs();
  const lanes: Lanes = prefs.data?.lanes ?? { runner: true, coach: true };
  const set = useMutation({
    mutationFn: (b: Partial<Lanes>) => api.put<Lanes>("/settings/lanes", b),
    onSuccess: (r, b) => {
      const [k, v] = Object.entries(b)[0];
      toast(`${k === "runner" ? "Auto-apply" : "IT jobs"} switched ${v ? "on" : "off"}`);
      qc.invalidateQueries({ queryKey: ["prefs"] });
      qc.invalidateQueries({ queryKey: ["dashboard"] });
      qc.invalidateQueries({ queryKey: ["queue"] });
    },
    onError: (e: Error) => toast.error(e.message),
  });
  return { lanes, set: (b: Partial<Lanes>) => set.mutate(b), loading: prefs.isLoading };
}
