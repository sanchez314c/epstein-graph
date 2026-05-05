// TypeScript interfaces mirroring backend pydantic models

export interface Entity {
  id: string;
  canonical_name: string;
  aliases: string[];
  type: EntityType;
  slug: string;
  metadata: EntityMetadata;
  derivation: string;
  status: EntityStatus;
  named_in_docs: boolean;
  accused: boolean;
  convicted: boolean;
  created_at: string;
  updated_at: string;
  [key: string]: unknown;
}

export type EntityType =
  | "person"
  | "organization"
  | "place"
  | "aircraft"
  | "shell_company"
  | "event"
  | "document";

export type EntityStatus =
  | "published"
  | "under_review"
  | "redacted_victim"
  | "takedown_requested";

export type RoleClassification =
  | "enabler"
  | "facilitator"
  | "victim"
  | "associate"
  | "investigator"
  | "public_figure"
  | "shell_owner"
  | "attorney"
  | "staff"
  | "unknown";

export interface CentralityScores {
  pagerank?: number;
  betweenness?: number;
  eigenvector?: number;
}

export interface EntityMetadata {
  birth?: string;
  death?: string;
  nationality?: string;
  role_classifications?: RoleClassification[];
  centrality?: number | CentralityScores;
  named_in_docs?: boolean;
  accused?: boolean;
  convicted?: boolean;
  [key: string]: unknown;
}

export interface Edge {
  id: string;
  src: string;
  dst: string;
  edge_type: string;
  confidence: number;
  derivation: EdgeDerivation;
  event_date: string | null;
  metadata: Record<string, unknown> | null;
}

export type EdgeDerivation =
  | "direct_quote"
  | "co_occurrence_inferred"
  | "gnn_predicted"
  | "ai_hypothesis";

export interface Claim {
  id: string;
  subject: string;
  predicate: string;
  object_entity: string | null;
  object_text: string | null;
  confidence: number;
  event_date: string | null;
  source_doc_id: string;
  source_page: number | null;
  source_char_start: number | null;
  source_char_end: number | null;
  source_sha256: string | null;
  source_quote: string | null;
  edge_id: string | null;
}

export interface Document {
  id: string;
  title: string | null;
  path: string;
  source_category: string | null;
  doc_type: string | null;
  file_sha256: string;
  page_count: number | null;
  ocr_status: string;
  entry_date_filed: string | null;
  metadata: Record<string, unknown> | null;
  created_at: string;
}

export interface EventItem {
  id: string;
  event_date: string;
  event_type: string | null;
  title: string | null;
  description: string | null;
  location_entity_id: string | null;
  participants: string[];
  source_claims: string[];
}

export interface Insight {
  id: string;
  insight_type: InsightType;
  subject: string | null;
  scope: Record<string, unknown> | null;
  content: string;
  model: string;
  prompt_hash: string | null;
  confidence: number | null;
  evidence_refs: EvidenceRef[] | null;
  reviewed_by_human: boolean;
  generated_at: string;
}

export type InsightType =
  | "narrative"
  | "contradiction"
  | "gap"
  | "hypothesis"
  | "role"
  | "cluster_label"
  | "financial_flow";

export interface EvidenceRef {
  claim_id: string;
  quote: string;
}

export interface Contradiction {
  id: string;
  topic: string;
  claim_a_id: string;
  claim_b_id: string;
  nli_score: number;
  summary: string;
}

export interface Community {
  id: number;
  algorithm: string;
  label: string;
  members: string[];
  cohesion: number;
}

export interface ReviewRequest {
  id: string;
  entity_id: string;
  requester_email: string;
  reason: string;
  status: string;
  created_at: string;
  resolved_at: string | null;
}

export interface Stats {
  entity_count: number;
  edge_count: number;
  claim_count: number;
  document_count: number;
  event_count: number;
  insight_count: number;
}

export interface GraphData {
  nodes: GraphNode[];
  edges: GraphEdge[];
}

export interface GraphNode {
  id: string;
  label: string;
  type: EntityType;
  slug: string;
  confidence?: number;
}

export interface GraphEdge {
  id: string;
  source: string;
  target: string;
  edge_type: string;
  label: string;
  confidence: number;
  derivation: EdgeDerivation;
  [key: string]: unknown;
}

export interface TimelineData {
  events: TimelineEvent[];
}

export interface TimelineEvent {
  id: string;
  start: string;
  end?: string;
  content: string;
  group?: string;
  type?: string;
  className?: string;
}

export interface MapData {
  locations: MapLocation[];
}

export interface MapLocation {
  id: string;
  name: string;
  lat: number;
  lng: number;
  entity_id: string;
  event_count: number;
  events: { id: string; title: string; date: string }[];
}

export interface SearchResult {
  chunk_id: number;
  document_id: string;
  page: number;
  text: string;
  score: number;
  entities: string[];
  highlight?: string;
}

export interface Hypothesis {
  label: string;
  plausibility: "weak" | "medium" | "strong";
  evidence: EvidenceRef[];
  counter_evidence: EvidenceRef[];
  falsifiable_test: string;
}

export interface Filters {
  types: EntityType[];
  dateRange: [Date | null, Date | null];
  edgeTypes: string[];
  confidence: number;
}
