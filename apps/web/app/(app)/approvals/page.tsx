"use client";

import { useQuery, useQueryClient } from "@tanstack/react-query";
import { apiFetch } from "@/lib/api";

export default function ApprovalsPage() {
  const qc = useQueryClient();
  const { data: approvals = [], isLoading } = useQuery({
    queryKey: ["approvals", "pending"],
    queryFn: () => apiFetch<any[]>("/approvals?status=pending"),
  });

  async function decide(id: string, decision: "approve" | "reject") {
    await apiFetch(`/approvals/${id}/${decision}`, { method: "POST" });
    qc.invalidateQueries({ queryKey: ["approvals"] });
    qc.invalidateQueries({ queryKey: ["runs"] });
  }

  return (
    <div className="space-y-4">
      <h1 className="font-display font-bold text-2xl">Approvals</h1>
      {isLoading && <p className="text-sm text-[var(--text-muted)]">Loading…</p>}
      {!isLoading && approvals.length === 0 && (
        <div className="p-6 rounded-[16px] bg-[var(--surface)] border border-[var(--line)] text-sm text-[var(--text-muted)]">
          No pending approvals. You are all caught up.
        </div>
      )}
      <div className="space-y-4">
        {approvals.map((a: any) => (
          <div
            key={a.id}
            className="p-5 rounded-[16px] bg-[var(--surface)] border-2 border-[var(--marigold-500)] space-y-3"
          >
            <div className="text-xs font-medium text-[var(--text-muted)]">{a.type}</div>
            <div className="font-display font-semibold text-lg">{a.preview?.title || "Proposed action"}</div>
            {a.preview?.when && <div className="text-sm">When: {a.preview.when}</div>}
            {a.preview?.source && <div className="text-xs text-[var(--text-muted)]">Source: {a.preview.source}</div>}
            <div className="flex gap-2 pt-1">
              <button
                onClick={() => decide(a.id, "approve")}
                className="px-4 py-2 rounded-[10px] bg-[var(--marigold-500)] text-[var(--indigo-900)] font-semibold text-sm"
              >
                Approve and execute
              </button>
              <button
                onClick={() => decide(a.id, "reject")}
                className="px-4 py-2 rounded-[10px] border border-[var(--line)] text-sm font-medium"
              >
                Ignore
              </button>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}
