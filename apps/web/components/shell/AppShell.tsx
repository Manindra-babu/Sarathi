"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import {
  Activity,
  Bell,
  CheckCircle2,
  Eye,
  Home,
  Link2,
  MapPin,
  Moon,
  Settings,
  Sun,
  Workflow,
  LogOut,
} from "lucide-react";
import { apiFetch } from "@/lib/api";
import { useUIStore } from "@/lib/store";
import { SarathiLogo } from "./SarathiLogo";

const NAV_ITEMS = [
  { href: "/home", label: "Home", icon: Home },
  { href: "/runs", label: "Runs", icon: Activity },
  { href: "/approvals", label: "Approvals", icon: CheckCircle2, badgeKey: "approvals" },
  { href: "/watchlist", label: "Watchlist", icon: Eye },
  { href: "/workflows", label: "Workflows", icon: Workflow },
  { href: "/route", label: "Route planner", icon: MapPin },
  { href: "/connect", label: "Connect", icon: Link2 },
  { href: "/settings", label: "Settings", icon: Settings },
];

export function AppShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const router = useRouter();
  const { theme, toggleTheme } = useUIStore();

  const { data: user } = useQuery({
    queryKey: ["me"],
    queryFn: () => apiFetch("/auth/me"),
    retry: false,
  });

  const { data: pending } = useQuery({
    queryKey: ["approvals", "pending"],
    queryFn: () => apiFetch<any[]>("/approvals?status=pending"),
    retry: false,
    refetchInterval: 10000,
  });

  const pendingCount = Array.isArray(pending) ? pending.length : 0;

  async function handleLogout() {
    await apiFetch("/auth/logout", { method: "POST" });
    router.push("/login");
  }

  return (
    <div className="min-h-screen flex flex-col md:flex-row bg-[var(--bg)] text-[var(--text)]">
      {/* Desktop Sidebar */}
      <aside className="hidden md:flex md:w-60 md:flex-col bg-[var(--indigo-900)] text-white shrink-0 border-r border-white/10">
        <div className="p-5 flex items-center gap-3 border-b border-white/10">
          <SarathiLogo needsApproval={pendingCount > 0} size={28} />
          <div>
            <div className="font-display font-bold text-lg leading-none">Sarathi</div>
            <div className="font-devanagari text-xs text-white/70 mt-0.5">सारथि</div>
          </div>
        </div>

        <nav className="flex-1 p-3 space-y-1" aria-label="Main navigation">
          {NAV_ITEMS.map((item) => {
            const Icon = item.icon;
            const active = pathname === item.href || pathname.startsWith(item.href + "/");
            return (
              <Link
                key={item.href}
                href={item.href}
                className={`flex items-center justify-between px-3 py-2.5 rounded-[10px] text-sm font-medium transition-colors ${
                  active
                    ? "bg-[var(--indigo-700)] text-white"
                    : "text-white/75 hover:bg-white/10 hover:text-white"
                }`}
              >
                <span className="flex items-center gap-2.5">
                  <Icon className="w-4 h-4" />
                  {item.label}
                </span>
                {item.badgeKey === "approvals" && pendingCount > 0 && (
                  <span className="px-2 py-0.5 text-xs font-semibold rounded-full bg-[var(--marigold-500)] text-[var(--indigo-900)]">
                    {pendingCount}
                  </span>
                )}
              </Link>
            );
          })}
        </nav>

        <div className="p-3 border-t border-white/10">
          <button
            onClick={handleLogout}
            className="w-full flex items-center gap-2.5 px-3 py-2 rounded-[10px] text-sm text-white/75 hover:bg-white/10 hover:text-white"
          >
            <LogOut className="w-4 h-4" />
            Sign out
          </button>
        </div>
      </aside>

      {/* Main Content */}
      <div className="flex-1 flex flex-col min-w-0 pb-16 md:pb-0">
        <header className="h-14 border-b border-[var(--line)] bg-[var(--surface)] px-4 md:px-6 flex items-center justify-between gap-4">
          <div className="flex items-center gap-2 md:hidden">
            <SarathiLogo needsApproval={pendingCount > 0} size={22} />
            <span className="font-display font-bold">Sarathi</span>
          </div>

          <div className="hidden md:block text-sm text-[var(--text-muted)]">
            Press <kbd className="px-1.5 py-0.5 text-xs border border-[var(--line)] rounded">/</kbd> on Home to run a workflow
          </div>

          <div className="flex items-center gap-3">
            <button
              onClick={toggleTheme}
              aria-label="Toggle theme"
              className="p-2 rounded-[10px] hover:bg-[var(--surface-2)] border border-[var(--line)]"
            >
              {theme === "light" ? <Moon className="w-4 h-4" /> : <Sun className="w-4 h-4" />}
            </button>

            <Link
              href="/approvals"
              aria-label={`Pending approvals (${pendingCount})`}
              className="relative p-2 rounded-[10px] hover:bg-[var(--surface-2)] border border-[var(--line)]"
            >
              <Bell className="w-4 h-4" />
              {pendingCount > 0 && (
                <span className="absolute -top-1 -right-1 w-4 h-4 rounded-full bg-[var(--marigold-500)] text-[var(--indigo-900)] text-[10px] font-bold flex items-center justify-center">
                  {pendingCount}
                </span>
              )}
            </Link>

            <div className="h-8 px-3 rounded-full bg-[var(--surface-2)] border border-[var(--line)] flex items-center text-xs font-semibold">
              {user?.display_name || user?.email || "Guest"}
            </div>
          </div>
        </header>

        <main className="flex-1 p-4 md:p-6 max-w-6xl w-full mx-auto">{children}</main>
      </div>

      {/* Mobile Bottom Nav */}
      <nav
        className="md:hidden fixed bottom-0 inset-x-0 bg-[var(--surface)] border-t border-[var(--line)] flex justify-around py-2 z-40"
        aria-label="Mobile navigation"
      >
        {NAV_ITEMS.slice(0, 5).map((item) => {
          const Icon = item.icon;
          const active = pathname === item.href;
          return (
            <Link
              key={item.href}
              href={item.href}
              className={`flex flex-col items-center text-[11px] px-2 py-1 ${
                active ? "text-[var(--indigo-700)] font-semibold" : "text-[var(--text-muted)]"
              }`}
            >
              <Icon className="w-4 h-4 mb-0.5" />
              {item.label}
            </Link>
          );
        })}
      </nav>
    </div>
  );
}
