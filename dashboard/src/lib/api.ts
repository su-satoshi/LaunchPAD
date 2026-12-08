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
    // X-LaunchPAD marks requests from this dashboard; the API refuses writes without it (CSRF guard)
    headers: body instanceof FormData || body === undefined ? { "X-LaunchPAD": "1" } : { "Content-Type": "application/json", "X-LaunchPAD": "1" },
    credentials: "same-origin",
    body: body instanceof FormData ? body : body === undefined ? undefined : JSON.stringify(body),
  });
  if (res.status === 401 && typeof window !== "undefined" && !path.startsWith("/auth/")) {
    window.dispatchEvent(new Event("lp-signed-out"));      // AuthGate shows the sign-in screen
  }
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
  safety_flags: string[]; has_pack: boolean; description?: string;
  route: string; route_url: string | null; route_email: string; route_note: string; company_site: string | null; score_detail?: Record<string, unknown>;
};
export type QueueItem = {
  id: number; job: Job; planned_for: string; status: string; mode: string; attempts: number; message: string;
  has_screenshot: boolean; blocker: string; updated_at?: string; filled: string[]; unanswered: { label: string; options: string[]; type: string }[];
};
export type Pack = {
  id: number; job: Job; status: string; verdict: string | null; summary: string | null; error: string;
  created_at: string; has_resume: boolean; has_cover: boolean; ats_ok: boolean | null;
  fit?: any; resume?: any; cover_letter?: string; review?: any; referral?: any;
};
export type Outreach = {
  id: number; kind: string; platform: string; target: string; target_name: string; subject: string; body: string;
  status: string; result: string; source_note: string; job_id: number | null; created_at: string; sent_at: string | null;
  url: string | null; reply_count: number; new_replies: number; last_reply_at: string | null; auto: boolean;
  replies: { author: string; text: string; at: number | null; url: string }[]; post_author: string; post_text: string;
  checked_at: string | null;
};
export type Lanes = { runner: boolean; coach: boolean };
export type Prefs = any;
export type Insight = { tone: "act" | "good" | "watch" | "info"; text: string; href: string };
export type LaneStats = { on: boolean; applied_30d: number; applied_7d: number; interviews_30d: number;
  interview_rate: number | null; found_30d: number; passed_30d: number };
export type SiteStats = { drafts: number; sent: number; replied: number; reply_rate: number | null; replies: number;
  new_replies: number; auto_today: number };
export type Dashboard = {
  mode: string; lanes: { runner: LaneStats; coach: LaneStats };
  today: { target: number; planned: number; sent: number; filled_test: number; waiting: number; running: number;
    next_at: string | null; next_job: string | null };
  series: { day: string; runner: number; coach: number }[];
  sources: { source: string; applied: number; interviews: number; rate: number | null }[];
  outcomes: Record<string, number>; checks: number; waiting: number;
  filtered_top: { reason: string; n: number }[];
  packs: { ready: number; applied_30d: number; built_30d: number };
  social: Record<string, SiteStats>;
  email: { cold_sent: number; cold_replied: number; reply_rate: number | null; drafts: number; inbox_pending: number;
    categories: Record<string, number> };
  drafts: number;
  coach: { sessions_30d: number; avg_score: number | null; upcoming: Reminder[] };
  costs: { month: CostMonth; unit: CostUnit; top: { name: string; usd: number; calls: number }[] };
  insights: Insight[];
  signals: { week: number; drafted: number; open: number; top: { id: number; company: string; kind: string; score: number }[] };
  grads: { id: number; name: string; state: string; days: number | null; opens?: string; closes?: string }[];
  agencies_due: string[]; season: string | null; paused: boolean;
};
export type Signal = {
  id: number; company: string; kind: string; title: string; url: string | null; source: string; published_at: string | null;
  score: number; why: string; domain: string; email: string; careers_url: string | null; outreach_id: number | null;
  status: string; created_at: string;
};
export type GradWindow = { state: "open" | "soon" | "later" | "unknown"; opens?: string; closes?: string; days?: number };
export type Grad = {
  id: number; name: string; org: string; group: string; url: string | null; opens: string; closes: string; confirmed: boolean;
  eligibility: string; streams: string; status: string; job_id: number | null; page_state: string; checked_at: string | null;
  notes: string; window: GradWindow;
};
export type Agency = {
  id: number; name: string; focus: string; url: string | null; search_url: string; registered_at: string | null;
  consultant: string; consultant_email: string; refresh_days: number; last_update_at: string | null; watching: boolean;
  directory_id: number | null; notes: string; enabled: boolean; update_due: boolean;
};
export type Season = { name: string; start: string; end: string; boost: number; queries: string[] };
export type Checklist = { items: { key: string; label: string; href: string; done: boolean; manual?: boolean }[];
  done: number; total: number; dismissed: boolean };
export type PipeCol = { key: string; label: string; jobs: Job[] };
export type CostMonth = { spent: number; cap: number; projected: number; left: number; pct: number; days_left: number; on_track: boolean };
export type CostUnit = { per_application: number | null; per_pack: number | null; per_interview: number | null;
  per_message: number | null; applied: number; packs: number; interviews: number; messages: number };
export type Costs = {
  month: CostMonth; daily: { day: string; usd: number }[]; by_group: { name: string; usd: number; calls: number }[];
  by_task: { task: string; usd: number; calls: number }[]; by_model: { name: string; usd: number }[]; unit: CostUnit;
  savings: { cache_share: number; batch_share: number }; calls: number;
};
export type Turn = { q: string; a?: string; feedback?: string; hint?: string; score?: number | null };
export type Session = { id: number; job_id: number; audience: string; turns: Turn[]; score: number | null; created_at?: string };
export type Reminder = { id: number; job_id: number | null; kind: string; due_at: string; note: string; done: boolean };
export type Cost = { month_usd: number; budget_usd: number; today_usd: number; by_task: { task: string; calls: number; usd: number }[] };
export type Today = {
  profile_ready: boolean; runner_mode: string; target: number; applied_today: number; applied_week: number;
  interviews_week: number; queue: QueueItem[]; needs_you: QueueItem[]; packs_ready: Pack[]; drafts_waiting: number;
  inbox_pending: number; reminders: Reminder[]; search: { running: boolean; stage: string; last: any }; cost: Cost;
};
