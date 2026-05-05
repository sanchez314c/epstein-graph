from __future__ import annotations

import uuid
from datetime import date, datetime
from typing import Any

from pydantic import BaseModel, EmailStr, Field


# ── Entity ──────────────────────────────────────────────────────────────────

class EntityBrief(BaseModel):
    """Minimal entity for list views."""
    id: uuid.UUID
    canonical_name: str
    aliases: list[str] = Field(default_factory=list)
    type: str
    slug: str
    status: str = "published"
    named_in_docs: bool = True
    accused: bool = False
    convicted: bool = False


class Entity(EntityBrief):
    """Full entity with metadata."""
    metadata: dict[str, Any] = Field(default_factory=dict)
    derivation: str = "manual"
    created_at: datetime | None = None
    updated_at: datetime | None = None


class EntityProfile(Entity):
    """Entity with related data for profile page."""
    claims: list[Claim] = Field(default_factory=list)
    edges: list[EdgeBrief] = Field(default_factory=list)


# ── Edge ────────────────────────────────────────────────────────────────────

class EdgeBrief(BaseModel):
    id: uuid.UUID
    src: uuid.UUID
    dst: uuid.UUID
    edge_type: str
    confidence: float
    derivation: str
    event_date: date | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)


class EdgeWithNames(EdgeBrief):
    src_name: str
    dst_name: str


class EdgeResult(BaseModel):
    edges: list[EdgeWithNames]
    entities: list[EntityBrief]


# ── Claim ───────────────────────────────────────────────────────────────────

class Claim(BaseModel):
    id: uuid.UUID
    subject: uuid.UUID | None = None
    predicate: str
    object_entity: uuid.UUID | None = None
    object_text: str | None = None
    confidence: float = 0.5
    event_date: date | None = None
    source_doc_id: uuid.UUID | None = None
    source_page: int | None = None
    source_char_start: int | None = None
    source_char_end: int | None = None
    source_sha256: str | None = None
    source_quote: str | None = None
    edge_id: uuid.UUID | None = None
    created_at: datetime | None = None


# ── Document ────────────────────────────────────────────────────────────────

class Document(BaseModel):
    id: uuid.UUID
    title: str | None = None
    path: str
    source_category: str | None = None
    doc_type: str | None = None
    file_sha256: str
    page_count: int | None = None
    ocr_status: str = "pending"
    entry_date_filed: date | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime | None = None


class DocumentPage(BaseModel):
    document_id: uuid.UUID
    page: int
    text: str
    entities: list[EntityBrief] = Field(default_factory=list)


# ── Chunk ───────────────────────────────────────────────────────────────────

class Chunk(BaseModel):
    id: int
    document_id: uuid.UUID | None = None
    page: int | None = None
    char_start: int | None = None
    char_end: int | None = None
    text: str
    entities: list[uuid.UUID] = Field(default_factory=list)
    qdrant_id: int | None = None


# ── Event ───────────────────────────────────────────────────────────────────

class EventBrief(BaseModel):
    id: uuid.UUID
    event_date: date
    event_type: str | None = None
    title: str | None = None


class Event(EventBrief):
    description: str | None = None
    location_entity_id: uuid.UUID | None = None
    participants: list[uuid.UUID] = Field(default_factory=list)
    source_claims: list[uuid.UUID] = Field(default_factory=list)
    created_at: datetime | None = None


# ── Insight ─────────────────────────────────────────────────────────────────

class InsightBrief(BaseModel):
    id: uuid.UUID
    insight_type: str
    subject: uuid.UUID | None = None
    model: str
    confidence: float | None = None
    reviewed_by_human: bool = False
    generated_at: datetime | None = None


class Insight(InsightBrief):
    scope: dict[str, Any] = Field(default_factory=dict)
    content: str
    prompt_hash: str = ""
    evidence_refs: list[Any] = Field(default_factory=list)


# ── Contradiction ───────────────────────────────────────────────────────────

class Contradiction(BaseModel):
    id: uuid.UUID
    topic: uuid.UUID | None = None
    claim_a_id: uuid.UUID | None = None
    claim_b_id: uuid.UUID | None = None
    nli_score: float | None = None
    summary: str | None = None


# ── Community ───────────────────────────────────────────────────────────────

class Community(BaseModel):
    id: int
    algorithm: str = "louvain"
    label: str | None = None
    description: str | None = None
    members: list[uuid.UUID] = Field(default_factory=list)
    cohesion: float | None = None


class CommunityDetail(Community):
    member_entities: list[EntityBrief] = Field(default_factory=list)


# ── Graph (Cytoscape format) ────────────────────────────────────────────────

class GraphNode(BaseModel):
    id: str
    label: str
    type: str
    slug: str = ""
    status: str = "published"


class GraphEdge(BaseModel):
    id: str
    source: str
    target: str
    edge_type: str
    label: str = ""
    confidence: float
    derivation: str
    event_date: date | None = None


class GraphData(BaseModel):
    nodes: list[GraphNode]
    edges: list[GraphEdge]


# ── Search ──────────────────────────────────────────────────────────────────

class SearchRequest(BaseModel):
    q: str
    mode: str = "literal"  # literal | semantic
    filters: dict[str, Any] = Field(default_factory=dict)


class SearchResult(BaseModel):
    chunks: list[Chunk]
    total: int
    mode: str


# ── Ask ─────────────────────────────────────────────────────────────────────

class AskRequest(BaseModel):
    question: str


# ── Hypothesize ─────────────────────────────────────────────────────────────

class HypothesizeRequest(BaseModel):
    entity_ids: list[uuid.UUID]


class Evidence(BaseModel):
    claim_id: str
    quote: str


class Hypothesis(BaseModel):
    label: str
    plausibility: str
    evidence: list[Evidence] = Field(default_factory=list)
    counter_evidence: list[Evidence] = Field(default_factory=list)
    falsifiable_test: str = ""


class HypothesizeResponse(BaseModel):
    hypotheses: list[Hypothesis]


# ── Review Request ──────────────────────────────────────────────────────────

class ReviewRequestCreate(BaseModel):
    entity_id: uuid.UUID
    email: EmailStr
    reason: str


class ReviewRequestOut(BaseModel):
    id: uuid.UUID
    entity_id: uuid.UUID | None = None
    requester_email: str | None = None
    reason: str | None = None
    status: str = "pending"
    created_at: datetime | None = None


# ── Stats ───────────────────────────────────────────────────────────────────

class Stats(BaseModel):
    entity_count: int
    edge_count: int
    claim_count: int
    document_count: int
    event_count: int
    insight_count: int
    community_count: int
    entity_types: dict[str, int]


# ── Health ──────────────────────────────────────────────────────────────────

class HealthResponse(BaseModel):
    status: str
    db: str
    qdrant: str


# ── Timeline ────────────────────────────────────────────────────────────────

class TimelineEvent(BaseModel):
    id: uuid.UUID
    event_date: date
    event_type: str | None = None
    title: str | None = None
    description: str | None = None
    participants: list[uuid.UUID] = Field(default_factory=list)


class TimelineResponse(BaseModel):
    events: list[TimelineEvent]
    total: int


# ── Map ─────────────────────────────────────────────────────────────────────

class MapPoint(BaseModel):
    entity_id: uuid.UUID
    name: str
    type: str
    lat: float | None = None
    lng: float | None = None
    event_count: int = 0


class MapResponse(BaseModel):
    points: list[MapPoint]
