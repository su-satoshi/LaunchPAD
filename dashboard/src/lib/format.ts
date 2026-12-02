export function time(iso: string | null | undefined) {
  if (!iso) return "";
  return new Date(iso).toLocaleTimeString("en-AU", { hour: "2-digit", minute: "2-digit", hour12: false });
}

export function day(iso: string | null | undefined) {
  if (!iso) return "";
  return new Date(iso).toLocaleDateString("en-AU", { day: "numeric", month: "short" });
}

export function ago(iso: string | null | undefined) {
  if (!iso) return "";
  const s = (Date.now() - new Date(iso).getTime()) / 1000;
  if (s < 3600) return `${Math.max(1, Math.round(s / 60))} min ago`;
  if (s < 86400) return `${Math.round(s / 3600)} h ago`;
  return `${Math.round(s / 86400)} d ago`;
}

export function pay(j: { pay_hourly: number | null; pay_min: number | null; pay_max: number | null; pay_period: string }) {
  if (j.pay_period === "year" && j.pay_min) {
    const k = (n: number) => `$${Math.round(n / 1000)}k`;
    return j.pay_max && j.pay_max !== j.pay_min ? `${k(j.pay_min)}-${k(j.pay_max)}` : k(j.pay_min);
  }
  if (j.pay_hourly) return `$${j.pay_hourly.toFixed(2)}/hr`;
  return "";
}

export const jobType = (t: string) => (t ? t.replace("_", " ") : "");

export function money(n: number) {
  return n < 1 ? `$${n.toFixed(2)}` : `$${n.toFixed(2)}`;
}
