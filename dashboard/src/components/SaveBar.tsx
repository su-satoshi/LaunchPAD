"use client";
import { useEffect } from "react";

// Appears at the bottom of the screen as soon as something changes, so Save is always one click away
// and you're warned before leaving with unsaved changes.
export default function SaveBar({ dirty, saving, onSave, onReset, label }: {
  dirty: boolean; saving: boolean; onSave: () => void; onReset: () => void; label: string;
}) {
  useEffect(() => {
    if (!dirty) return;
    const warn = (e: BeforeUnloadEvent) => { e.preventDefault(); };
    window.addEventListener("beforeunload", warn);
    return () => window.removeEventListener("beforeunload", warn);
  }, [dirty]);
  if (!dirty) return null;
  return (
    <div role="region" aria-label="Unsaved changes"
      className="sticky bottom-4 z-20 mt-8 flex flex-wrap items-center gap-3 rounded-2xl bg-ink px-5 py-3.5 text-white shadow-[0_8px_30px_rgba(12,11,16,0.25)]">
      <span className="mr-auto text-sm">You have unsaved changes</span>
      <button className="btn text-white/70 hover:text-white" onClick={onReset} disabled={saving}>Undo changes</button>
      <button className="btn-primary" onClick={onSave} disabled={saving}>{saving ? "Saving..." : label}</button>
    </div>
  );
}
