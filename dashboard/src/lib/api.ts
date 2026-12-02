// Thin fetch client. Requests go to /api, which Next proxies to the LaunchPAD service on this Mac.

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

async function call<T>(method: string, path: string, body?: unknown): Promise<T> {
  const res = await fetch(`/api${path}`, {
    method,
    headers: body instanceof FormData || body === undefined ? undefined : { "Content-Type": "application/json" },
    body: body instanceof FormData ? body : body === undefined ? undefined : JSON.stringify(body),
  });
  if (!res.ok) {
    let detail = `Request failed (${res.status})`;
    try {
      const j = await res.json();
      if (typeof j.detail === "string") detail = j.detail;
    } catch {}
    throw new ApiError(res.status, detail);
  }
  return res.json() as Promise<T>;
}

export const api = {
  get: <T>(p: string) => call<T>("GET", p),
  post: <T>(p: string, b?: unknown) => call<T>("POST", p, b ?? {}),
  put: <T>(p: string, b: unknown) => call<T>("PUT", p, b),
  del: <T>(p: string) => call<T>("DELETE", p),
  upload: <T>(p: string, f: File) => {
    const fd = new FormData();
    fd.append("file", f);
    return call<T>("POST", p, fd);
  },
};

export type Job = {
  id: number; title: string; company: string; location: string; source: string; url: string | null;
  apply_url: string | null; ats: string; lane: string; category: string; job_type: string; is_it: boolean;
  pay_hourly: number | null; pay_min: number | null; pay_max: number | null; pay_period: string;
  status: string; filter_reason: string; score: number | null; reasons: string[]; posted_at: string | null;
  found_at: string | null; applied_at: string | null; applied_via: string; outcome: string;
  safety_flags: string[]; has_pack: boolean; description?: string; score_detail?: Record<string, unknown>;
};
export type QueueItem = {
  id: number; job: Job; planned_for: string; status: string; mode: string; attempts: number; message: string;
  has_screenshot: boolean; filled: string[]; unanswered: { label: string; options: string[]; type: string }[];
};
export type Pack = {
  id: number; job: Job; status: string; verdict: string | null; summary: string | null; error: string;
  created_at: string; has_resume: boolean; has_cover: boolean; ats_ok: boolean | null;
  fit?: any; resume?: any; cover_letter?: string; review?: any; referral?: any;
};
export type Outreach = {
  id: number; kind: string; platform: string; target: string; target_name: string; subject: string; body: string;
  status: string; result: string; source_note: string; job_id: number | null; created_at: string; sent_at: string | null;
};
export type Reminder = { id: number; job_id: number | null; kind: string; due_at: string; note: string; done: boolean };
export type Cost = { month_usd: number; budget_usd: number; today_usd: number; by_task: { task: string; calls: number; usd: number }[] };
export type Today = {
  profile_ready: boolean; runner_mode: string; target: number; applied_today: number; applied_week: number;
  interviews_week: number; queue: QueueItem[]; needs_you: QueueItem[]; packs_ready: Pack[]; drafts_waiting: number;
  inbox_pending: number; reminders: Reminder[]; search: { running: boolean; stage: string; last: any }; cost: Cost;
};
