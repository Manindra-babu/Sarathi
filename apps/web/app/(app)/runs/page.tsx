"use client";

import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { apiFetch } from "@/lib/api";

export default function RunsListPage() {
  const { data: runs = [], isLoading } = useQuery({
    queryKey: ["runs"],
    queryFn: () => apiFetch<any[]>("/runs"),
  });

  return (
    <div className="space-y-4">
      <h1 className="font-display font-bold text-2xl">Runs</h1>
      <div className="rounded-[16px] bg-[var(--surface)] border border-[var(--line)] divide-y divide-[var(--line)]">
        {isLoading && <div className="p-6 text-sm text-[var(--text-muted)]">Loading runs…</div>}
        {!isLoading && runs.length === 0 && (
          <div className="p-6 text-sm text-[var(--text-muted)]">No runs yet. Start one from Home.</div>
        )}
        {runs.map((r: any) => (
          <Link
            key={r.id}
            href={`/runs/${r.id}`}
            className="p-4 flex items-center justify-between gap-4 hover:bg-[var(--surface-2)]/50"
          >
            <div className="min-w-0">
              <div className="font-medium text-sm truncate">{r.prompt}</div>
              <div className="text-xs text-[var(--text-muted)] mt-0.5 truncate">{r.summary || r.status}</div>
            </div>
            <span className="text-xs px-2.5 py-1 rounded-full bg-[var(--surface-2)] border border-[var(--line)]">
              {r.status}
            </span>
          </Link>
        ))}
      </div>
    </div>
  );
}
