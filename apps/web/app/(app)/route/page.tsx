"use client";

import dynamic from "next/dynamic";
import { useState } from "react";
import { MapPin, Navigation } from "lucide-react";
import { apiFetch } from "@/lib/api";

const RouteMap = dynamic(() => import("@/components/route/RouteMap").then((m) => m.RouteMap), {
  ssr: false,
  loading: () => (
    <div className="h-[380px] w-full rounded-[16px] border border-[var(--line)] bg-[var(--surface)] flex items-center justify-center text-sm text-[var(--text-muted)]">
      Loading map…
    </div>
  ),
});

export default function RoutePlannerPage() {
  const [query, setQuery] = useState("pharmacy");
  const [mode, setMode] = useState<"driving" | "walking" | "cycling">("driving");
  const [tileStyle, setTileStyle] = useState<"osm" | "clean" | "satellite">("osm");
  const [origin, setOrigin] = useState<{ lat: number; lng: number } | null>(null);
  const [results, setResults] = useState<any[]>([]);
  const [webResults, setWebResults] = useState<any[]>([]);
  const [selectedIndex, setSelectedIndex] = useState(0);
  const [loading, setLoading] = useState(false);
  const [hasSearched, setHasSearched] = useState(false);

  function useMyLocation() {
    if (!navigator.geolocation) return;
    navigator.geolocation.getCurrentPosition((pos) => {
      setOrigin({ lat: pos.coords.latitude, lng: pos.coords.longitude });
    });
  }

  async function search(e: React.FormEvent) {
    e.preventDefault();
    setLoading(true);
    try {
      const payload: Record<string, any> = { query, mode };
      if (origin) {
        payload.lat = origin.lat;
        payload.lng = origin.lng;
      }
      const res = await apiFetch<{ origin: { lat: number; lng: number }; results: any[]; web_results?: any[] }>("/route/search", {
        method: "POST",
        body: JSON.stringify(payload),
      });
      if (res.origin) setOrigin(res.origin);
      setResults(res.results || []);
      setWebResults(res.web_results || []);
      setSelectedIndex(0);
      setHasSearched(true);
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="space-y-5">
      <h1 className="font-display font-bold text-2xl">Route planner</h1>

      <form
        onSubmit={search}
        className="p-4 rounded-[16px] bg-[var(--surface)] border border-[var(--line)] flex flex-wrap gap-3"
      >
        <input
          type="text"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          placeholder="Search place (e.g. pharmacy, passport office)…"
          className="flex-1 min-w-[200px] px-3 py-2 rounded-[6px] border border-[var(--line)] bg-[var(--bg)] text-sm"
        />
        <select
          value={mode}
          onChange={(e) => setMode(e.target.value as any)}
          className="px-3 py-2 rounded-[6px] border border-[var(--line)] bg-[var(--bg)] text-sm"
        >
          <option value="driving">Drive</option>
          <option value="walking">Walk</option>
          <option value="cycling">Cycle</option>
        </select>
        <select
          value={tileStyle}
          onChange={(e) => setTileStyle(e.target.value as any)}
          className="px-3 py-2 rounded-[6px] border border-[var(--line)] bg-[var(--bg)] text-sm"
        >
          <option value="osm">Street map</option>
          <option value="clean">Esri street</option>
          <option value="satellite">Satellite</option>
        </select>
        <button
          type="button"
          onClick={useMyLocation}
          className="px-3 py-2 rounded-[10px] border border-[var(--line)] text-sm font-medium hover:bg-[var(--surface-2)]"
        >
          Use my GPS
        </button>
        <button
          type="submit"
          disabled={loading}
          className="inline-flex items-center gap-2 px-4 py-2 rounded-[10px] bg-[var(--indigo-700)] text-white text-sm font-semibold"
        >
          <Navigation className="w-4 h-4" />
          {loading ? "Searching…" : "Find routes"}
        </button>
      </form>

      <div className="grid md:grid-cols-2 gap-4">
        <RouteMap origin={origin || { lat: 15.3784, lng: 78.9265 }} results={results} selectedIndex={selectedIndex} tileStyle={tileStyle} />

        <div className="space-y-3">
          {results.length === 0 && webResults.length === 0 && (
            <div className="p-5 rounded-[16px] bg-[var(--surface)] border border-[var(--line)] text-sm text-[var(--text-muted)] space-y-2">
              <div>
                {hasSearched
                  ? `No places mapped in OpenStreetMap near you for "${query}".`
                  : "Search for a nearby place to see OSRM routes and ETAs."}
              </div>
              {hasSearched && (
                <a
                  href={`https://www.google.com/maps/search/?api=1&query=${encodeURIComponent(query)}`}
                  target="_blank"
                  rel="noreferrer"
                  className="inline-block text-xs font-semibold text-[var(--teal-600)] underline"
                >
                  Open &ldquo;{query}&rdquo; in Google Maps →
                </a>
              )}
            </div>
          )}
          {results.length === 0 && webResults.length > 0 && (
            <div className="space-y-2.5">
              <div className="text-xs font-medium text-[var(--text-muted)]">
                Not mapped in OpenStreetMap — showing web directory results:
              </div>
              {webResults.map((w, idx) => (
                <a
                  key={idx}
                  href={w.url}
                  target="_blank"
                  rel="noreferrer"
                  className="block p-3.5 rounded-[12px] bg-[var(--surface)] border border-[var(--line)] hover:border-[var(--teal-600)] space-y-1"
                >
                  <div className="font-medium text-sm text-[var(--teal-600)]">{w.title}</div>
                  <div className="text-xs text-[var(--text-muted)] line-clamp-2">{w.content}</div>
                </a>
              ))}
              <a
                href={`https://www.google.com/maps/search/?api=1&query=${encodeURIComponent(query)}`}
                target="_blank"
                rel="noreferrer"
                className="inline-block text-xs font-semibold text-[var(--indigo-700)] underline pt-1"
              >
                Open &ldquo;{query}&rdquo; in Google Maps →
              </a>
            </div>
          )}
          {results.map((r, i) => (
            <button
              key={i}
              type="button"
              onClick={() => setSelectedIndex(i)}
              className={`w-full text-left p-4 rounded-[16px] bg-[var(--surface)] border flex items-start gap-3 transition-colors ${
                i === selectedIndex ? "border-2 border-[var(--teal-600)]" : "border-[var(--line)]"
              }`}
            >
              <MapPin className="w-5 h-5 text-[var(--teal-600)] shrink-0 mt-0.5" />
              <div>
                <div className="font-medium text-sm">{r.name}</div>
                <div className="text-xs text-[var(--text-muted)] mt-0.5">
                  {r.distance_km} km · ~{r.duration_min} min ({mode})
                </div>
              </div>
            </button>
          ))}
        </div>
      </div>
    </div>
  );
}
