import useSWR from "swr";
import type {
  Entity,
  Edge,
  Claim,
  Document,
  EventItem,
  Insight,
  Contradiction,
  Community,
  Stats,
  GraphData,
  TimelineData,
  MapData,
  SearchResult,
  Hypothesis,
} from "./types";

const API_BASE =
  process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:59917";

async function fetcher<T>(url: string): Promise<T> {
  const res = await fetch(url);
  if (!res.ok) {
    const error = new Error(`API error: ${res.status} ${res.statusText}`);
    throw error;
  }
  return res.json();
}

// Stats
export function useStats() {
  return useSWR<Stats>(`${API_BASE}/api/stats`, fetcher);
}

// Entities
export function useEntities(params?: {
  type?: string;
  q?: string;
  limit?: number;
  sort?: string;
}) {
  const searchParams = new URLSearchParams();
  if (params?.type) searchParams.set("type", params.type);
  if (params?.q) searchParams.set("q", params.q);
  if (params?.limit) searchParams.set("limit", String(params.limit));
  if (params?.sort) searchParams.set("sort", params.sort);
  const qs = searchParams.toString();
  return useSWR<Entity[]>(
    `${API_BASE}/api/entities${qs ? `?${qs}` : ""}`,
    fetcher
  );
}

export function useEntity(id: string) {
  return useSWR<Entity>(`${API_BASE}/api/entities/${id}`, fetcher);
}

export function useEntityBySlug(slug: string) {
  return useSWR<Entity>(`${API_BASE}/api/entities/by-slug/${slug}`, fetcher);
}

export function useEntityEdges(id: string, depth: number = 1) {
  return useSWR<{ edges: Edge[]; entities: Entity[] }>(
    `${API_BASE}/api/entities/${id}/edges?depth=${depth}`,
    fetcher
  );
}

export function useEntityTimeline(id: string) {
  return useSWR<EventItem[]>(`${API_BASE}/api/entities/${id}/timeline`, fetcher);
}

export function useEntityDocuments(id: string) {
  return useSWR<Document[]>(`${API_BASE}/api/entities/${id}/documents`, fetcher);
}

export function useEntityNarrative(id: string) {
  return useSWR<Insight>(`${API_BASE}/api/entities/${id}/narrative`, fetcher);
}

export function useEntityContradictions(id: string) {
  return useSWR<Contradiction[]>(
    `${API_BASE}/api/entities/${id}/contradictions`,
    fetcher
  );
}

export function useEntityGaps(id: string) {
  return useSWR<Insight[]>(`${API_BASE}/api/entities/${id}/gaps`, fetcher);
}

export function useEntityClaims(id: string) {
  return useSWR<Claim[]>(
    `${API_BASE}/api/entities/${id}?include_claims=true`,
    async (url: string) => {
      const entity = await fetcher<Entity & { claims?: Claim[] }>(url);
      return entity.claims ?? [];
    }
  );
}

// Graph
export function useGraph(seeds?: string[], depth: number = 2) {
  const params = new URLSearchParams();
  if (seeds && seeds.length > 0) {
    params.set("seeds", JSON.stringify(seeds));
    params.set("depth", String(depth));
  }
  const qs = params.toString();
  return useSWR<GraphData>(
    `${API_BASE}/api/graph${qs ? `?${qs}` : ""}`,
    fetcher
  );
}

// Timeline
export function useTimeline(params?: {
  entities?: string[];
  from?: string;
  to?: string;
}) {
  const searchParams = new URLSearchParams();
  if (params?.entities?.length)
    searchParams.set("entities", JSON.stringify(params.entities));
  if (params?.from) searchParams.set("from", params.from);
  if (params?.to) searchParams.set("to", params.to);
  const qs = searchParams.toString();
  return useSWR<TimelineData>(
    `${API_BASE}/api/timeline${qs ? `?${qs}` : ""}`,
    fetcher
  );
}

// Map
export function useMap(params?: {
  bounds?: string;
  from?: string;
  to?: string;
}) {
  const searchParams = new URLSearchParams();
  if (params?.bounds) searchParams.set("bounds", params.bounds);
  if (params?.from) searchParams.set("from", params.from);
  if (params?.to) searchParams.set("to", params.to);
  const qs = searchParams.toString();
  return useSWR<MapData>(
    `${API_BASE}/api/map${qs ? `?${qs}` : ""}`,
    fetcher
  );
}

// Events
export function useEvent(id: string) {
  return useSWR<EventItem>(`${API_BASE}/api/events/${id}`, fetcher);
}

// Communities
export function useCommunities() {
  return useSWR<Community[]>(`${API_BASE}/api/communities`, fetcher);
}

export function useCommunity(id: number) {
  return useSWR<Community>(`${API_BASE}/api/communities/${id}`, fetcher);
}

// Insights
export function useInsights(params?: { type?: string; limit?: number }) {
  const searchParams = new URLSearchParams();
  if (params?.type) searchParams.set("type", params.type);
  if (params?.limit) searchParams.set("limit", String(params.limit));
  const qs = searchParams.toString();
  return useSWR<Insight[]>(
    `${API_BASE}/api/insights${qs ? `?${qs}` : ""}`,
    fetcher
  );
}

export function useInsight(id: string) {
  return useSWR<Insight>(`${API_BASE}/api/insights/${id}`, fetcher);
}

