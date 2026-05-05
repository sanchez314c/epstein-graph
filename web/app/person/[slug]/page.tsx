"use client";

import { useParams } from "next/navigation";
import { useState } from "react";
import Link from "next/link";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { Skeleton } from "@/components/ui/skeleton";
import { useEntityBySlug, useEntityEdges, useEntityTimeline, useEntityDocuments, useEntityNarrative, useEntityClaims } from "@/lib/api";
import { cn, entityTypeName, formatDate, derivationBadgeColor, derivationLabel, entityTypePath } from "@/lib/utils";
import AILabel from "@/components/AILabel";
import CitationFootnote from "@/components/CitationFootnote";
import EntityCard from "@/components/EntityCard";

export default function PersonPage() {
  const params = useParams();
  const slug = params.slug as string;
  const [activeTab, setActiveTab] = useState("overview");

  const { data: entity, error, isLoading } = useEntityBySlug(slug);

  if (isLoading) {
    return (
      <div className="mx-auto max-w-5xl px-4 py-8">
        <Skeleton className="mb-6 h-12 w-64" />
        <Skeleton className="mb-8 h-6 w-48" />
        <Skeleton className="h-96 rounded-lg" />
      </div>
    );
  }

  if (error || !entity) {
    return (
      <div className="mx-auto max-w-5xl px-4 py-8 text-center">
        <h1 className="text-2xl font-bold text-foreground">Entity not found</h1>
        <p className="mt-2 text-sm text-muted-foreground">
          No entity found with slug &ldquo;{slug}&rdquo;
        </p>
      </div>
    );
  }

  return (
    <div className="mx-auto max-w-5xl px-4 py-8">
      {/* Header */}
      <div className="mb-8">
        <div className="flex items-center gap-3">
          <span className="rounded bg-teal-600/20 border border-teal-500/30 px-2 py-0.5 text-xs font-medium text-teal-400">
            {entityTypeName(entity.type)}
          </span>
          {entity.metadata?.role_classifications?.map((role) => (
            <span
              key={role}
              className="rounded bg-muted px-2 py-0.5 text-xs text-muted-foreground"
            >
              {role}
            </span>
          ))}
        </div>
        <h1 className="mt-3 text-3xl font-bold text-foreground">
          {entity.canonical_name}
        </h1>
        {entity.aliases.length > 0 && (
          <p className="mt-1 text-sm text-muted-foreground">
            Also known as: {entity.aliases.join(", ")}
          </p>
        )}

        {/* Status badges */}
        <div className="mt-3 flex gap-2">
          {entity.named_in_docs && (
            <span className="rounded bg-neutral-600/20 border border-neutral-500/30 px-2 py-0.5 text-xs text-neutral-400">
              Named in documents
            </span>
          )}
          {entity.accused && (
            <span className="rounded bg-orange-600/20 border border-orange-500/30 px-2 py-0.5 text-xs text-orange-400">
              Accused
            </span>
          )}
          {entity.convicted && (
            <span className="rounded bg-red-600/20 border border-red-500/30 px-2 py-0.5 text-xs text-red-400">
              Convicted
            </span>
          )}
        </div>
      </div>

      {/* Tabs */}
      <Tabs value={activeTab} onValueChange={setActiveTab}>
        <TabsList>
          <TabsTrigger value="overview">Overview</TabsTrigger>
          <TabsTrigger value="connections">Connections</TabsTrigger>
          <TabsTrigger value="timeline">Timeline</TabsTrigger>
          <TabsTrigger value="docs">Documents</TabsTrigger>
          <TabsTrigger value="narrative">Narrative</TabsTrigger>
        </TabsList>

        <TabsContent value="overview" className="mt-6">
          <OverviewTab entityId={entity.id} entity={entity} />
        </TabsContent>
        <TabsContent value="connections" className="mt-6">
          <ConnectionsTab entityId={entity.id} />
        </TabsContent>
        <TabsContent value="timeline" className="mt-6">
          <TimelineTab entityId={entity.id} />
        </TabsContent>
        <TabsContent value="docs" className="mt-6">
          <DocsTab entityId={entity.id} />
        </TabsContent>
        <TabsContent value="narrative" className="mt-6">
          <NarrativeTab entityId={entity.id} />
        </TabsContent>
      </Tabs>
    </div>
  );
}

