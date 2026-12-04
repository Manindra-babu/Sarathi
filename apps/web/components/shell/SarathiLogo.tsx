"use client";

interface SarathiLogoProps {
  spinning?: boolean;
  needsApproval?: boolean;
  size?: number;
}

export function SarathiLogo({ spinning = false, needsApproval = false, size = 28 }: SarathiLogoProps) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 32 32"
      fill="none"
      aria-hidden="true"
      className={spinning && !needsApproval ? "chakra-spin" : ""}
    >
      <circle cx="16" cy="16" r="11" stroke="currentColor" strokeWidth="2" />
      <circle cx="16" cy="16" r="2.5" fill={needsApproval ? "var(--marigold-500)" : "currentColor"} />
      <line x1="16" y1="5" x2="16" y2="27" stroke="currentColor" strokeWidth="1.5" />
      <line x1="5" y1="16" x2="27" y2="16" stroke="currentColor" strokeWidth="1.5" />
      <line x1="8.2" y1="8.2" x2="23.8" y2="23.8" stroke="currentColor" strokeWidth="1.5" />
      <line x1="23.8" y1="8.2" x2="8.2" y2="23.8" stroke="currentColor" strokeWidth="1.5" />
      {/* Extended spoke into road line */}
      <line x1="16" y1="27" x2="29" y2="27" stroke="currentColor" strokeWidth="2" strokeLinecap="round" />
    </svg>
  );
}
