"use client";

import { useState } from "react";
import { useTimeline } from "@/lib/api";
import { useArchiveStore } from "@/lib/store";
import { Skeleton } from "@/components/ui/skeleton";
import { SlidersHorizontal } from "lucide-react";
import FilterPanel from "@/components/FilterPanel";

export default function TimelinePage() {
  const { filters } = useArchiveStore();
  const [showFilters, setShowFilters] = useState(true);

  const { data, isLoading } = useTimeline({
    from: filters.dateRange[0]?.toISOString().split("T")[0],
    to: filters.dateRange[1]?.toISOString().split("T")[0],
  });

  const events = data?.events ?? [];

  const groupedByYear: Record<string, typeof events> = {};
  for (const ev of events) {
    const year = ev.start?.slice(0, 4) ?? "Unknown";
    if (!groupedByYear[year]) groupedByYear[year] = [];
    groupedByYear[year].push(ev);
  }
  const sortedYears = Object.keys(groupedByYear).sort();

  return (
    <div className="flex h-[calc(100vh-3.5rem)]">
      {showFilters && (
        <div className="w-64 shrink-0 overflow-y-auto border-r border-white/[0.06] bg-white/[0.02] backdrop-blur-xl p-4">
          <div className="mb-4 flex items-center justify-between">
            <h2 className="text-sm font-semibold text-foreground">Filters</h2>
            <button
              onClick={() => setShowFilters(false)}
              className="text-xs text-muted-foreground transition-colors hover:text-foreground"
            >
              Hide
            </button>
          </div>
          <FilterPanel showEdgeTypes={false} showDateRange showConfidence={false} />
        </div>
      )}

      {!showFilters && (
        <button
          onClick={() => setShowFilters(true)}
          className="absolute left-4 top-20 z-40 rounded-lg border border-white/[0.06] bg-white/[0.03] backdrop-blur-xl p-2 text-muted-foreground transition-all duration-200 hover:text-foreground hover:border-teal-400/20"
        >
          <SlidersHorizontal className="h-4 w-4" />
        </button>
      )}

      <div className="flex-1 overflow-y-auto p-6">
        {isLoading ? (
          <div className="space-y-3">
            {Array.from({ length: 8 }).map((_, i) => (
              <Skeleton key={i} className="h-12 rounded" />
            ))}
          </div>
        ) : events.length === 0 ? (
          <div className="flex h-full items-center justify-center">
            <p className="text-sm text-muted-foreground">No timeline events found.</p>
          </div>
        ) : (
          <div className="mx-auto max-w-4xl">
            <div className="mb-6 flex items-center justify-between">
              <h1 className="text-xl font-bold text-foreground">
                Timeline ({events.length} events)
              </h1>
              <span className="text-xs text-muted-foreground">
                {events[0]?.start} — {events[events.length - 1]?.start}
              </span>
            </div>

            {sortedYears.map((year) => (
              <div key={year} className="mb-8">
                <div className="sticky top-0 z-10 mb-3 bg-background/90 py-1">
                  <h2 className="text-lg font-semibold text-teal-400">{year}</h2>
                </div>
                <div className="relative ml-4 border-l border-white/[0.08] pl-6">
                  {groupedByYear[year].map((event) => (
                    <div key={event.id} className="relative mb-3">
                      <div className="absolute -left-[29px] top-1.5 h-2.5 w-2.5 rounded-full border-2 border-teal-400 bg-background" />
                      <div className="rounded border border-white/[0.06] bg-white/[0.03] backdrop-blur-xl p-3 transition-all duration-300 hover:border-teal-400/20 hover:bg-white/[0.05] hover:shadow-[0_0_15px_rgba(45,212,191,0.06)]">
                        <div className="flex items-center gap-3">
                          <span className="text-xs font-mono text-teal-400">
                            {event.start}
                          </span>
                          <span className="rounded bg-muted px-1.5 py-0.5 text-[10px] text-muted-foreground">
                            {event.group}
                          </span>
                        </div>
                        <div
                          className="mt-1 text-sm text-foreground"
                          dangerouslySetInnerHTML={{ __html: event.content }}
                        />
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