function OverviewTab({ entityId, entity }: { entityId: string; entity: { id: string; metadata?: { birth?: string; death?: string; nationality?: string; role_classifications?: string[]; centrality?: number | { pagerank?: number; betweenness?: number; eigenvector?: number } } } }) {
  const { data: claims, isLoading } = useEntityClaims(entityId);
  const { data: edgesData } = useEntityEdges(entityId, 1);

  return (
    <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
      {/* Details */}
      <div className="space-y-4">
        {entity.metadata?.birth && (
          <div>
            <h3 className="text-xs font-medium uppercase tracking-wide text-muted-foreground">Born</h3>
            <p className="mt-1 text-sm text-foreground">{entity.metadata.birth}</p>
          </div>
        )}
        {entity.metadata?.death && (
          <div>
            <h3 className="text-xs font-medium uppercase tracking-wide text-muted-foreground">Died</h3>
            <p className="mt-1 text-sm text-foreground">{entity.metadata.death}</p>
          </div>
        )}
        {entity.metadata?.nationality && (
          <div>
            <h3 className="text-xs font-medium uppercase tracking-wide text-muted-foreground">Nationality</h3>
            <p className="mt-1 text-sm text-foreground">{entity.metadata.nationality}</p>
          </div>
        )}
        {entity.metadata?.centrality != null && (
          <div>
            <h3 className="text-xs font-medium uppercase tracking-wide text-muted-foreground">Network Centrality</h3>
            <div className="mt-1 space-y-0.5 text-sm font-mono text-teal-400">
              {typeof entity.metadata.centrality === "object" && entity.metadata.centrality !== null ? (() => {
                const c = entity.metadata.centrality as import("@/lib/types").CentralityScores;
                return <>
                  {c.pagerank != null && <div>PageRank: {Number(c.pagerank).toFixed(6)}</div>}
                  {c.betweenness != null && <div>Betweenness: {Number(c.betweenness).toFixed(6)}</div>}
                  {c.eigenvector != null && <div>Eigenvector: {Number(c.eigenvector).toFixed(6)}</div>}
                </>;
              })() : (
                <div>{Number(entity.metadata.centrality).toFixed(4)}</div>
              )}
            </div>
          </div>
        )}
        <div>
          <h3 className="text-xs font-medium uppercase tracking-wide text-muted-foreground">Connections</h3>
          <p className="mt-1 text-sm text-foreground">{edgesData?.edges.length ?? 0} known connections</p>
        </div>
      </div>

      {/* Claims */}
      <div className="lg:col-span-2">
        <h3 className="mb-3 text-xs font-medium uppercase tracking-wide text-muted-foreground">
          Claims ({claims?.length ?? 0})
        </h3>
        {isLoading ? (
          <div className="space-y-2">
            {Array.from({ length: 3 }).map((_, i) => (
              <Skeleton key={i} className="h-16 rounded" />
            ))}
          </div>
        ) : claims && claims.length > 0 ? (
          <div className="space-y-2">
            {claims.slice(0, 20).map((claim) => (
              <div key={claim.id} className="rounded border border-white/[0.06] bg-white/[0.03] p-3">
                <div className="flex items-center gap-2 text-xs">
                  <span className="font-mono text-teal-400">{claim.predicate}</span>
                  {claim.event_date && (
                    <span className="text-muted-foreground">{formatDate(claim.event_date)}</span>
                  )}
                </div>
                {claim.source_quote && (
                  <p className="mt-1 text-sm font-serif italic text-muted-foreground leading-relaxed">
                    &ldquo;{claim.source_quote}&rdquo;
                  </p>
                )}
              </div>
            ))}
          </div>
        ) : (
          <p className="text-sm text-muted-foreground">No claims available.</p>
        )}
      </div>
    </div>
  );
}

