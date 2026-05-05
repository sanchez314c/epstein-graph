"use client";

import { useState, useCallback } from "react";
import Link from "next/link";
import { X, ExternalLink, ChevronDown, ChevronRight } from "lucide-react";
import { cn, entityTypeName, entityTypePath, formatNumber } from "@/lib/utils";
import { useEntity, useEntityEdges, useEntityTimeline, useEntityDocuments } from "@/lib/api";
import AILabel from "./AILabel";
import type { Entity } from "@/lib/types";

interface EntitySlideOverProps {
  entityId: string | null;
  onClose: () => void;
}

export default function EntitySlideOver({ entityId, onClose }: EntitySlideOverProps) {
  const [activeTab, setActiveTab] = useState<"overview" | "connections" | "timeline" | "docs">(
    "overview"
  );

  const { data: entity, error, isLoading } = useEntity(entityId || "");
  const { data: edgesData } = useEntityEdges(entityId || "", 1);
  const { data: events } = useEntityTimeline(entityId || "");
  const { data: documents } = useEntityDocuments(entityId || "");

  if (!entityId) return null;

  const tabs = [
    { key: "overview", label: "Overview" },
    { key: "connections", label: `Connections (${edgesData?.edges?.length ?? 0})` },
    { key: "timeline", label: `Timeline (${events?.length ?? 0})` },
    { key: "docs", label: `Docs (${documents?.length ?? 0})` },
  ] as const;

  return (
    <div className="fixed inset-y-0 right-0 z-50 w-96 border-l border-white/[0.06] bg-background/80 backdrop-blur-2xl shadow-[−20px_0_60px_rgba(0,0,0,0.5)]">
      <div className="flex h-full flex-col">
        {/* Header */}
        <div className="flex items-center justify-between border-b border-white/[0.06] px-4 py-3">
          <h2 className="text-sm font-semibold text-foreground">
            {entity ? entity.canonical_name : "Loading..."}
          </h2>
          <button
            onClick={onClose}
            className="rounded p-1 text-muted-foreground hover:text-foreground"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        {/* Tabs */}
        <div className="flex border-b border-white/[0.06]">
          {tabs.map((tab) => (
            <button
              key={tab.key}
              onClick={() => setActiveTab(tab.key)}
              className={cn(
                "flex-1 px-2 py-2 text-xs font-medium transition-colors",
                activeTab === tab.key
                  ? "border-b-2 border-teal-400 text-teal-400"
                  : "text-muted-foreground hover:text-foreground"
              )}
            >
              {tab.label}
            </button>
          ))}
        </div>

        {/* Content */}
        <div className="flex-1 overflow-y-auto p-4">
          {isLoading && (
            <div className="space-y-3">
              {[1, 2, 3].map((i) => (
                <div key={i} className="h-4 animate-pulse rounded bg-muted" />
              ))}
            </div>
          )}

          {error && (
            <p className="text-sm text-red-400">Failed to load entity.</p>
          )}

          {entity && activeTab === "overview" && (
            <OverviewTab entity={entity} />
          )}
          {entity && edgesData && activeTab === "connections" && (
            <ConnectionsTab entityId={entity.id} edges={edgesData.edges} entities={edgesData.entities} />
          )}
          {entity && events && activeTab === "timeline" && (
            <TimelineTab events={events} />
          )}
          {entity && documents && activeTab === "docs" && (
            <DocsTab documents={documents} />
          )}
        </div>

        {/* Footer */}
        {entity && (
          <div className="border-t border-white/[0.06] px-4 py-3">
            <Link
              href={`${entityTypePath(entity.type)}/${entity.slug}`}
              className="flex items-center justify-center gap-1 rounded bg-teal-400/10 px-3 py-2 text-sm font-medium text-teal-400 transition-colors hover:bg-teal-400/20"
            >
              Full Profile <ExternalLink className="h-3 w-3" />
            </Link>
          </div>
        )}
      </div>
    </div>
  );
}

