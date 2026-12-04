"use client";

import { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Plus, RefreshCw, Trash2 } from "lucide-react";
import { apiFetch } from "@/lib/api";

export default function WatchlistPage() {
  const qc = useQueryClient();
  const [kind, setKind] = useState("web_page");
  const [target, setTarget] = useState("");
  const [cron, setCron] = useState("*/30 * * * *");

  const { data: watches = [] } = useQuery({
    queryKey: ["watches"],
    queryFn: () => apiFetch<any[]>("/watches"),
  });

  async function addWatch(e: React.FormEvent) {
    e.preventDefault();
    if (!target.trim()) return;
    await apiFetch("/watches", {
      method: "POST",
      body: JSON.stringify({ kind, target: target.trim(), schedule_cron: cron }),
    });
    setTarget("");
    qc.invalidateQueries({ queryKey: ["watches"] });
  }

  async function checkNow(id: string) {
    await apiFetch(`/watches/${id}/check`, { method: "POST" });
    qc.invalidateQueries({ queryKey: ["watches"] });
  }

  async function removeWatch(id: string) {
    await apiFetch(`/watches/${id}`, { method: "DELETE" });
    qc.invalidateQueries({ queryKey: ["watches"] });
  }

  return (
    <div className="space-y-6">
      <h1 className="font-display font-bold text-2xl">Watchlist</h1>

      <form
        onSubmit={addWatch}
        className="p-4 rounded-[16px] bg-[var(--surface)] border border-[var(--line)] grid md:grid-cols-4 gap-3"
      >
        <select
          value={kind}
          onChange={(e) => setKind(e.target.value)}
          className="px-3 py-2 rounded-[6px] border border-[var(--line)] bg-[var(--bg)] text-sm"
        >
          <option value="web_page">Web page</option>
          <option value="github_lib">GitHub release (owner/repo)</option>
          <option value="search">Search query</option>
          <option value="inbox_rule">Inbox rule</option>
        </select>
        <input
          type="text"
          value={target}
          onChange={(e) => setTarget(e.target.value)}
          placeholder="https://devfolio.co/... or tiangolo/fastapi"
          className="md:col-span-2 px-3 py-2 rounded-[6px] border border-[var(--line)] bg-[var(--bg)] text-sm"
        />
        <button
          type="submit"
          className="inline-flex items-center justify-center gap-2 px-4 py-2 rounded-[10px] bg-[var(--indigo-700)] text-white text-sm font-semibold"
        >
          <Plus className="w-4 h-4" /> Add a watch
        </button>
      </form>

      <div className="rounded-[16px] bg-[var(--surface)] border border-[var(--line)] divide-y divide-[var(--line)]">
        {watches.length === 0 && (
          <div className="p-6 text-sm text-[var(--text-muted)]">
            No watchlist items yet. Add a page or GitHub repo to watch.
          </div>
        )}
        {watches.map((w: any) => (
          <div key={w.id} className="p-4 flex items-center justify-between gap-4">
            <div className="min-w-0">
              <div className="text-xs font-medium text-[var(--teal-600)]">{w.kind}</div>
              <div className="text-sm font-semibold truncate">{w.target}</div>
              <div className="text-xs text-[var(--text-muted)]">
                Cron: {w.schedule_cron} · Last checked: {w.last_checked_at ? w.last_checked_at.slice(0, 16) : "never"}
              </div>
            </div>
            <div className="flex items-center gap-2">
              <button
                onClick={() => checkNow(w.id)}
                title="Check now"
                className="p-2 rounded-[10px] border border-[var(--line)] hover:bg-[var(--surface-2)]"
              >
                <RefreshCw className="w-4 h-4" />
              </button>
              <button
                onClick={() => removeWatch(w.id)}
                title="Delete"
                className="p-2 rounded-[10px] border border-[var(--line)] text-[var(--sindoor-600)] hover:bg-[var(--surface-2)]"
              >
                <Trash2 className="w-4 h-4" />
              </button>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}
