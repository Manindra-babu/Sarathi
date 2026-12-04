"use client";

import { useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { ArrowLeft, Bell, Eye, EyeOff, Lock, Mail, ShieldCheck, Sparkles, User } from "lucide-react";
import { apiFetch } from "@/lib/api";
import { SarathiLogo } from "@/components/shell/SarathiLogo";

export default function LoginPage() {
  const router = useRouter();
  const [mode, setMode] = useState<"login" | "register">("login");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [displayName, setDisplayName] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  async function onSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError("");
    setLoading(true);
    try {
      const path = mode === "login" ? "/auth/login" : "/auth/register";
      await apiFetch(path, {
        method: "POST",
        body: JSON.stringify(
          mode === "login" ? { email, password } : { email, password, display_name: displayName }
        ),
      });
      router.push("/home");
    } catch (err: any) {
      setError(err.message || "Authentication failed");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="min-h-screen grid md:grid-cols-2 bg-[var(--bg)] text-[var(--text)]">
      {/* Left Brand Panel (Night Indigo) */}
      <div className="hidden md:flex flex-col justify-between bg-[var(--indigo-900)] text-white p-10 relative overflow-hidden">
        <div className="flex items-center gap-3 z-10">
          <SarathiLogo spinning size={32} />
          <div>
            <div className="font-display font-bold text-xl leading-none">Sarathi</div>
            <div className="font-devanagari text-xs text-white/70 mt-0.5">सारथि</div>
          </div>
        </div>

        <div className="max-w-md space-y-6 z-10">
          <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full text-xs font-medium bg-white/10 border border-white/15">
            <span className="w-2 h-2 rounded-full bg-[var(--marigold-500)]" />
            The charioteer for your digital life
          </div>
          <h2 className="font-display font-bold text-3xl leading-snug">
            You hold the reins. Sarathi handles the road.
          </h2>
          <p className="text-sm text-white/75 leading-relaxed">
            Run multi-agent workflows across your inbox, live web pages, routes, and GitHub—and always approve before
            any external action executes.
          </p>

          <div className="space-y-3 pt-2">
            <div className="flex items-start gap-3 p-3 rounded-[12px] bg-white/5 border border-white/10">
              <ShieldCheck className="w-4 h-4 text-[var(--marigold-500)] shrink-0 mt-0.5" />
              <div className="text-xs">
                <div className="font-semibold">Approval-gated execution</div>
                <div className="text-white/70">Calendar events, blocks, and submissions pause until you tap Approve.</div>
              </div>
            </div>
            <div className="flex items-start gap-3 p-3 rounded-[12px] bg-white/5 border border-white/10">
              <Sparkles className="w-4 h-4 text-[var(--teal-600)] shrink-0 mt-0.5" />
              <div className="text-xs">
                <div className="font-semibold">Live Rath graph &amp; trust checks</div>
                <div className="text-white/70">Every web claim is scored and backed by real browser screenshots.</div>
              </div>
            </div>
            <div className="flex items-start gap-3 p-3 rounded-[12px] bg-white/5 border border-white/10">
              <Bell className="w-4 h-4 text-white/80 shrink-0 mt-0.5" />
              <div className="text-xs">
                <div className="font-semibold">Background watches &amp; Telegram alerts</div>
                <div className="text-white/70">Get notified on your phone the moment an interview reply arrives.</div>
              </div>
            </div>
          </div>
        </div>

        <div className="text-xs text-white/50 z-10">
          Sarathi · Built for calm, verifiable automation
        </div>
      </div>

      {/* Right Auth Panel */}
      <div className="flex flex-col justify-center items-center p-6 md:p-12">
        <div className="w-full max-w-md space-y-6">
          <div className="flex items-center justify-between">
            <Link
              href="/"
              className="inline-flex items-center gap-1.5 text-xs font-medium text-[var(--text-muted)] hover:text-[var(--text)]"
            >
              <ArrowLeft className="w-3.5 h-3.5" /> Back to home
            </Link>
            <div className="flex items-center gap-2 md:hidden">
              <SarathiLogo size={22} />
              <span className="font-display font-bold text-base">Sarathi</span>
            </div>
          </div>

          <div className="rounded-[16px] bg-[var(--surface)] border border-[var(--line)] p-6 md:p-7 space-y-5">
            <div>
              <h1 className="font-display font-bold text-2xl">
                {mode === "login" ? "Welcome back" : "Create your account"}
              </h1>
              <p className="text-sm text-[var(--text-muted)] mt-1">
                {mode === "login" ? "Sign in to steer your workflows." : "Start running approval-gated workflows."}
              </p>
            </div>

            {/* Mode Switcher */}
            <div className="grid grid-cols-2 p-1 rounded-[10px] bg-[var(--surface-2)] border border-[var(--line)]">
              <button
                type="button"
                onClick={() => {
                  setMode("login");
                  setError("");
                }}
                className={`py-1.5 rounded-[8px] text-xs font-semibold transition-colors ${
                  mode === "login" ? "bg-[var(--surface)] text-[var(--text)] shadow-sm" : "text-[var(--text-muted)]"
                }`}
              >
                Sign in
              </button>
              <button
                type="button"
                onClick={() => {
                  setMode("register");
                  setError("");
                }}
                className={`py-1.5 rounded-[8px] text-xs font-semibold transition-colors ${
                  mode === "register" ? "bg-[var(--surface)] text-[var(--text)] shadow-sm" : "text-[var(--text-muted)]"
                }`}
              >
                Create account
              </button>
            </div>

            {error && (
              <div className="p-3 rounded-[10px] bg-[var(--sindoor-600)]/10 border border-[var(--sindoor-600)]/30 text-sm text-[var(--sindoor-600)]">
                {error}
              </div>
            )}

            <form onSubmit={onSubmit} className="space-y-4">
              {mode === "register" && (
                <div>
                  <label className="block text-xs font-medium mb-1.5">Display name</label>
                  <div className="relative">
                    <User className="w-4 h-4 text-[var(--text-muted)] absolute left-3 top-1/2 -translate-y-1/2" />
                    <input
                      type="text"
                      value={displayName}
                      onChange={(e) => setDisplayName(e.target.value)}
                      placeholder="Mani"
                      className="w-full pl-9 pr-3 py-2.5 rounded-[8px] border border-[var(--line)] bg-[var(--bg)] text-sm"
                    />
                  </div>
                </div>
              )}

              <div>
                <label className="block text-xs font-medium mb-1.5">Email</label>
                <div className="relative">
                  <Mail className="w-4 h-4 text-[var(--text-muted)] absolute left-3 top-1/2 -translate-y-1/2" />
                  <input
                    type="email"
                    required
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                    placeholder="you@example.com"
                    className="w-full pl-9 pr-3 py-2.5 rounded-[8px] border border-[var(--line)] bg-[var(--bg)] text-sm"
                  />
                </div>
              </div>

              <div>
                <label className="block text-xs font-medium mb-1.5">Password</label>
                <div className="relative">
                  <Lock className="w-4 h-4 text-[var(--text-muted)] absolute left-3 top-1/2 -translate-y-1/2" />
                  <input
                    type={showPassword ? "text" : "password"}
                    required
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    placeholder="••••••••"
                    className="w-full pl-9 pr-10 py-2.5 rounded-[8px] border border-[var(--line)] bg-[var(--bg)] text-sm"
                  />
                  <button
                    type="button"
                    onClick={() => setShowPassword((s) => !s)}
                    aria-label={showPassword ? "Hide password" : "Show password"}
                    className="absolute right-2.5 top-1/2 -translate-y-1/2 text-[var(--text-muted)] hover:text-[var(--text)]"
                  >
                    {showPassword ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
                  </button>
                </div>
              </div>

              <button
                type="submit"
                disabled={loading}
                className="w-full py-2.5 rounded-[10px] bg-[var(--indigo-700)] text-white font-semibold text-sm hover:opacity-95 disabled:opacity-60"
              >
                {loading ? "Please wait…" : mode === "login" ? "Sign in" : "Create account"}
              </button>
            </form>
          </div>
        </div>
      </div>
    </div>
  );
}