function OverviewTab({ entity }: { entity: Entity }) {
  return (
    <div className="space-y-4">
      <div>
        <span className="text-xs font-medium uppercase tracking-wide text-muted-foreground">
          Type
        </span>
        <p className="mt-1 text-sm text-foreground">{entityTypeName(entity.type)}</p>
      </div>

      {entity.aliases.length > 0 && (
        <div>
          <span className="text-xs font-medium uppercase tracking-wide text-muted-foreground">
            Aliases
          </span>
          <p className="mt-1 text-sm text-foreground">{entity.aliases.join(", ")}</p>
        </div>
      )}

      {entity.metadata?.birth && (
        <div>
          <span className="text-xs font-medium uppercase tracking-wide text-muted-foreground">
            Born
          </span>
          <p className="mt-1 text-sm text-foreground">{entity.metadata.birth}</p>
        </div>
      )}

      {entity.metadata?.nationality && (
        <div>
          <span className="text-xs font-medium uppercase tracking-wide text-muted-foreground">
            Nationality
          </span>
          <p className="mt-1 text-sm text-foreground">
            {entity.metadata.nationality}
          </p>
        </div>
      )}

      {entity.metadata?.role_classifications && (
        <div>
          <span className="text-xs font-medium uppercase tracking-wide text-muted-foreground">
            Roles
          </span>
          <div className="mt-1 flex flex-wrap gap-1">
            {entity.metadata.role_classifications.map((role) => (
              <span
                key={role}
                className="rounded bg-muted px-2 py-0.5 text-xs text-muted-foreground"
              >
                {role}
              </span>
            ))}
          </div>
        </div>
      )}

      {entity.metadata?.named_in_docs && (
        <div className="rounded border border-white/[0.06] bg-white/[0.03] p-3">
          <div className="flex items-center gap-2 text-xs">
            {entity.metadata.accused && (
              <span className="rounded bg-orange-600/20 border border-orange-500/30 px-2 py-0.5 text-orange-400">
                Accused
              </span>
            )}
            {entity.metadata.convicted && (
              <span className="rounded bg-red-600/20 border border-red-500/30 px-2 py-0.5 text-red-400">
                Convicted
              </span>
            )}
            {!entity.metadata.accused && !entity.metadata.convicted && (
              <span className="rounded bg-neutral-600/20 border border-neutral-500/30 px-2 py-0.5 text-neutral-400">
                Named in documents
              </span>
            )}
          </div>
        </div>
      )}
    </div>
  );
}

function ConnectionsTab({
  entityId,
  edges,
  entities,
}: {
  entityId: string;
  edges: { id: string; src: string; dst: string; edge_type: string; confidence: number; derivation: string }[];
  entities: Entity[];
}) {
  const entityMap = new Map(entities.map((e) => [e.id, e]));

  return (
    <div className="space-y-2">
      {edges.map((edge) => {
        const otherId = edge.src === entityId ? edge.dst : edge.src;
        const other = entityMap.get(otherId);
        if (!other) return null;

        return (
          <Link
            key={edge.id}
            href={`${entityTypePath(other.type)}/${other.slug}`}
            className="block rounded border border-white/[0.06] bg-white/[0.03] p-3 transition-colors hover:border-teal-500/30"
          >
            <div className="flex items-center justify-between">
              <span className="text-sm font-medium text-foreground">
                {other.canonical_name}
              </span>
              <span className="text-xs text-muted-foreground">
                {Math.round(edge.confidence * 100)}%
              </span>
            </div>
            <div className="mt-1 flex items-center gap-2 text-xs text-muted-foreground">
              <span>{edge.edge_type.replace(/_/g, " ")}</span>
              <span className="rounded bg-muted px-1.5 py-0.5 text-[10px]">
                {edge.derivation.replace(/_/g, " ")}
              </span>
            </div>
          </Link>
        );
      })}
      {edges.length === 0 && (
        <p className="text-sm text-muted-foreground">No connections found.</p>
      )}
    </div>
  );
}

function TimelineTab({ events }: { events: { id: string; event_date: string; title: string | null; event_type: string | null }[] }) {
  return (
    <div className="space-y-2">
      {events.map((event) => (
        <Link
          key={event.id}
          href={`/event/${event.id}`}
          className="block rounded border border-white/[0.06] bg-white/[0.03] p-3 transition-colors hover:border-teal-500/30"
        >
          <div className="text-xs text-teal-400 font-mono">{event.event_date}</div>
          <div className="mt-1 text-sm text-foreground">
            {event.title || event.event_type || "Untitled event"}
          </div>
        </Link>
      ))}
      {events.length === 0 && (
        <p className="text-sm text-muted-foreground">No timeline events.</p>
      )}
    </div>
  );
}

function DocsTab({ documents }: { documents: { id: string; title: string | null; doc_type: string | null; created_at: string }[] }) {
  return (
    <div className="space-y-2">
      {documents.map((doc) => (
        <Link
          key={doc.id}
          href={`/doc/${doc.id}`}
          className="block rounded border border-white/[0.06] bg-white/[0.03] p-3 transition-colors hover:border-teal-500/30"
        >
          <div className="text-sm text-foreground">
            {doc.title || "Untitled document"}
          </div>
          <div className="mt-1 text-xs text-muted-foreground">
            {doc.doc_type}
          </div>
        </Link>
      ))}
      {documents.length === 0 && (
        <p className="text-sm text-muted-foreground">No documents.</p>
      )}
    </div>
  );
}
