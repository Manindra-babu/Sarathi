"use client";

import { useState } from "react";
import { Mascot } from "wobnimo/react";

export type MascotMood =
  | "idle"
  | "thinking"
  | "listening"
  | "speaking"
  | "sleeping"
  | "working"
  | "error"
  | "surprised"
  | "celebrating";

const CYCLE_MOODS: MascotMood[] = ["idle", "working", "celebrating", "thinking", "surprised"];

export function SarathiMascot({
  state = "idle",
  interactive = true,
  size = 280,
}: {
  state?: MascotMood;
  interactive?: boolean;
  size?: number;
}) {
  const [idx, setIdx] = useState(0);
  const activeState: MascotMood = interactive ? CYCLE_MOODS[idx] || state : state;

  return (
    <div
      onClick={() => interactive && setIdx((i) => (i + 1) % CYCLE_MOODS.length)}
      className="shrink-0 flex flex-col items-center justify-center cursor-pointer select-none"
      title="Move cursor to watch · Click to change mood"
      aria-hidden="true"
    >
      <Mascot
        character="volt"
        state={activeState}
        interactive={true}
        maxPixelRatio={3}
        framing={1.05}
        exposure={1.08}
        respectReducedMotion={false}
        style={{ width: size, height: size }}
      />
      {interactive && (
        <span className="mt-1 px-2.5 py-0.5 rounded-full text-[11px] font-medium bg-[var(--surface-2)] border border-[var(--line)] text-[var(--text-muted)]">
          {activeState} · click to switch
        </span>
      )}
    </div>
  );
}
