"use client";

import { useParams } from "next/navigation";
import Link from "next/link";
import dynamic from "next/dynamic";
import { Skeleton } from "@/components/ui/skeleton";
import { useEntityBySlug, useEntityTimeline, useEntityEdges } from "@/lib/api";
import { entityTypeName, formatDate, entityTypePath, cn } from "@/lib/utils";
import type { MapData } from "@/lib/types";

const MapCanvas = dynamic(() => import("@/components/MapCanvas"), { ssr: false });

export default function PlacePage() {
  const params = useParams();
  const slug = params.slug as string;

  const { data: entity, error, isLoading } = useEntityBySlug(slug);
  const { data: events } = useEntityTimeline(entity?.id || "");
  const { data: edgesData } = useEntityEdges(entity?.id || "", 1);

  if (isLoading) {
    return (
      <div className="mx-auto max-w-5xl px-4 py-8">
        <Skeleton className="mb-6 h-12 w-64" />
        <Skeleton className="h-96 rounded-lg" />
      </div>
    );
  }

  if (error || !entity) {
    return (
      <div className="mx-auto max-w-5xl px-4 py-8 text-center">
        <h1 className="text-2xl font-bold text-foreground">Place not found</h1>
        <p className="mt-2 text-sm text-muted-foreground">
          No place found with slug &ldquo;{slug}&rdquo;
        </p>
      </div>
    );
  }

  // Build map data from entity
  const mapData: MapData | null =
    entity.metadata?.lat && entity.metadata?.lng
      ? {
          locations: [
            {
              id: entity.id,
              name: entity.canonical_name,
              lat: entity.metadata.lat as number,
              lng: entity.metadata.lng as number,
              entity_id: entity.id,
              event_count: events?.length ?? 0,
              events: (events || []).map((e) => ({
                id: e.id,
                title: e.title || e.event_type || "Event",
                date: e.event_date,
              })),
            },
          ],
        }
      : null;

  return (
    <div className="mx-auto max-w-5xl px-4 py-8">
      <div className="mb-6">
        <span className="rounded bg-orange-600/20 border border-orange-500/30 px-2 py-0.5 text-xs font-medium text-orange-400">
          Place
        </span>
        <h1 className="mt-3 text-3xl font-bold text-foreground">
          {entity.canonical_name}
        </h1>
        {entity.aliases.length > 0 && (
          <p className="mt-1 text-sm text-muted-foreground">
            Also known as: {entity.aliases.join(", ")}
          </p>
        )}
      </div>

      {/* Embedded Map */}
      {mapData && (
        <div className="mb-8 h-64 rounded-lg border border-white/[0.06] overflow-hidden">
          <MapCanvas data={mapData} />
        </div>
      )}

      <div className="grid grid-cols-1 gap-8 lg:grid-cols-2">
        {/* Events at this place */}
        <div>
          <h2 className="mb-3 text-sm font-medium uppercase tracking-wide text-muted-foreground">
            Events ({events?.length ?? 0})
          </h2>
          {events && events.length > 0 ? (
            <div className="space-y-2">
              {events.map((event) => (
                <Link
                  key={event.id}
                  href={`/event/${event.id}`}
                  className="block rounded border border-white/[0.06] bg-white/[0.03] p-3 transition-all duration-300 hover:border-teal-400/20 hover:bg-white/[0.05] hover:shadow-[0_0_15px_rgba(45,212,191,0.06)]"
                >
                  <div className="text-xs font-mono text-teal-400">
                    {formatDate(event.event_date)}
                  </div>
                  <div className="mt-0.5 text-sm text-foreground">
                    {event.title || event.event_type}
                  </div>
                </Link>
              ))}
            </div>
          ) : (
            <p className="text-sm text-muted-foreground">No events at this location.</p>
          )}
        </div>

        {/* Connected entities */}
        <div>
          <h2 className="mb-3 text-sm font-medium uppercase tracking-wide text-muted-foreground">
            Connected ({edgesData?.edges.length ?? 0})
          </h2>
          {edgesData && edgesData.edges.length > 0 ? (
            <div className="space-y-2">
              {edgesData.entities
                .filter((e) => e.id !== entity.id)
                .map((connected) => (
                  <Link
                    key={connected.id}
                    href={`${entityTypePath(connected.type)}/${connected.slug}`}
                    className="block rounded border border-white/[0.06] bg-white/[0.03] p-3 transition-all duration-300 hover:border-teal-400/20 hover:bg-white/[0.05] hover:shadow-[0_0_15px_rgba(45,212,191,0.06)]"
                  >
                    <div className="text-sm font-medium text-foreground">
                      {connected.canonical_name}
                    </div>
                    <div className="mt-0.5 text-xs text-muted-foreground">
                      {entityTypeName(connected.type)}
                    </div>
                  </Link>
                ))}
            </div>
          ) : (
            <p className="text-sm text-muted-foreground">No connections.</p>
          )}
        </div>
      </div>
    </div>
  );
}
