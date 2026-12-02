"use client";
import { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { LockKeyhole } from "lucide-react";
import { api } from "@/lib/api";

export type AuthStatus = { enabled: boolean; two_factor: boolean; signed_in: boolean; recovery_left: number; locked_for: number };

export function useAuth() {
  return useQuery({ queryKey: ["auth"], queryFn: () => api.get<AuthStatus>("/auth/status"), staleTime: 60_000 });
}

function SignIn({ twoFactor }: { twoFactor: boolean }) {
  const qc = useQueryClient();
  const [password, setPassword] = useState("");
  const [code, setCode] = useState("");
  const [needCode, setNeedCode] = useState(twoFactor);
  const [error, setError] = useState("");
  const login = useMutation({
    mutationFn: () => api.post("/auth/login", { password, code }),
    onSuccess: () => { setPassword(""); setCode(""); qc.clear(); qc.invalidateQueries(); },
    onError: (e: Error) => { setError(e.message); if (/6-digit/.test(e.message)) setNeedCode(true); },
  });
  return (
    <div className="flex min-h-screen items-center justify-center bg-ink px-5">
      <form className="w-full max-w-sm rounded-3xl bg-surface p-7" onSubmit={(e) => { e.preventDefault(); setError(""); login.mutate(); }}>
        {/* eslint-disable-next-line @next/next/no-img-element */}
        <img src="/logo.png" alt="" width={40} height={40} className="h-10 w-10 rounded-lg bg-ink p-1" />
        <h1 className="h1 mt-4 text-[26px]">Sign in to LaunchPAD</h1>
        <label className="mt-6 block text-sm font-medium">Password
          <input className="input mt-1.5" type="password" autoComplete="current-password" autoFocus required value={password}
            onChange={(e) => setPassword(e.target.value)} /></label>
        {needCode && (
          <label className="mt-4 block text-sm font-medium">Code from your authenticator app
            <input className="input mt-1.5 tracking-[0.3em]" inputMode="numeric" autoComplete="one-time-code" value={code}
              onChange={(e) => setCode(e.target.value)} placeholder="123456" />
            <span className="mt-1 block text-xs font-normal text-muted">Lost your phone? Enter one of your recovery codes instead.</span></label>
        )}
        {error && <p className="mt-3 text-sm text-bad" role="alert">{error}</p>}
        <button className="btn-primary mt-6 w-full" disabled={login.isPending}><LockKeyhole size={15} />{login.isPending ? "Checking..." : "Sign in"}</button>
        <p className="mt-4 text-xs text-muted">Locked out? On this Mac, run <code className="rounded bg-raised px-1">launchpad reset-login</code> in the LaunchPAD folder.</p>
      </form>
    </div>
  );
}

// Shows the sign-in screen instead of the app when sign-in is on and you're signed out.
export default function AuthGate({ children }: { children: React.ReactNode }) {
  const qc = useQueryClient();
  const { data, isLoading } = useAuth();
  useEffect(() => {
    const on = () => qc.invalidateQueries({ queryKey: ["auth"] });
    window.addEventListener("lp-signed-out", on);
    return () => window.removeEventListener("lp-signed-out", on);
  }, [qc]);
  if (isLoading) return null;
  if (data?.enabled && !data.signed_in) return <SignIn twoFactor={data.two_factor} />;
  return <>{children}</>;
}
