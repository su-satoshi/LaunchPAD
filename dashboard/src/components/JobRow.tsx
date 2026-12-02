import type { ReactNode } from "react";
import { Building2, MapPin } from "lucide-react";
import type { Job } from "@/lib/api";

// Company initials in a small square, like a logo slot.
export function CompanyMark({ name }: { name: string }) {
  const initials = name.split(/\s+/).filter(Boolean).slice(0, 2).map((w) => w[0]).join("").toUpperCase() || "?";
  return (
    <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-lg border border-line bg-raised font-display text-[13px] font-semibold text-fg" aria-hidden="true">
      {initials}
    </span>
  );
}

export function JobMeta({ job, extra }: { job: Job; extra?: ReactNode }) {
  return (
    <p className="mt-0.5 flex min-w-0 flex-wrap items-center gap-x-3 gap-y-0.5 text-[13px] text-muted">
      <span className="flex items-center gap-1"><Building2 size={13} aria-hidden="true" />{job.company}</span>
      {job.location && <span className="flex items-center gap-1"><MapPin size={13} aria-hidden="true" />{job.location}</span>}
      {extra}
    </p>
  );
}

// One job as a white card: mark, title, meta, a chip on the right and actions underneath.
export function JobCard({ job, chip, actions, note }: { job: Job; chip?: ReactNode; actions?: ReactNode; note?: ReactNode }) {
  return (
    <li className="panel p-4">
      <div className="flex items-start gap-3.5">
        <CompanyMark name={job.company} />
        <div className="min-w-0 flex-1">
          <div className="flex items-start justify-between gap-3">
            <p className="min-w-0 truncate font-semibold">{job.title}</p>
            {chip}
          </div>
          <JobMeta job={job} />
          {note && <p className="mt-2 text-[13px] leading-relaxed text-muted">{note}</p>}
          {actions && <div className="mt-3 flex flex-wrap gap-2">{actions}</div>}
        </div>
      </div>
    </li>
  );
}

const ROUTE: Record<string, string> = { ats: "Applies on company site", site: "Company site, you submit", email: "Applies by email", none: "No direct route" };

// How LaunchPAD applies to this job (boards are only used to find it)
export function RouteChip({ job }: { job: Job }) {
  if (!job.route) return null;
  return (
    <span title={job.route_note} className={"chip " + (job.route === "none" ? "border-line bg-raised text-muted" : "border-tintline bg-tint text-purpledark")}>
      {ROUTE[job.route] ?? job.route}{job.route === "email" && job.route_email ? `: ${job.route_email}` : ""}
    </span>
  );
}
