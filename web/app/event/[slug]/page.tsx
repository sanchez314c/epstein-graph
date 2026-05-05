"use client";

import { useParams } from "next/navigation";
import Link from "next/link";
import { Skeleton } from "@/components/ui/skeleton";
import { useEvent, useEntity } from "@/lib/api";
import { formatDate, entityTypePath, entityTypeName } from "@/lib/utils";

export default function EventPage() {
  const params = useParams();
  const id = params.slug as string;

  const { data: event, error, isLoading } = useEvent(id);

  if (isLoading) {
    return (
      <div className="mx-auto max-w-5xl px-4 py-8">
        <Skeleton className="mb-6 h-12 w-64" />
        <Skeleton className="h-64 rounded-lg" />
      </div>
    );
  }

  if (error || !event) {
    return (
      <div className="mx-auto max-w-5xl px-4 py-8 text-center">
        <h1 className="text-2xl font-bold text-foreground">Event not found</h1>
      </div>
    );
  }

  return (
    <div className="mx-auto max-w-5xl px-4 py-8">
      {/* Header */}
      <div className="mb-8">
        <div className="flex items-center gap-2 text-xs text-muted-foreground">
          {event.event_type && (
            <span className="rounded bg-amber-600/20 border border-amber-500/30 px-2 py-0.5 text-amber-400">
              {event.event_type}
            </span>
          )}
          <span className="font-mono text-teal-400">
            {formatDate(event.event_date)}
          </span>
        </div>
        <h1 className="mt-3 text-3xl font-bold text-foreground">
          {event.title || "Untitled Event"}
        </h1>
      </div>

      {/* Description */}
      {event.description && (
        <div className="mb-8 rounded-lg border border-white/[0.06] bg-white/[0.03] backdrop-blur-xl p-6">
          <p className="text-sm text-foreground leading-relaxed">
            {event.description}
          </p>
        </div>
      )}

      <div className="grid grid-cols-1 gap-8 lg:grid-cols-2">
        {/* Participants */}
        <div>
          <h2 className="mb-3 text-sm font-medium uppercase tracking-wide text-muted-foreground">
            Participants ({event.participants.length})
          </h2>
          {event.participants.length > 0 ? (
            <div className="space-y-2">
              {event.participants.map((participantId) => (
                <ParticipantRow key={participantId} entityId={participantId} />
              ))}
            </div>
          ) : (
            <p className="text-sm text-muted-foreground">No participants listed.</p>
          )}
        </div>

        {/* Source Triangulation */}
        <div>
          <h2 className="mb-3 text-sm font-medium uppercase tracking-wide text-muted-foreground">
            Source Claims ({event.source_claims.length})
          </h2>
          {event.source_claims.length > 0 ? (
            <div className="space-y-2">
              {event.source_claims.map((claimId) => (
                <div
                  key={claimId}
                  className="rounded border border-white/[0.06] bg-white/[0.03] p-3"
                >
                  <span className="text-xs font-mono text-muted-foreground">
                    Claim: {claimId.slice(0, 8)}...
                  </span>
                </div>
              ))}
            </div>
          ) : (
            <p className="text-sm text-muted-foreground">No source claims.</p>
          )}
        </div>
      </div>
    </div>
  );
}

function ParticipantRow({ entityId }: { entityId: string }) {
  const { data: entity } = useEntity(entityId);

  if (!entity) {
    return (
      <div className="rounded border border-white/[0.06] bg-white/[0.03] p-3">
        <span className="text-xs text-muted-foreground">Loading...</span>
      </div>
    );
  }

  return (
    <Link
      href={`${entityTypePath(entity.type)}/${entity.slug}`}
      className="block rounded border border-white/[0.06] bg-white/[0.03] p-3 transition-all duration-300 hover:border-teal-400/20 hover:bg-white/[0.05] hover:shadow-[0_0_15px_rgba(45,212,191,0.06)]"
    >
      <div className="text-sm font-medium text-foreground">
        {entity.canonical_name}
      </div>
      <div className="mt-0.5 text-xs text-muted-foreground">
        {entityTypeName(entity.type)}
      </div>
    </Link>
  );
}
