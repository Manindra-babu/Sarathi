"use client";

import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Play, Sparkles } from "lucide-react";
import { apiFetch } from "@/lib/api";

const QUICK_CHIPS = [
  "Check my inbox for interviews this week",
  "Verify if Devfolio hackathons are open",
  "Find pharmacies open near me",
  "Match my GitHub profile to a FastAPI backend role",
  "Add to calendar: Zoho interview Friday 11 AM",
];

export default function HomePage() {
  const router = useRouter();
  const qc = useQueryClient();
  const inputRef = useRef<HTMLInputElement>(null);
  const [prompt, setPrompt] = useState("");
  const [submitting, setSubmitting] = useState(false);

  const { data: me } = useQuery({ queryKey: ["me"], queryFn: () => apiFetch("/auth/me"), retry: false });
  const { data: approvals = [] } = useQuery({
    queryKey: ["approvals", "pending"],
    queryFn: () => apiFetch<any[]>("/approvals?status=pending"),
    retry: false,
  });
  const { data: runs = [] } = useQuery({
    queryKey: ["runs"],
    queryFn: () => apiFetch<any[]>("/runs"),
    retry: false,
  });
  const { data: stats } = useQuery({
    queryKey: ["stats"],
    queryFn: () => apiFetch<any>("/stats"),
    retry: false,
  });

  useEffect(() => {
    const handler = (e: KeyboardEvent) => {
      if (e.key === "/" && document.activeElement?.tagName !== "INPUT") {
        e.preventDefault();
        inputRef.current?.focus();
      }
    };
    window.addEventListener("keydown", handler);
    return () => window.removeEventListener("keydown", handler);
  }, []);

  async function startRun(e?: React.FormEvent) {
    if (e) e.preventDefault();
    if (!prompt.trim() || submitting) return;
    setSubmitting(true);
    try {
      const res = await apiFetch<{ run_id: string }>("/runs", {
        method: "POST",
        body: JSON.stringify({ prompt: prompt.trim() }),
      });
      router.push(`/runs/${res.run_id}`);
    } finally {
      setSubmitting(false);
    }
  }

  async function quickDecide(actionId: string, decision: "approve" | "reject") {
    await apiFetch(`/approvals/${actionId}/${decision}`, { method: "POST" });
    qc.invalidateQueries({ queryKey: ["approvals"] });
    qc.invalidateQueries({ queryKey: ["runs"] });
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="font-display font-bold text-2xl md:text-3xl">
          Good day{me?.display_name ? `, ${me.display_name}` : ""}.
        </h1>
        <p className="text-sm text-[var(--text-muted)]">
          Ask Sarathi to research, triage, or plan—and review before any action runs.
        </p>
      </div>

      {/* Command Bar */}
      <form
        onSubmit={startRun}
        className="p-4 rounded-[16px] bg-[var(--surface)] border border-[var(--line)] space-y-3"
      >
        <div className="flex gap-2">
          <input
            ref={inputRef}
            type="text"
            value={prompt}
            onChange={(e) => setPrompt(e.target.value)}
            placeholder="Ask Sarathi to do something…"
            className="flex-1 px-3.5 py-2.5 rounded-[10px] border border-[var(--line)] bg-[var(--bg)] text-sm"
          />
          <button
            type="submit"
            disabled={submitting || !prompt.trim()}
            className="inline-flex items-center gap-2 px-4 py-2.5 rounded-[10px] bg-[var(--indigo-700)] text-white font-semibold text-sm disabled:opacity-50"
          >
            <Play className="w-4 h-4" />
            {submitting ? "Starting…" : "Run"}
          </button>
        </div>

        <div className="flex flex-wrap gap-2">
          {QUICK_CHIPS.map((chip) => (
            <button
              key={chip}
              type="button"
              onClick={() => setPrompt(chip)}
              className="inline-flex items-center gap-1.5 text-xs px-3 py-1.5 rounded-full bg-[var(--surface-2)] hover:opacity-90 border border-[var(--line)]"
            >
              <Sparkles className="w-3 h-3 text-[var(--teal-600)]" />
              {chip}
            </button>
          ))}
        </div>
      </form>

      {/* Needs You (Marigold) */}
      {Array.isArray(approvals) && approvals.length > 0 && (
        <section aria-label="Needs your approval" className="space-y-3">
          <h2 className="font-display font-semibold text-lg flex items-center gap-2">
            <span className="w-2.5 h-2.5 rounded-full bg-[var(--marigold-500)]" />
            Needs you ({approvals.length})
          </h2>
          <div className="grid md:grid-cols-2 gap-4">
            {approvals.slice(0, 4).map((a: any) => (
              <div
                key={a.id}
                className="p-4 rounded-[16px] bg-[var(--surface)] border-2 border-[var(--marigold-500)] space-y-3"
              >
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <div className="text-xs font-medium text-[var(--text-muted)]">{a.type}</div>
                    <div className="font-semibold text-sm mt-0.5">{a.preview?.title || "Proposed action"}</div>
                    {a.preview?.when && <div className="text-xs text-[var(--text-muted)] mt-0.5">{a.preview.when}</div>}
                  </div>
                </div>
                <div className="flex gap-2">
                  <button
                    onClick={() => quickDecide(a.id, "approve")}
                    className="px-3 py-1.5 rounded-[10px] bg-[var(--marigold-500)] text-[var(--indigo-900)] font-semibold text-xs"
                  >
                    Approve
                  </button>
                  <button
                    onClick={() => quickDecide(a.id, "reject")}
                    className="px-3 py-1.5 rounded-[10px] border border-[var(--line)] text-xs font-medium"
                  >
                    Ignore
                  </button>
                  <Link href={`/runs/${a.run_id}`} className="ml-auto text-xs underline self-center">
                    Inspect run
                  </Link>
                </div>
              </div>
            ))}
          </div>
        </section>
      )}

      {/* Stats + Recent Runs */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
        <div className="p-4 rounded-[10px] bg-[var(--surface)] border border-[var(--line)]">
          <div className="text-xs text-[var(--text-muted)]">Total runs</div>
          <div className="font-display font-bold text-xl mt-1">{stats?.total_runs ?? 0}</div>
        </div>
        <div className="p-4 rounded-[10px] bg-[var(--surface)] border border-[var(--line)]">
          <div className="text-xs text-[var(--text-muted)]">Pending approvals</div>
          <div className="font-display font-bold text-xl mt-1">{stats?.pending_approvals ?? 0}</div>
        </div>
        <div className="p-4 rounded-[10px] bg-[var(--surface)] border border-[var(--line)]">
          <div className="text-xs text-[var(--text-muted)]">Approved actions</div>
          <div className="font-display font-bold text-xl mt-1">{stats?.approved_actions ?? 0}</div>
        </div>
        <div className="p-4 rounded-[10px] bg-[var(--surface)] border border-[var(--line)]">
          <div className="text-xs text-[var(--text-muted)]">Active watches</div>
          <div className="font-display font-bold text-xl mt-1">{stats?.active_watches ?? 0}</div>
        </div>
      </div>

      <section className="rounded-[16px] bg-[var(--surface)] border border-[var(--line)] p-4">
        <div className="flex items-center justify-between mb-3">
          <h2 className="font-display font-semibold text-lg">Recent runs</h2>
          <Link href="/runs" className="text-xs font-medium text-[var(--indigo-700)] underline">
            View all
          </Link>
        </div>
        {Array.isArray(runs) && runs.length > 0 ? (
          <div className="divide-y divide-[var(--line)]">
            {runs.slice(0, 6).map((r: any) => (
              <Link
                key={r.id}
                href={`/runs/${r.id}`}
                className="py-3 flex items-center justify-between gap-4 hover:bg-[var(--surface-2)]/50 px-2 rounded-[6px]"
              >
                <div className="min-w-0">
                  <div className="text-sm font-medium truncate">{r.prompt || "(scheduled run)"}</div>
                  <div className="text-xs text-[var(--text-muted)] truncate">{r.summary || "In progress…"}</div>
                </div>
                <span
                  className={`shrink-0 text-xs px-2.5 py-1 rounded-full font-medium ${
                    r.status === "waiting_approval"
                      ? "bg-[var(--marigold-500)]/20 text-[var(--indigo-900)]"
                      : r.status === "done"
                      ? "bg-[var(--teal-600)]/15 text-[var(--teal-600)]"
                      : r.status === "failed"
                      ? "bg-[var(--sindoor-600)]/15 text-[var(--sindoor-600)]"
                      : "bg-[var(--surface-2)] text-[var(--text-muted)]"
                  }`}
                >
                  {r.status}
                </span>
              </Link>
            ))}
          </div>
        ) : (
          <p className="text-sm text-[var(--text-muted)] py-4">No runs yet. Try one of the quick-start chips above.</p>
        )}
      </section>
    </div>
  );
}
