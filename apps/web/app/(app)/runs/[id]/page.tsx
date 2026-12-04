"use client";

import { useEffect, useMemo, useState } from "react";
import { useParams, useRouter } from "next/navigation";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Info } from "lucide-react";
import { apiFetch } from "@/lib/api";
import { RunEvent, subscribeRunEvents } from "@/lib/sse";
import { NodeStatus, RathGraph } from "@/components/rath-graph/RathGraph";

function getDomain(url?: string): string {
  try {
    if (!url) return "";
    return new URL(url).hostname.replace(/^www\./, "");
  } catch {
    return "";
  }
}

function TrustBadge({ label, score }: { label: string; score: number }) {
  const styles: Record<string, string> = {
    verified: "bg-[var(--teal-600)] text-white",
    likely: "bg-[var(--indigo-700)] text-white",
    unverified: "bg-amber-100 text-amber-900 border border-amber-400",
    suspicious: "bg-[var(--sindoor-600)] text-white",
  };
  return (
    <span className={`text-[11px] px-2 py-0.5 rounded-full font-semibold ${styles[label] || styles.unverified}`}>
      {label.charAt(0).toUpperCase() + label.slice(1)} · {score}/100
    </span>
  );
}

export default function RunDetailPage() {
  const params = useParams<{ id: string }>();
  const router = useRouter();
  const runId = params.id;
  const qc = useQueryClient();

  const [nodeStates, setNodeStates] = useState<Record<string, NodeStatus>>({});
  const [nodeModels, setNodeModels] = useState<Record<string, string>>({});
  const [verifierSummary, setVerifierSummary] = useState<string>("");
  const [logs, setLogs] = useState<RunEvent[]>([]);
  const [lightboxUrl, setLightboxUrl] = useState<string | null>(null);
  const [voteNotice, setVoteNotice] = useState<string>("");
  const [customJobDesc, setCustomJobDesc] = useState<string>("");

  const { data: run, refetch } = useQuery({
    queryKey: ["run", runId],
    queryFn: () => apiFetch<any>(`/runs/${runId}`),
    refetchInterval: (q) => {
      const st = q.state.data?.status;
      return st === "done" || st === "partial" || st === "failed" || st === "cancelled" ? false : 4000;
    },
  });

  useEffect(() => {
    if (!run) return;
    if (["done", "partial", "waiting_approval"].includes(run.status)) {
      const intentMap: Record<string, string> = {
        gmail_triage: "gmail",
        web_verify: "browser",
        route_plan: "route",
        github_intel: "github",
      };
      setNodeStates((prev) => {
        const next: Record<string, NodeStatus> = {
          router: "done",
          planner: "done",
          verifier: run.status === "partial" ? "partial" : "done",
          ...prev,
        };
        for (const intent of run.intents || []) {
          const n = intentMap[intent];
          if (n && !next[n]) {
            next[n] = run.status === "partial" && n === "browser" ? "partial" : "done";
          }
        }
        if (run.status === "waiting_approval") {
          next.approval_gate = "waiting_approval";
        } else if (run.status === "done" && run.pending_actions?.length) {
          next.approval_gate = "done";
          next.executor = "done";
        }
        return next;
      });
    }
    if (run.claims?.length && !verifierSummary) {
      const total = run.claims.length;
      const verified = run.claims.filter((c: any) => c.label === "verified").length;
      setVerifierSummary(`${total} checked, ${verified} verified`);
    }
  }, [run, verifierSummary]);

  useEffect(() => {
    if (!runId) return;
    const unsub = subscribeRunEvents(runId, (ev) => {
      setLogs((prev) => [...prev.slice(-80), ev]);
      if (ev.type === "node.started" && ev.node) {
        setNodeStates((s) => ({ ...s, [ev.node!]: "running" }));
      } else if (ev.type === "node.log" && ev.node === "verifier" && ev.message) {
        setVerifierSummary(ev.message);
      } else if (ev.type === "node.completed" && ev.node) {
        const st: NodeStatus =
          ev.status === "partial"
            ? "partial"
            : ev.node === "approval_gate"
            ? "waiting_approval"
            : "done";
        setNodeStates((s) => ({ ...s, [ev.node!]: st }));
        if (ev.model) {
          setNodeModels((m) => ({ ...m, [ev.node!]: ev.model! }));
        }
      } else if (ev.type === "approval.required" || ev.type === "run.completed") {
        refetch();
        qc.invalidateQueries({ queryKey: ["approvals"] });
      }
    });
    return unsub;
  }, [runId, refetch, qc]);

  const parsedSections = useMemo(() => {
    if (run?.summary_sections?.length) return run.summary_sections;
    if (!run?.summary) return [];
    const raw = (run.summary as string).replace(/(?=\[[^\]]+·[^\]]+\])/g, "\n");
    const lines = raw.split("\n").map((s) => s.trim()).filter(Boolean);
    return lines.map((line) => {
      const m = line.match(/^\[([^·]+)\s*·\s*([^\]]+)\]\s*(.*)$/);
      if (m) {
        return { title: m[1].trim(), status: m[2].trim(), lines: [m[3].trim()] };
      }
      return { title: "Summary", status: run.status === "partial" ? "Partial" : "Done", lines: [line] };
    });
  }, [run]);

  const attemptLog = useMemo(() => {
    for (const sec of parsedSections) {
      if (sec.attempt_log) return sec.attempt_log;
    }
    return null;
  }, [parsedSections]);

  async function rerunWithJobDesc(e: React.FormEvent) {
    e.preventDefault();
    if (!customJobDesc.trim()) return;
    const res = await apiFetch<{ run_id: string }>("/runs", {
      method: "POST",
      body: JSON.stringify({ prompt: `Match my GitHub profile to this role: ${customJobDesc.trim()}` }),
    });
    router.push(`/runs/${res.run_id}`);
  }

  async function decide(actionId: string, decision: "approve" | "reject") {
    await apiFetch(`/approvals/${actionId}/${decision}`, { method: "POST" });
    refetch();
    qc.invalidateQueries({ queryKey: ["approvals"] });
  }

  async function voteDomain(domain: string, vote: "trust" | "fake" | "block") {
    if (!domain) return;
    await apiFetch(`/sources/${encodeURIComponent(domain)}/vote`, {
      method: "POST",
      body: JSON.stringify({ vote }),
    });
    setVoteNotice(`Saved "${vote}" for ${domain}`);
    setTimeout(() => setVoteNotice(""), 3000);
  }

  const claimsByEvidence = useMemo(() => {
    const map: Record<string, any> = {};
    for (const c of run?.claims || []) {
      if (c.evidence_id) map[c.evidence_id] = c;
    }
    return map;
  }, [run]);

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="font-display font-bold text-xl md:text-2xl">{run?.prompt || "Run execution"}</h1>
          <p className="text-xs text-[var(--text-muted)] mt-1">
            Status:{" "}
            <span
              className={`font-semibold ${
                run?.status === "partial" ? "text-amber-700" : run?.status === "done" ? "text-[var(--teal-600)]" : ""
              }`}
            >
              {run?.status || "loading"}
            </span>
          </p>
        </div>
        {run?.status === "running" && (
          <button
            onClick={() => apiFetch(`/runs/${runId}/cancel`, { method: "POST" }).then(() => refetch())}
            className="px-3.5 py-2 rounded-[10px] border border-[var(--sindoor-600)] text-[var(--sindoor-600)] text-xs font-semibold"
          >
            Cancel run
          </button>
        )}
      </div>

      <RathGraph nodeStates={nodeStates} nodeModels={nodeModels} verifierSummary={verifierSummary} />

      {run?.pending_actions?.some((a: any) => a.status === "pending") && (
        <div
          role="region"
          aria-live="polite"
          className="p-5 rounded-[16px] bg-[var(--surface)] border-2 border-[var(--marigold-500)] shadow-[0_12px_40px_rgba(22,27,61,0.18)] space-y-3"
        >
          <div className="text-xs font-semibold uppercase tracking-wide text-[var(--marigold-500)]">
            Approval required
          </div>
          {run.pending_actions
            .filter((a: any) => a.status === "pending")
            .map((a: any) => (
              <div key={a.id} className="space-y-3">
                <div className="font-display font-semibold text-lg">{a.preview?.title || a.type}</div>
                {a.preview?.when && <div className="text-sm text-[var(--text-muted)]">When: {a.preview.when}</div>}
                <div className="flex gap-2">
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
      )}

      <div className="grid md:grid-cols-2 gap-4">
        <div className="p-4 rounded-[16px] bg-[var(--surface)] border border-[var(--line)] space-y-3">
          <h2 className="font-display font-semibold text-base">Summary</h2>
          {parsedSections.length ? (
            <div className="space-y-2.5">
              {parsedSections.map((sec: any, idx: number) => {
                const chipStyle =
                  sec.status === "Done"
                    ? "bg-[var(--teal-600)]/15 text-[var(--teal-600)]"
                    : sec.status === "Partial"
                    ? "bg-amber-100 text-amber-900"
                    : sec.status === "Failed"
                    ? "bg-[var(--sindoor-600)]/15 text-[var(--sindoor-600)]"
                    : "bg-slate-200 text-slate-700";
                return (
                  <div key={idx} className="p-3 rounded-[10px] bg-[var(--surface-2)] space-y-1.5">
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-semibold text-xs">{sec.title}</span>
                      <span className={`inline-flex items-center gap-1 text-[11px] px-2 py-0.5 rounded-full font-medium ${chipStyle}`}>
                        {sec.status === "Couldn't confirm" && <Info className="w-3 h-3" />}
                        {sec.status}
                      </span>
                    </div>
                    <ul className="space-y-1 text-xs text-[var(--text-muted)] leading-relaxed">
                      {(sec.lines || [sec.text]).filter(Boolean).map((line: string, lIdx: number) => (
                        <li key={lIdx}>{line}</li>
                      ))}
                    </ul>
                    {sec.places?.length > 0 && (
                      <div className="flex flex-wrap gap-2 pt-1">
                        {sec.places.map((pl: any, pIdx: number) => (
                          <a
                            key={pIdx}
                            href={pl.map_url}
                            target="_blank"
                            rel="noreferrer"
                            className="text-[11px] text-[var(--teal-600)] underline"
                          >
                            Open {pl.name} in map
                          </a>
                        ))}
                      </div>
                    )}
                    {sec.used_default_role && (
                      <form onSubmit={rerunWithJobDesc} className="pt-2 flex gap-2">
                        <input
                          type="text"
                          value={customJobDesc}
                          onChange={(e) => setCustomJobDesc(e.target.value)}
                          placeholder="Paste a real job description to re-run…"
                          className="flex-1 px-2.5 py-1 rounded-[6px] border border-[var(--line)] bg-[var(--bg)] text-xs"
                        />
                        <button
                          type="submit"
                          className="px-2.5 py-1 rounded-[6px] bg-[var(--indigo-700)] text-white text-xs font-medium"
                        >
                          Re-run
                        </button>
                      </form>
                    )}
                  </div>
                );
              })}
            </div>
          ) : (
            <p className="text-sm text-[var(--text-muted)]">Waiting for completion…</p>
          )}
        </div>

        <div className="p-4 rounded-[16px] bg-[var(--surface)] border border-[var(--line)] space-y-3">
          <div className="flex items-center justify-between">
            <h2 className="font-display font-semibold text-base">Evidence ({run?.evidence?.length || 0})</h2>
            {voteNotice && <span className="text-xs text-[var(--teal-600)]">{voteNotice}</span>}
          </div>
          {run?.evidence?.length ? (
            <ul className="space-y-3 text-xs">
              {run.evidence.map((ev: any) => {
                const claim = claimsByEvidence[ev.id];
                const domain = getDomain(ev.source_url || ev.url);
                const label = claim?.label || (ev.confidence >= 0.8 ? "verified" : ev.confidence >= 0.6 ? "likely" : "unverified");
                const score = claim?.trust_score ?? Math.round((ev.confidence || 0.5) * 100);
                return (
                  <li key={ev.id} className="p-3 rounded-[10px] bg-[var(--surface-2)] space-y-2">
                    <div className="flex items-center justify-between gap-2 flex-wrap">
                      <TrustBadge label={label} score={score} />
                      {ev.captured_at && (
                        <span className="text-[10px] text-[var(--text-muted)]">
                          {ev.captured_at.slice(0, 19).replace("T", " ")} UTC
                        </span>
                      )}
                    </div>
                    <div className="font-medium">{ev.claim}</div>
                    {ev.source_url && (
                      <a href={ev.source_url} target="_blank" rel="noreferrer" className="block truncate text-[var(--teal-600)] underline">
                        {ev.source_url}
                      </a>
                    )}
                    {ev.kind === "screenshot" && ev.url && (
                      <button
                        type="button"
                        onClick={() => setLightboxUrl(ev.url)}
                        className="block border border-[var(--line)] rounded-[6px] overflow-hidden hover:opacity-90"
                      >
                        <img src={ev.url} alt={ev.claim || "Screenshot"} className="h-24 w-auto object-cover" />
                      </button>
                    )}
                    {claim?.flags?.length > 0 && (
                      <details className="text-[11px] text-[var(--text-muted)]">
                        <summary className="cursor-pointer font-medium">Why this score</summary>
                        <ul className="list-disc pl-4 mt-1 space-y-0.5">
                          {claim.flags.map((f: string, i: number) => (
                            <li key={i}>{f}</li>
                          ))}
                        </ul>
                      </details>
                    )}
                    {domain && (
                      <div className="flex flex-wrap gap-2 pt-1">
                        <button
                          type="button"
                          onClick={() => voteDomain(domain, "trust")}
                          className="px-2 py-0.5 rounded border border-[var(--line)] hover:bg-[var(--surface)]"
                        >
                          Trust this source
                        </button>
                        <button
                          type="button"
                          onClick={() => voteDomain(domain, "fake")}
                          className="px-2 py-0.5 rounded border border-[var(--line)] text-[var(--sindoor-600)] hover:bg-[var(--surface)]"
                        >
                          Mark as fake
                        </button>
                        <button
                          type="button"
                          onClick={() => voteDomain(domain, "block")}
                          className="px-2 py-0.5 rounded border border-[var(--line)] text-[var(--sindoor-600)] hover:bg-[var(--surface)]"
                        >
                          Block domain
                        </button>
                      </div>
                    )}
                  </li>
                );
              })}
            </ul>
          ) : (
            <p className="text-xs text-[var(--text-muted)]">No evidence captured yet.</p>
          )}
          {attemptLog && (
            <details className="p-2.5 rounded-[10px] bg-[var(--surface-2)] text-[11px] text-[var(--text-muted)]">
              <summary className="cursor-pointer font-semibold text-[var(--text)]">Attempt log</summary>
              <div className="mt-1.5 space-y-0.5 font-mono">
                <div>Final URL: {attemptLog.final_url}</div>
                <div>HTTP status: {attemptLog.http_status ?? "none"}</div>
                <div>Waits: {(attemptLog.wait_conditions || []).join(", ") || "none"}</div>
                <div>Selectors: {(attemptLog.selectors_tried || []).join(", ")}</div>
                <div>JSON hits: {(attemptLog.json_endpoints || []).length}</div>
                {attemptLog.error && <div className="text-[var(--sindoor-600)]">Error: {attemptLog.error}</div>}
              </div>
            </details>
          )}
        </div>
      </div>

      <div className="p-4 rounded-[16px] bg-[var(--surface)] border border-[var(--line)]">
        <h2 className="font-display font-semibold text-base mb-2">Execution log</h2>
        <div className="font-mono text-xs space-y-1 max-h-48 overflow-y-auto text-[var(--text-muted)]">
          {logs.length === 0 && <div>Listening for events…</div>}
          {logs.map((l, idx) => (
            <div key={idx}>
              <span className="opacity-60">{l.ts?.slice(11, 19) || ""}</span>{" "}
              <span className="font-semibold text-[var(--text)]">{l.node || l.type}</span>{" "}
              {l.message || l.summary || ""}
            </div>
          ))}
        </div>
      </div>

      {lightboxUrl && (
        <div
          className="fixed inset-0 z-50 bg-black/75 flex items-center justify-center p-4"
          onClick={() => setLightboxUrl(null)}
        >
          <img src={lightboxUrl} alt="Evidence screenshot" className="max-h-[90vh] max-w-[90vw] rounded-[10px]" />
        </div>
      )}
    </div>
  );
}
