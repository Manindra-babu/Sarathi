import Link from "next/link";
import {
  ArrowRight,
  Bell,
  CheckCircle2,
  Eye,
  GitBranch,
  Lock,
  Mail,
  MapPin,
  ShieldCheck,
  Smartphone,
  Workflow,
} from "lucide-react";
import { SarathiLogo } from "@/components/shell/SarathiLogo";
import { SarathiMascot } from "@/components/ui/SarathiMascot";

const WORKFLOWS = [
  {
    icon: Mail,
    color: "text-[var(--indigo-700)]",
    title: "Smart Gmail triage & calendar sync",
    desc: "Filters bulk mail, extracts interviews and deadlines from critical emails, and proposes Calendar events with reminders.",
  },
  {
    icon: Eye,
    color: "text-[var(--teal-600)]",
    title: "Live browser verification",
    desc: "Opens real pages in headless Chromium, extracts live deadlines and prices, and captures screenshots as proof.",
  },
  {
    icon: MapPin,
    color: "text-[var(--teal-600)]",
    title: "Location & route planner",
    desc: "Finds nearby places via OpenStreetMap, computes walking and driving ETAs via OSRM, and checks opening hours.",
  },
  {
    icon: GitBranch,
    color: "text-[var(--indigo-700)]",
    title: "GitHub skill & release intelligence",
    desc: "Reads your repositories and dependency files to score job fit with repo proof and track library releases.",
  },
  {
    icon: Bell,
    color: "text-[var(--marigold-500)]",
    title: "Background monitors & Telegram",
    desc: "Watches pages, releases, and inbox rules every 5 minutes and sends deduplicated alerts and approval buttons to your phone.",
  },
  {
    icon: ShieldCheck,
    color: "text-[var(--marigold-500)]",
    title: "Trust & relevance pipeline",
    desc: "Scores every web source from 0–100, flags lookalike domains, and blocks unverified claims from triggering actions.",
  },
];

const STEPS = [
  {
    num: "01",
    title: "Route & plan",
    desc: "Groq classifies your prompt in under a second and fans out to the right specialist agents.",
  },
  {
    num: "02",
    title: "Execute in parallel",
    desc: "Gmail, Playwright Browser, Route, and GitHub agents gather live data and screenshots concurrently.",
  },
  {
    num: "03",
    title: "Verify & score trust",
    desc: "Rule-based schema checks and domain scoring filter out spam, lookalikes, and unverified claims.",
  },
  {
    num: "04",
    title: "Approve & act",
    desc: "External actions pause at a checkpoint until you tap Approve on the web or in Telegram.",
    highlight: true,
  },
];

