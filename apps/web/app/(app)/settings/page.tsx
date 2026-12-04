"use client";

import { useEffect, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { apiFetch } from "@/lib/api";

export default function SettingsPage() {
  const { data: profile } = useQuery({
    queryKey: ["profile"],
    queryFn: () => apiFetch<any>("/profile"),
  });

  const [fullName, setFullName] = useState("");
  const [phone, setPhone] = useState("");
  const [resumeUrl, setResumeUrl] = useState("");
  const [locationLabel, setLocationLabel] = useState("");
  const [saved, setSaved] = useState(false);

  useEffect(() => {
    if (profile) {
      setFullName(profile.full_name || "");
      setPhone(profile.phone || "");
      setResumeUrl(profile.resume_url || "");
      setLocationLabel(profile.location_label || "");
    }
  }, [profile]);

  async function onSave(e: React.FormEvent) {
    e.preventDefault();
    await apiFetch("/profile", {
      method: "PUT",
      body: JSON.stringify({
        full_name: fullName,
        phone,
        resume_url: resumeUrl,
        location_label: locationLabel,
      }),
    });
    setSaved(true);
    setTimeout(() => setSaved(false), 2500);
  }

  return (
    <div className="space-y-6 max-w-xl">
      <h1 className="font-display font-bold text-2xl">Settings &amp; Profile</h1>
      <form
        onSubmit={onSave}
        className="p-5 rounded-[16px] bg-[var(--surface)] border border-[var(--line)] space-y-4"
      >
        <div>
          <label className="block text-sm font-medium mb-1">Full name (for form pre-fill)</label>
          <input
            type="text"
            value={fullName}
            onChange={(e) => setFullName(e.target.value)}
            className="w-full px-3 py-2 rounded-[6px] border border-[var(--line)] bg-[var(--bg)] text-sm"
          />
        </div>
        <div>
          <label className="block text-sm font-medium mb-1">Phone</label>
          <input
            type="text"
            value={phone}
            onChange={(e) => setPhone(e.target.value)}
            className="w-full px-3 py-2 rounded-[6px] border border-[var(--line)] bg-[var(--bg)] text-sm"
          />
        </div>
        <div>
          <label className="block text-sm font-medium mb-1">Resume URL</label>
          <input
            type="url"
            value={resumeUrl}
            onChange={(e) => setResumeUrl(e.target.value)}
            className="w-full px-3 py-2 rounded-[6px] border border-[var(--line)] bg-[var(--bg)] text-sm"
          />
        </div>
        <div>
          <label className="block text-sm font-medium mb-1">Default location</label>
          <input
            type="text"
            value={locationLabel}
            onChange={(e) => setLocationLabel(e.target.value)}
            placeholder="Bengaluru, India"
            className="w-full px-3 py-2 rounded-[6px] border border-[var(--line)] bg-[var(--bg)] text-sm"
          />
        </div>
        <div className="flex items-center gap-3">
          <button
            type="submit"
            className="px-4 py-2 rounded-[10px] bg-[var(--indigo-700)] text-white text-sm font-semibold"
          >
            Save profile
          </button>
          {saved && <span className="text-xs text-[var(--teal-600)] font-medium">Saved</span>}
        </div>
      </form>
    </div>
  );
}
