"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
  CheckCircle2,
  Github,
  Mail,
  Send,
  ShieldCheck,
  Trash2,
  User,
  Zap,
} from "lucide-react";
import { apiFetch } from "@/lib/api";

function StatusBadge({ status }: { status?: string }) {
  const isConnected = status === "connected";
  return (
    <span
      className={`inline-flex items-center gap-1.5 text-xs px-2.5 py-1 rounded-full font-medium ${
        isConnected
          ? "bg-[var(--teal-600)]/15 text-[var(--teal-600)]"
          : "bg-[var(--surface-2)] text-[var(--text-muted)] border border-[var(--line)]"
      }`}
    >
      {isConnected && <CheckCircle2 className="w-3.5 h-3.5" />}
      {isConnected ? "Connected" : "Not connected"}
    </span>
  );
}

export default function ConnectPage() {
  const qc = useQueryClient();
  const [tgCode, setTgCode] = useState<{ command: string; bot_username: string } | null>(null);
  const [ghUser, setGhUser] = useState("");
  const [testNotice, setTestNotice] = useState<Record<string, string>>({});

  const { data: conns } = useQuery({
    queryKey: ["connections"],
    queryFn: () => apiFetch<any>("/connect"),
  });

  const { data: profile } = useQuery({
    queryKey: ["profile"],
    queryFn: () => apiFetch<any>("/profile"),
  });

  useEffect(() => {
    if (conns?.github?.username && !ghUser) {
      setGhUser(conns.github.username);
    }
  }, [conns?.github?.username, ghUser]);

  async function generateTelegramCode() {
    const res = await apiFetch<{ command: string; bot_username: string }>("/connect/telegram/code", {
      method: "POST",
    });
    setTgCode(res);
  }

  async function connectGithub(e: React.FormEvent) {
    e.preventDefault();
    if (!ghUser.trim()) return;
    await apiFetch("/connect/github", {
      method: "POST",
      body: JSON.stringify({ username: ghUser.trim() }),
    });
    qc.invalidateQueries({ queryKey: ["connections"] });
  }

  async function testProvider(provider: string) {
    try {
      await apiFetch(`/connect/${provider}/test`, { method: "POST" });
      setTestNotice((prev) => ({ ...prev, [provider]: "Connection verified" }));
    } catch (err: any) {
      setTestNotice((prev) => ({ ...prev, [provider]: err.message || "Test failed" }));
    }
    setTimeout(() => setTestNotice((prev) => ({ ...prev, [provider]: "" })), 3000);
  }

  async function disconnect(provider: string) {
    await apiFetch(`/connect/${provider}`, { method: "DELETE" });
    qc.invalidateQueries({ queryKey: ["connections"] });
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="font-display font-bold text-2xl">Connect</h1>
          <p className="text-sm text-[var(--text-muted)] mt-0.5">
            Least-privilege connections. Tokens are Fernet-encrypted at rest and wiped immediately on disconnect.
          </p>
        </div>
        <span className="inline-flex items-center gap-1.5 text-xs px-3 py-1.5 rounded-full bg-[var(--surface)] border border-[var(--line)] text-[var(--text-muted)]">
          <ShieldCheck className="w-3.5 h-3.5 text-[var(--teal-600)]" />
          Encrypted at rest
        </span>
      </div>

      <div className="grid md:grid-cols-2 gap-5">
        {/* Telegram Card */}
        <div className="p-5 rounded-[16px] bg-[var(--surface)] border border-[var(--line)] flex flex-col justify-between gap-4">
          <div className="space-y-3">
            <div className="flex items-start justify-between gap-3">
              <div className="flex items-center gap-3">
                <div className="w-10 h-10 rounded-[10px] bg-[var(--surface-2)] border border-[var(--line)] flex items-center justify-center text-[var(--indigo-700)]">
                  <Send className="w-5 h-5" />
                </div>
                <div>
                  <h2 className="font-display font-semibold text-base">Telegram</h2>
                  <p className="text-xs text-[var(--text-muted)]">
                    {conns?.telegram?.chat_id ? `Linked chat ID: ${conns.telegram.chat_id}` : "Mobile alerts & approvals"}
                  </p>
                </div>
              </div>
              <StatusBadge status={conns?.telegram?.status} />
            </div>

            <p className="text-xs text-[var(--text-muted)] leading-relaxed">
              Receive critical email alerts and one-tap approval cards directly on your phone.
            </p>

            {tgCode && (
              <div className="p-3 rounded-[10px] bg-[var(--surface-2)] border border-[var(--line)] text-xs space-y-2">
                <div>
                  Send this to <strong>@{tgCode.bot_username}</strong> on Telegram:
                </div>
                <div className="font-mono font-semibold text-sm select-all">{tgCode.command}</div>
                <a
                  href={`https://t.me/${tgCode.bot_username}?start=${tgCode.command.replace("/start ", "")}`}
                  target="_blank"
                  rel="noreferrer"
                  className="inline-block px-3 py-1.5 rounded-[8px] bg-[var(--teal-600)] text-white font-semibold"
                >
                  Open @{tgCode.bot_username} &amp; Link
                </a>
              </div>
            )}
          </div>

          <div className="pt-3 border-t border-[var(--line)] flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <button
                onClick={generateTelegramCode}
                className="px-3.5 py-2 rounded-[10px] bg-[var(--indigo-700)] text-white text-xs font-semibold hover:opacity-95"
              >
                {conns?.telegram?.status === "connected" ? "Relink device" : "Generate link code"}
              </button>
              {conns?.telegram?.status === "connected" && (
                <button
                  onClick={() => testProvider("telegram")}
                  className="inline-flex items-center gap-1 px-3 py-2 rounded-[10px] border border-[var(--line)] text-xs font-medium hover:bg-[var(--surface-2)]"
                >
                  <Zap className="w-3.5 h-3.5" /> Test
                </button>
              )}
            </div>

            {conns?.telegram?.status === "connected" && (
              <button
                onClick={() => disconnect("telegram")}
                className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-[8px] border border-[var(--line)] text-xs text-[var(--text-muted)] hover:border-[var(--sindoor-600)] hover:text-[var(--sindoor-600)] transition-colors"
              >
                <Trash2 className="w-3.5 h-3.5" /> Disconnect
              </button>
            )}
          </div>
          {testNotice.telegram && <div className="text-xs text-[var(--teal-600)]">{testNotice.telegram}</div>}
        </div>

        {/* GitHub Card */}
        <div className="p-5 rounded-[16px] bg-[var(--surface)] border border-[var(--line)] flex flex-col justify-between gap-4">
          <div className="space-y-3">
            <div className="flex items-start justify-between gap-3">
              <div className="flex items-center gap-3">
                <div className="w-10 h-10 rounded-[10px] bg-[var(--surface-2)] border border-[var(--line)] flex items-center justify-center text-[var(--indigo-700)]">
                  <Github className="w-5 h-5" />
                </div>
                <div>
                  <h2 className="font-display font-semibold text-base">GitHub</h2>
                  <p className="text-xs text-[var(--text-muted)]">
                    {conns?.github?.username ? `Account: ${conns.github.username}` : "Skill profile & release tracking"}
                  </p>
                </div>
              </div>
              <StatusBadge status={conns?.github?.status} />
            </div>

            <p className="text-xs text-[var(--text-muted)] leading-relaxed">
              Read-only access (<code>read:user</code>, <code>repo</code>) to inspect dependency files and match your repos against roles.
            </p>

            <form id="github-connect-form" onSubmit={connectGithub} className="flex gap-2">
              <input
                type="text"
                value={ghUser}
                onChange={(e) => setGhUser(e.target.value)}
                placeholder="GitHub username"
                className="flex-1 px-3 py-2 rounded-[8px] border border-[var(--line)] bg-[var(--bg)] text-sm"
              />
              <button
                type="submit"
                className="px-4 py-2 rounded-[10px] bg-[var(--indigo-700)] text-white text-xs font-semibold hover:opacity-95"
              >
                Save
              </button>
            </form>
          </div>

          <div className="pt-3 border-t border-[var(--line)] flex flex-wrap items-center justify-between gap-2">
            {conns?.github?.status === "connected" ? (
              <button
                onClick={() => testProvider("github")}
                className="inline-flex items-center gap-1 px-3 py-2 rounded-[10px] border border-[var(--line)] text-xs font-medium hover:bg-[var(--surface-2)]"
              >
                <Zap className="w-3.5 h-3.5" /> Test connection
              </button>
            ) : (
              <span className="text-xs text-[var(--text-muted)]">Enter username above</span>
            )}

            {conns?.github?.status === "connected" && (
              <button
                onClick={() => disconnect("github")}
                className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-[8px] border border-[var(--line)] text-xs text-[var(--text-muted)] hover:border-[var(--sindoor-600)] hover:text-[var(--sindoor-600)] transition-colors"
              >
                <Trash2 className="w-3.5 h-3.5" /> Disconnect
              </button>
            )}
          </div>
          {testNotice.github && <div className="text-xs text-[var(--teal-600)]">{testNotice.github}</div>}
        </div>

        {/* Gmail & Calendar Card */}
        <div className="p-5 rounded-[16px] bg-[var(--surface)] border border-[var(--line)] flex flex-col justify-between gap-4">
          <div className="space-y-3">
            <div className="flex items-start justify-between gap-3">
              <div className="flex items-center gap-3">
                <div className="w-10 h-10 rounded-[10px] bg-[var(--surface-2)] border border-[var(--line)] flex items-center justify-center text-[var(--indigo-700)]">
                  <Mail className="w-5 h-5" />
                </div>
                <div>
                  <h2 className="font-display font-semibold text-base">Gmail &amp; Google Calendar</h2>
                  <p className="text-xs text-[var(--text-muted)]">OAuth 2.0 · Auto-refresh enabled</p>
                </div>
              </div>
              <StatusBadge status={conns?.google?.status} />
            </div>

            <div className="text-xs text-[var(--text-muted)] space-y-1">
              <div>
                <strong>Can do:</strong> Read inbox for triage, add <code>Sarathi/Handled</code> labels, create approved calendar events.
              </div>
              <div>
                <strong>Cannot do:</strong> Send emails or delete mail without your approval.
              </div>
            </div>
          </div>

          <div className="pt-3 border-t border-[var(--line)] flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <a
                href="/api/v1/connect/google/start"
                className="px-3.5 py-2 rounded-[10px] bg-[var(--indigo-700)] text-white text-xs font-semibold inline-block hover:opacity-95"
              >
                {conns?.google?.status === "connected" ? "Reconnect Google" : "Connect Gmail & Calendar"}
              </a>
              {conns?.google?.status === "connected" && (
                <button
                  onClick={() => testProvider("google")}
                  className="inline-flex items-center gap-1 px-3 py-2 rounded-[10px] border border-[var(--line)] text-xs font-medium hover:bg-[var(--surface-2)]"
                >
                  <Zap className="w-3.5 h-3.5" /> Test
                </button>
              )}
            </div>

            {conns?.google?.status === "connected" && (
              <button
                onClick={() => disconnect("google")}
                className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-[8px] border border-[var(--line)] text-xs text-[var(--text-muted)] hover:border-[var(--sindoor-600)] hover:text-[var(--sindoor-600)] transition-colors"
              >
                <Trash2 className="w-3.5 h-3.5" /> Disconnect
              </button>
            )}
          </div>
          {testNotice.google && <div className="text-xs text-[var(--teal-600)]">{testNotice.google}</div>}
        </div>

        {/* Profile Card */}
        <div className="p-5 rounded-[16px] bg-[var(--surface)] border border-[var(--line)] flex flex-col justify-between gap-4">
          <div className="space-y-3">
            <div className="flex items-start justify-between gap-3">
              <div className="flex items-center gap-3">
                <div className="w-10 h-10 rounded-[10px] bg-[var(--surface-2)] border border-[var(--line)] flex items-center justify-center text-[var(--indigo-700)]">
                  <User className="w-5 h-5" />
                </div>
                <div>
                  <h2 className="font-display font-semibold text-base">Profile</h2>
                  <p className="text-xs text-[var(--text-muted)]">Used for route origin &amp; form pre-fill</p>
                </div>
              </div>
              <StatusBadge status={profile?.full_name ? "connected" : "not_connected"} />
            </div>

            <div className="grid grid-cols-2 gap-2 text-xs bg-[var(--surface-2)] p-3 rounded-[10px]">
              <div>
                <span className="text-[var(--text-muted)]">Name:</span>{" "}
                <span className="font-medium">{profile?.full_name || "Not set"}</span>
              </div>
              <div>
                <span className="text-[var(--text-muted)]">Phone:</span>{" "}
                <span className="font-medium">{profile?.phone || "Not set"}</span>
              </div>
              <div className="col-span-2">
                <span className="text-[var(--text-muted)]">Location:</span>{" "}
                <span className="font-medium">{profile?.location_label || "Not set"}</span>
              </div>
            </div>
          </div>

          <div className="pt-3 border-t border-[var(--line)] flex items-center justify-between">
            <Link
              href="/settings"
              className="px-3.5 py-2 rounded-[10px] border border-[var(--line)] text-xs font-semibold hover:bg-[var(--surface-2)]"
            >
              Edit profile in Settings
            </Link>
          </div>
        </div>
      </div>
    </div>
  );
}
