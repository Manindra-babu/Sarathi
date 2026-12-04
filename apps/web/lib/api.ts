export async function apiFetch<T = any>(path: string, init: RequestInit = {}): Promise<T> {
  const res = await fetch(`/api/v1${path}`, {
    ...init,
    credentials: "include",
    headers: {
      "Content-Type": "application/json",
      ...(init.headers || {}),
    },
  });
  if (!res.ok) {
    let detail = `Request failed (${res.status})`;
    try {
      const data = await res.json();
      if (data?.detail) detail = data.detail;
    } catch {
      // ignore
    }
    throw new Error(detail);
  }
  return res.json();
}

export interface ClaimCheck {
  id: string;
  claim: string | null;
  source_url: string | null;
  primary_source_url: string | null;
  trust_score: number;
  label: "verified" | "likely" | "unverified" | "suspicious";
  flags: string[];
  agreeing_sources: string[];
  conflict: boolean;
  evidence_id: string | null;
  checked_at: string | null;
}

export async function voteSource(domain: string, vote: "trust" | "fake" | "block") {
  return apiFetch<{ ok: boolean; domain: string; vote: string; blocked: boolean }>(
    `/sources/${encodeURIComponent(domain)}/vote`,
    {
      method: "POST",
      body: JSON.stringify({ vote }),
    }
  );
}
