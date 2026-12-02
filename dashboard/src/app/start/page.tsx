"use client";
import Link from "next/link";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import toast from "react-hot-toast";
import clsx from "clsx";
import { Check } from "lucide-react";
import { Loading } from "@/components/ui";
import { api } from "@/lib/api";

function Step({ n, done, title, children }: { n: number; done: boolean; title: string; children: React.ReactNode }) {
  return (
    <li className="grid grid-cols-[40px_1fr] gap-4 border-b border-line py-6 last:border-0">
      <span className={clsx("flex h-9 w-9 items-center justify-center rounded-full text-sm font-semibold",
        done ? "bg-ok text-oncitrine" : "bg-surface text-fg shadow-[0_0_0_1px_#33294A]")}>
        {done ? <Check size={16} /> : n}
      </span>
      <div>
        <h2 className="text-[17px] font-semibold">{title}</h2>
        <div className="mt-1.5 text-[15px] leading-relaxed text-muted">{children}</div>
      </div>
    </li>
  );
}

export default function StartPage() {
  const qc = useQueryClient();
  const { data: prof } = useQuery({ queryKey: ["profile"], queryFn: () => api.get<any>("/settings/profile") });
  const { data: s } = useQuery({ queryKey: ["status"], queryFn: () => api.get<any>("/settings/status"), refetchInterval: 8000 });
  const upload = useMutation({ mutationFn: (f: File) => api.upload<any>("/settings/resume", f),
    onSuccess: () => { toast.success("Resume read"); qc.invalidateQueries({ queryKey: ["profile"] }); }, onError: (e: Error) => toast.error(e.message) });
  const build = useMutation({ mutationFn: () => api.post("/settings/profile/build"),
    onSuccess: () => { toast.success("Profile built"); qc.invalidateQueries({ queryKey: ["profile"] }); }, onError: (e: Error) => toast.error(e.message) });
  const search = useMutation({ mutationFn: () => api.post("/search"), onSuccess: () => toast("First search started. Watch Today fill up.") });
  if (!prof || !s) return <Loading />;
  const answers = Object.values(prof.master.answers ?? {}).filter(Boolean).length;

  return (
    <div className="mx-auto max-w-2xl">
      <h1 className="h1">Get LaunchPAD ready</h1>
      <p className="mt-2 text-[15px] leading-relaxed text-muted">
        About fifteen minutes, once. After that it searches, applies to part-time and casual roles for you across the
        day, and prepares your IT applications for you to review.
      </p>
      <ol className="mt-6">
        <Step n={1} done={!!prof.has_resume_text} title="Add your resume">
          <label className="btn-quiet mt-2 cursor-pointer">{prof.resume_filename ? "Replace resume" : "Upload resume"}
            <input type="file" accept=".pdf,.docx,.txt,.md" className="sr-only" onChange={(e) => e.target.files?.[0] && upload.mutate(e.target.files[0])} />
          </label>
          {prof.resume_filename && <span className="ml-3 text-sm">{prof.resume_filename}</span>}
        </Step>
        <Step n={2} done={prof.ready} title="Turn it into your profile">
          Every resume, letter and form answer is written only from this profile, so check it carefully.
          <div className="mt-3 flex gap-2">
            <button className="btn-primary" onClick={() => build.mutate()} disabled={!prof.has_resume_text || build.isPending}>
              {build.isPending ? "Building, about a minute…" : prof.ready ? "Rebuild" : "Build my profile"}</button>
            {prof.ready && <Link className="btn-quiet" href="/settings?tab=profile">Check it</Link>}
          </div>
        </Step>
        <Step n={3} done={answers >= 6} title="Answer the usual application questions">
          Work rights, availability, weekends, licence, pay expectations. {answers} answered so far.
          <div className="mt-3"><Link className="btn-quiet" href="/settings?tab=profile">Fill in answers</Link></div>
        </Step>
        <Step n={4} done={false} title="Choose what to look for">
          LaunchPAD applies to retail, hospitality, warehouse, data annotation and design jobs for you. For IT jobs it writes everything and you apply.
          Pay floor $30/hr for non-IT roles.
          <div className="mt-3"><Link className="btn-quiet" href="/settings?tab=preferences">Review preferences</Link></div>
        </Step>
        <Step n={5} done={s.gmail_connected && s.ntfy} title="Connect Gmail and your phone">
          Gmail lets LaunchPAD spot interview invites and send emails you approve. Phone alerts tell you when it needs you.
          <div className="mt-3"><Link className="btn-quiet" href="/settings?tab=connections">Open connections</Link></div>
        </Step>
        <Step n={6} done={s.browser.profile_exists} title="Sign in to job sites once">
          LinkedIn, Seek and Indeed, in the LaunchPAD Chrome window. Your passwords stay with Chrome.
          <div className="mt-3"><Link className="btn-quiet" href="/settings?tab=connections">Sign in</Link></div>
        </Step>
        <Step n={7} done={false} title="Find your first jobs in test mode">
          Forms are filled but not sent until you switch to live.
          <div className="mt-3"><button className="btn-primary" onClick={() => search.mutate()} disabled={!prof.ready}>Find jobs now</button></div>
        </Step>
      </ol>
    </div>
  );
}
