"use client";

const WORKFLOWS = [
  {
    name: "Smart Gmail triage & calendar sync",
    desc: "Two-stage classification (Groq fast filter -> Gemini deep extraction) with HITL calendar approval.",
    agents: "Groq + Gemini + Google APIs",
  },
  {
    name: "Web search & live browser verification",
    desc: "Tavily search + headless Chromium verification with screenshots and form pre-fill.",
    agents: "Tavily + Playwright + Gemini Vision",
  },
  {
    name: "Location & route planner",
    desc: "Nominatim POI search + OSRM driving/walking/cycling ETA.",
    agents: "Nominatim + OSRM",
  },
  {
    name: "GitHub & tech intelligence",
    desc: "Skill profile extraction, job-to-repo fit scoring, and release tracking.",
    agents: "GitHub REST API",
  },
  {
    name: "Background monitors & HITL",
    desc: "Two-tier cheap probe + Redis dedupe fingerprints + Telegram/Web approval gates.",
    agents: "APScheduler + Redis",
  },
];

export default function WorkflowsPage() {
  return (
    <div className="space-y-4">
      <h1 className="font-display font-bold text-2xl">Workflows</h1>
      <div className="grid md:grid-cols-2 gap-4">
        {WORKFLOWS.map((w) => (
          <div key={w.name} className="p-5 rounded-[16px] bg-[var(--surface)] border border-[var(--line)] space-y-2">
            <div className="flex items-center justify-between">
              <h2 className="font-display font-semibold text-base">{w.name}</h2>
              <span className="text-xs px-2 py-0.5 rounded-full bg-[var(--teal-600)]/15 text-[var(--teal-600)] font-medium">
                Active
              </span>
            </div>
            <p className="text-sm text-[var(--text-muted)]">{w.desc}</p>
            <div className="text-xs font-mono text-[var(--text-muted)] pt-1">{w.agents}</div>
          </div>
        ))}
      </div>
    </div>
  );
}