function ConnectionsTab({ entityId }: { entityId: string }) {
  const { data, isLoading } = useEntityEdges(entityId, 1);

  if (isLoading) {
    return <div className="space-y-2">{Array.from({ length: 5 }).map((_, i) => <Skeleton key={i} className="h-16 rounded" />)}</div>;
  }

  if (!data || data.edges.length === 0) {
    return <p className="text-sm text-muted-foreground">No connections found.</p>;
  }

  const entityMap = new Map(data.entities.map((e) => [e.id, e]));

  return (
    <div className="space-y-2">
      {data.edges.map((edge) => {
        const otherId = edge.src === entityId ? edge.dst : edge.src;
        const other = entityMap.get(otherId);
        if (!other) return null;

        return (
          <div key={edge.id} className="rounded border border-white/[0.06] bg-white/[0.03] backdrop-blur-xl p-4">
            <div className="flex items-center justify-between">
              <Link
                href={`${entityTypePath(other.type)}/${other.slug}`}
                className="text-sm font-medium text-foreground hover:text-teal-400 transition-colors"
              >
                {other.canonical_name}
              </Link>
              <span className="text-xs font-mono text-muted-foreground">
                {Math.round(edge.confidence * 100)}%
              </span>
            </div>
            <div className="mt-1 flex items-center gap-2 text-xs text-muted-foreground">
              <span>{edge.edge_type.replace(/_/g, " ")}</span>
              <span className={cn("rounded px-1.5 py-0.5 text-[10px]", derivationBadgeColor(edge.derivation))}>
                {derivationLabel(edge.derivation)}
              </span>
            </div>
          </div>
        );
      })}
    </div>
  );
}

function TimelineTab({ entityId }: { entityId: string }) {
  const { data: events, isLoading } = useEntityTimeline(entityId);

  if (isLoading) {
    return <div className="space-y-2">{Array.from({ length: 5 }).map((_, i) => <Skeleton key={i} className="h-12 rounded" />)}</div>;
  }

  if (!events || events.length === 0) {
    return <p className="text-sm text-muted-foreground">No timeline events.</p>;
  }

  return (
    <div className="relative ml-4 border-l border-white/[0.08] pl-6">
      {events.map((event) => (
        <div key={event.id} className="relative mb-4">
          <div className="absolute -left-[29px] top-1 h-3 w-3 rounded-full border-2 border-teal-400 bg-background" />
          <Link href={`/event/${event.id}`} className="block">
            <div className="text-xs font-mono text-teal-400">{formatDate(event.event_date)}</div>
            <div className="mt-0.5 text-sm text-foreground">
              {event.title || event.event_type || "Untitled event"}
            </div>
            {event.description && (
              <p className="mt-1 text-xs text-muted-foreground line-clamp-2">
                {event.description}
              </p>
            )}
          </Link>
        </div>
      ))}
    </div>
  );
}

function DocsTab({ entityId }: { entityId: string }) {
  const { data: documents, isLoading } = useEntityDocuments(entityId);

  if (isLoading) {
    return <div className="space-y-2">{Array.from({ length: 3 }).map((_, i) => <Skeleton key={i} className="h-16 rounded" />)}</div>;
  }

  if (!documents || documents.length === 0) {
    return <p className="text-sm text-muted-foreground">No documents found.</p>;
  }

  return (
    <div className="space-y-2">
      {documents.map((doc) => (
        <Link
          key={doc.id}
          href={`/doc/${doc.id}`}
          className="block rounded border border-white/[0.06] bg-white/[0.03] backdrop-blur-xl p-4 transition-colors hover:border-teal-500/30"
        >
          <div className="text-sm font-medium text-foreground">{doc.title || "Untitled document"}</div>
          <div className="mt-1 flex items-center gap-3 text-xs text-muted-foreground">
            {doc.doc_type && <span>{doc.doc_type}</span>}
            {doc.source_category && <span>{doc.source_category}</span>}
            {doc.page_count && <span>{doc.page_count} pages</span>}
          </div>
        </Link>
      ))}
    </div>
  );
}

function NarrativeTab({ entityId }: { entityId: string }) {
  const { data: narrative, isLoading } = useEntityNarrative(entityId);

  if (isLoading) {
    return <Skeleton className="h-64 rounded-lg" />;
  }

  if (!narrative) {
    return <p className="text-sm text-muted-foreground">No narrative generated yet.</p>;
  }

  return (
    <div>
      <AILabel
        type="generated"
        confidence={narrative.confidence}
        model={narrative.model}
        evidence={narrative.evidence_refs}
        reviewed={narrative.reviewed_by_human}
        className="mb-4"
      />
      <div className="prose prose-invert prose-sm max-w-none">
        <div
          className="font-serif text-foreground leading-relaxed whitespace-pre-wrap"
          dangerouslySetInnerHTML={{
            __html: (narrative.content ?? "").replace(
              /\[\^(\d+)\]/g,
              '<sup class="text-teal-400">[$1]</sup>'
            ),
          }}
        />
      </div>
    </div>
  );
}