// Documents
export function useDocument(id: string) {
  return useSWR<Document>(`${API_BASE}/api/doc/${id}`, fetcher);
}

export function useDocumentPage(id: string, page: number) {
  return useSWR<{ text: string; entities: Entity[] }>(
    `${API_BASE}/api/doc/${id}/page/${page}`,
    fetcher
  );
}

export function getDocumentPdfUrl(id: string): string {
  return `${API_BASE}/api/doc/${id}/pdf`;
}

export function getDocumentDownloadUrl(id: string): string {
  return `${API_BASE}/api/doc/${id}/download`;
}

// Search
export async function searchLiteral(
  q: string,
  filters?: Record<string, unknown>
): Promise<SearchResult[]> {
  const res = await fetch(`${API_BASE}/api/search`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ q, mode: "literal", filters }),
  });
  if (!res.ok) throw new Error(`Search failed: ${res.status}`);
  const data = await res.json();
  const chunks = data.chunks || data;
  return (Array.isArray(chunks) ? chunks : []).map(
    (c: Record<string, unknown>, i: number): SearchResult => ({
      chunk_id: Number(c.id ?? c.chunk_id ?? i),
      document_id: String(c.document_id ?? ""),
      page: Number(c.page ?? 0),
      text: String(c.text ?? ""),
      score: Number(c.score ?? 1.0),
      entities: (c.entities ?? []) as string[],
      highlight: c.highlight as string | undefined,
    })
  );
}

export async function searchSemantic(
  q: string,
  filters?: Record<string, unknown>
): Promise<SearchResult[]> {
  const res = await fetch(`${API_BASE}/api/search`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ q, mode: "semantic", filters }),
  });
  if (!res.ok) throw new Error(`Search failed: ${res.status}`);
  return res.json();
}

// Ask (SSE streaming)
export function askStream(
  question: string,
  onToken: (token: string) => void,
  onDone: () => void,
  onError: (err: Error) => void
): () => void {
  const controller = new AbortController();

  fetch(`${API_BASE}/api/ask`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ question }),
    signal: controller.signal,
  })
    .then(async (res) => {
      if (!res.ok) {
        onError(new Error(`Ask failed: ${res.status}`));
        return;
      }
      const reader = res.body?.getReader();
      if (!reader) {
        onError(new Error("No response body"));
        return;
      }
      const decoder = new TextDecoder();
      let buffer = "";
      let currentEvent = "";
      while (true) {
        const { done, value } = await reader.read();
        if (done) break;
        buffer += decoder.decode(value, { stream: true });
        const lines = buffer.split("\n");
        buffer = lines.pop() || "";
        for (const line of lines) {
          if (line.startsWith("event: ")) {
            currentEvent = line.slice(7).trim();
            continue;
          }
          if (line.startsWith("data: ")) {
            const data = line.slice(6);
            if (data === "[DONE]") {
              onDone();
              return;
            }
            try {
              const parsed = JSON.parse(data);
              if (currentEvent === "answer" && parsed.text) {
                onToken(parsed.text);
              } else if (currentEvent === "round" && parsed.tool) {
                onToken(`\n_Using tool: ${parsed.tool}_\n`);
              } else if (currentEvent === "done") {
                onDone();
                return;
              } else if (parsed.token) {
                onToken(parsed.token);
              }
            } catch {
              onToken(data);
            }
            currentEvent = "";
          }
        }
      }
      onDone();
    })
    .catch((err) => {
      if (err.name !== "AbortError") onError(err);
    });

  return () => controller.abort();
}

// Hypothesize (SSE streaming)
export function hypothesizeStream(
  entityIds: string[],
  onHypothesis: (h: Hypothesis) => void,
  onDone: () => void,
  onError: (err: Error) => void
): () => void {
  const controller = new AbortController();

  fetch(`${API_BASE}/api/hypothesize`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ entity_ids: entityIds }),
    signal: controller.signal,
  })
    .then(async (res) => {
      if (!res.ok) {
        onError(new Error(`Hypothesize failed: ${res.status}`));
        return;
      }
      const reader = res.body?.getReader();
      if (!reader) {
        onError(new Error("No response body"));
        return;
      }
      const decoder = new TextDecoder();
      let buffer = "";
      while (true) {
        const { done, value } = await reader.read();
        if (done) break;
        buffer += decoder.decode(value, { stream: true });
        const lines = buffer.split("\n");
        buffer = lines.pop() || "";
        for (const line of lines) {
          if (line.startsWith("data: ")) {
            const data = line.slice(6);
            if (data === "[DONE]") {
              onDone();
              return;
            }
            try {
              const parsed = JSON.parse(data);
              if (parsed.hypothesis) onHypothesis(parsed.hypothesis);
              if (parsed.hypotheses) {
                for (const h of parsed.hypotheses) onHypothesis(h);
              }
            } catch {
              // skip malformed
            }
          }
        }
      }
      onDone();
    })
    .catch((err) => {
      if (err.name !== "AbortError") onError(err);
    });

  return () => controller.abort();
}

// Review request
export async function submitReviewRequest(data: {
  entity_id: string;
  email: string;
  reason: string;
}): Promise<ReviewRequest> {
  const res = await fetch(`${API_BASE}/api/review-request`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(data),
  });
  if (!res.ok) throw new Error(`Review request failed: ${res.status}`);
  return res.json();
}

// Type export for ReviewRequest
import type { ReviewRequest } from "./types";
