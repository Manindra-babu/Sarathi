"use client";

import { useEffect, useRef } from "react";
import L from "leaflet";
import "leaflet/dist/leaflet.css";

interface RouteMapProps {
  origin: { lat: number; lng: number };
  results: Array<{
    name: string;
    lat: number;
    lng: number;
    distance_km?: number;
    duration_min?: number;
    geometry?: { type: string; coordinates: [number, number][] } | null;
  }>;
  selectedIndex: number;
}

export function RouteMap({
  origin,
  results,
  selectedIndex,
  tileStyle = "osm",
}: RouteMapProps & { tileStyle?: "osm" | "clean" | "satellite" }) {
  const containerRef = useRef<HTMLDivElement>(null);
  const mapRef = useRef<L.Map | null>(null);
  const layerRef = useRef<L.LayerGroup | null>(null);
  const tileRef = useRef<L.TileLayer | null>(null);

  useEffect(() => {
    if (!containerRef.current || mapRef.current) return;
    const map = L.map(containerRef.current).setView([origin.lat, origin.lng], 13);
    const tile = L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
      attribution: "&copy; OpenStreetMap contributors",
    }).addTo(map);
    const layerGroup = L.layerGroup().addTo(map);
    mapRef.current = map;
    tileRef.current = tile;
    layerRef.current = layerGroup;

    return () => {
      map.remove();
      mapRef.current = null;
      tileRef.current = null;
      layerRef.current = null;
    };
  }, [origin.lat, origin.lng]);

  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;
    if (tileRef.current) {
      map.removeLayer(tileRef.current);
    }
    const urls = {
      osm: "https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png",
      clean: "https://server.arcgisonline.com/ArcGIS/rest/services/World_Street_Map/MapServer/tile/{z}/{y}/{x}",
      satellite: "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}",
    };
    tileRef.current = L.tileLayer(urls[tileStyle], {
      attribution: tileStyle === "osm" ? "&copy; OpenStreetMap contributors" : "&copy; Esri",
    }).addTo(map);
  }, [tileStyle]);

  useEffect(() => {
    const map = mapRef.current;
    const group = layerRef.current;
    if (!map || !group) return;

    group.clearLayers();

    // Origin marker (indigo)
    L.circleMarker([origin.lat, origin.lng], {
      radius: 8,
      color: "#161B3D",
      fillColor: "#2B3270",
      fillOpacity: 1,
      weight: 2,
    })
      .bindPopup("Your location")
      .addTo(group);

    const bounds: [number, number][] = [[origin.lat, origin.lng]];

    results.forEach((r, idx) => {
      const isSelected = idx === selectedIndex;
      bounds.push([r.lat, r.lng]);

      L.circleMarker([r.lat, r.lng], {
        radius: isSelected ? 10 : 7,
        color: isSelected ? "#0E8A8A" : "#6B7088",
        fillColor: isSelected ? "#0E8A8A" : "#ECE8F6",
        fillOpacity: 0.95,
        weight: 2,
      })
        .bindPopup(`<b>${r.name}</b><br/>${r.distance_km ?? "?"} km · ${r.duration_min ?? "?"} min`)
        .addTo(group);

      if (isSelected && r.geometry?.coordinates?.length) {
        const latLngs = r.geometry.coordinates.map(([lng, lat]) => [lat, lng] as [number, number]);
        L.polyline(latLngs, { color: "#2B3270", weight: 4, opacity: 0.9 }).addTo(group);
      }
    });

    if (bounds.length > 1) {
      map.fitBounds(bounds, { padding: [32, 32] });
    } else {
      map.setView([origin.lat, origin.lng], 13);
    }
  }, [origin, results, selectedIndex]);

  return (
    <div
      ref={containerRef}
      className="h-[380px] w-full rounded-[16px] border border-[var(--line)] overflow-hidden z-0"
    />
  );
}