export default function LandingPage() {
  return (
    <div className="min-h-screen bg-[var(--bg)] text-[var(--text)] flex flex-col">
      {/* Sticky Navbar */}
      <header className="sticky top-0 z-30 backdrop-blur bg-[var(--bg)]/85 border-b border-[var(--line)]">
        <div className="max-w-6xl mx-auto px-6 h-16 flex items-center justify-between gap-6">
          <div className="flex items-center gap-2.5">
            <SarathiLogo size={28} />
            <span className="font-display font-bold text-xl">Sarathi</span>
            <span className="font-devanagari text-sm text-[var(--text-muted)]">सारथि</span>
          </div>

          <nav className="hidden md:flex items-center gap-6 text-sm text-[var(--text-muted)]">
            <a href="#workflows" className="hover:text-[var(--text)]">Workflows</a>
            <a href="#how-it-works" className="hover:text-[var(--text)]">How it works</a>
            <a href="#trust" className="hover:text-[var(--text)]">Trust &amp; safety</a>
          </nav>

          <div className="flex items-center gap-3">
            <Link
              href="/login"
              className="text-sm font-medium px-4 py-2 rounded-[10px] hover:bg-[var(--surface-2)]"
            >
              Sign in
            </Link>
            <Link
              href="/login"
              className="text-sm font-semibold px-4 py-2 rounded-[10px] bg-[var(--indigo-700)] text-white hover:opacity-95"
            >
              Get started
            </Link>
          </div>
        </div>
      </header>

      <main className="flex-1">
        {/* Hero */}
        <section className="max-w-6xl mx-auto px-6 py-16 md:py-20">
          <div className="flex flex-col md:flex-row md:items-center md:justify-between gap-10">
            <div className="max-w-xl">
              <span className="inline-flex items-center gap-2 px-3 py-1 rounded-full text-xs font-medium bg-[var(--surface)] border border-[var(--line)] mb-5">
                <span className="w-2 h-2 rounded-full bg-[var(--marigold-500)]" />
                Human-in-the-loop AI orchestrator
              </span>
              <h1 className="font-display font-bold text-4xl md:text-5xl tracking-tight leading-[1.12]">
                You hold the reins. Sarathi handles the road.
              </h1>
              <p className="mt-4 text-base md:text-lg text-[var(--text-muted)] leading-relaxed">
                Sarathi triages your inbox, verifies live web pages in a real browser, plans routes, and tracks GitHub
                releases in the background—and always pauses for your approval before taking any real action.
              </p>

              <div className="mt-8 flex flex-wrap gap-3">
                <Link
                  href="/login"
                  className="inline-flex items-center gap-2 px-5 py-3 rounded-[10px] bg-[var(--indigo-700)] text-white font-semibold text-sm hover:opacity-95"
                >
                  Launch Sarathi <ArrowRight className="w-4 h-4" />
                </Link>
                <Link
                  href="/home"
                  className="inline-flex items-center gap-2 px-5 py-3 rounded-[10px] border border-[var(--line)] bg-[var(--surface)] font-medium text-sm hover:bg-[var(--surface-2)]"
                >
                  Open workspace
                </Link>
              </div>

              <div className="mt-8 flex flex-wrap items-center gap-x-6 gap-y-2 text-xs text-[var(--text-muted)]">
                <span className="inline-flex items-center gap-1.5">
                  <CheckCircle2 className="w-3.5 h-3.5 text-[var(--teal-600)]" /> No action without approval
                </span>
                <span className="inline-flex items-center gap-1.5">
                  <CheckCircle2 className="w-3.5 h-3.5 text-[var(--teal-600)]" /> Live browser screenshots
                </span>
                <span className="inline-flex items-center gap-1.5">
                  <CheckCircle2 className="w-3.5 h-3.5 text-[var(--teal-600)]" /> One-tap Telegram control
                </span>
              </div>
            </div>

            {/* Right-side Mascot Card */}
            <div className="flex flex-col items-center justify-center p-6 rounded-[20px] bg-[var(--surface)] border border-[var(--line)] shadow-[0_12px_40px_rgba(22,27,61,0.06)]">
              <SarathiMascot state="idle" size={280} />
            </div>
          </div>
        </section>

        {/* Chatbot vs Sarathi */}
        <section className="border-y border-[var(--line)] bg-[var(--surface)]">
          <div className="max-w-6xl mx-auto px-6 py-14 grid md:grid-cols-2 gap-6 items-center">
            <div className="space-y-3">
              <div className="text-xs font-semibold uppercase tracking-wide text-[var(--teal-600)]">
                Why an orchestrator
              </div>
              <h2 className="font-display font-bold text-2xl md:text-3xl">
                A chatbot answers once. Sarathi runs workflows.
              </h2>
              <p className="text-sm text-[var(--text-muted)] leading-relaxed">
                Instead of guessing in a single text box, Sarathi splits requests across specialist agents, saves
                LangGraph checkpoints so runs can pause for days, and shows every source before you decide.
              </p>
            </div>

            <div className="rounded-[16px] border border-[var(--line)] bg-[var(--bg)] divide-y divide-[var(--line)] text-sm">
              <div className="p-4 flex items-center justify-between gap-4">
                <span className="text-[var(--text-muted)]">Forgets after chat</span>
                <span className="font-semibold text-[var(--indigo-900)]">Persistent checkpoints &amp; resume</span>
              </div>
              <div className="p-4 flex items-center justify-between gap-4">
                <span className="text-[var(--text-muted)]">Guesses prices &amp; dates</span>
                <span className="font-semibold text-[var(--indigo-900)]">Verifies live in Chromium</span>
              </div>
              <div className="p-4 flex items-center justify-between gap-4">
                <span className="text-[var(--text-muted)]">Acts blindly or can&apos;t act</span>
                <span className="font-semibold text-[var(--marigold-500)]">Pauses for your Approve tap</span>
              </div>
            </div>
          </div>
        </section>

        {/* Workflows Grid */}
        <section id="workflows" className="max-w-6xl mx-auto px-6 py-16 space-y-8">
          <div className="max-w-2xl">
            <div className="text-xs font-semibold uppercase tracking-wide text-[var(--indigo-700)]">
              Capabilities
            </div>
            <h2 className="font-display font-bold text-2xl md:text-3xl mt-1">
              Five specialist workflows, one command bar
            </h2>
          </div>

          <div className="grid md:grid-cols-3 gap-5">
            {WORKFLOWS.map((wf) => {
              const Icon = wf.icon;
              return (
                <div
                  key={wf.title}
                  className="p-5 rounded-[16px] bg-[var(--surface)] border border-[var(--line)] space-y-2.5"
                >
                  <div className="w-9 h-9 rounded-[10px] bg-[var(--surface-2)] border border-[var(--line)] flex items-center justify-center">
                    <Icon className={`w-4 h-4 ${wf.color}`} />
                  </div>
                  <h3 className="font-display font-semibold text-base">{wf.title}</h3>
                  <p className="text-xs text-[var(--text-muted)] leading-relaxed">{wf.desc}</p>
                </div>
              );
            })}
          </div>
        </section>

        {/* How It Works */}
        <section id="how-it-works" className="border-t border-[var(--line)] bg-[var(--surface)]">
          <div className="max-w-6xl mx-auto px-6 py-16 space-y-8">
            <div>
              <div className="text-xs font-semibold uppercase tracking-wide text-[var(--teal-600)]">
                The Rath pipeline
              </div>
              <h2 className="font-display font-bold text-2xl md:text-3xl mt-1">
                From prompt to verified action
              </h2>
            </div>

            <div className="grid md:grid-cols-4 gap-4">
              {STEPS.map((st) => (
                <div
                  key={st.num}
                  className={`p-5 rounded-[16px] border space-y-2 ${
                    st.highlight
                      ? "border-2 border-[var(--marigold-500)] bg-[var(--bg)]"
                      : "border-[var(--line)] bg-[var(--bg)]"
                  }`}
                >
                  <div className="font-mono text-xs font-semibold text-[var(--text-muted)]">{st.num}</div>
                  <h3 className="font-display font-semibold text-base">{st.title}</h3>
                  <p className="text-xs text-[var(--text-muted)] leading-relaxed">{st.desc}</p>
                </div>
              ))}
            </div>
          </div>
        </section>

        {/* Trust & Security Banner */}
        <section id="trust" className="max-w-6xl mx-auto px-6 py-16">
          <div className="p-8 md:p-10 rounded-[20px] bg-[var(--indigo-900)] text-white flex flex-col md:flex-row md:items-center justify-between gap-6">
            <div className="max-w-xl space-y-2">
              <div className="inline-flex items-center gap-2 text-xs font-medium text-[var(--marigold-500)]">
                <Lock className="w-3.5 h-3.5" /> Security &amp; privacy by design
              </div>
              <h2 className="font-display font-bold text-2xl md:text-3xl">
                Encrypted tokens, backend-enforced approvals.
              </h2>
              <p className="text-sm text-white/75 leading-relaxed">
                OAuth credentials are Fernet-encrypted at rest and deleted immediately on disconnect. Web snippets are
                treated strictly as untrusted data and can never trigger tool calls without your approval.
              </p>
            </div>
            <div className="flex flex-wrap gap-3 shrink-0">
              <Link
                href="/login"
                className="inline-flex items-center gap-2 px-5 py-3 rounded-[10px] bg-[var(--marigold-500)] text-[var(--indigo-900)] font-semibold text-sm"
              >
                Create free account <ArrowRight className="w-4 h-4" />
              </Link>
            </div>
          </div>
        </section>
      </main>

      {/* Footer */}
      <footer className="border-t border-[var(--line)] bg-[var(--surface)]">
        <div className="max-w-6xl mx-auto px-6 py-6 flex flex-wrap items-center justify-between gap-4 text-xs text-[var(--text-muted)]">
          <div className="flex items-center gap-2">
            <SarathiLogo size={18} />
            <span className="font-display font-semibold text-[var(--text)]">Sarathi</span>
            <span className="font-devanagari">सारथि</span>
            <span>· You choose the destination. It handles the road.</span>
          </div>
          <div className="flex items-center gap-4">
            <Link href="/login" className="hover:text-[var(--text)]">Sign in</Link>
            <Link href="/home" className="hover:text-[var(--text)]">Workspace</Link>
            <Link href="/connect" className="hover:text-[var(--text)]">Connect</Link>
          </div>
        </div>
      </footer>
    </div>
  );
}
