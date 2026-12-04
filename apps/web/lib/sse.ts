export interface RunEvent {
  type: string;
  node?: string;
  ts?: string;
  message?: string;
  model?: string;
  action_id?: string;
  action_type?: string;
  preview?: Record<string, any>;
  evidence_id?: string;
  kind?: string;
  url?: string;
  claim?: string;
  status?: string;
  summary?: string;
}

export function subscribeRunEvents(
  runId: string,
  onEvent: (ev: RunEvent) => void,
  onError?: (err: Event) => void
): () => void {
  const es = new EventSource(`/api/v1/runs/${runId}/stream`, { withCredentials: true });
  es.onmessage = (msg) => {
    try {
      const parsed: RunEvent = JSON.parse(msg.data);
      onEvent(parsed);
      if (parsed.type === "run.completed" || parsed.type === "run.cancelled") {
        es.close();
      }
    } catch {
      // ignore malformed frames
    }
  };
  es.onerror = (err) => {
    if (onError) onError(err);
  };
  return () => es.close();
}
