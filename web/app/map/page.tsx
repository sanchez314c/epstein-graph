"use client";

import { useState, useCallback } from "react";
import { useRouter } from "next/navigation";
import dynamic from "next/dynamic";
import FilterPanel from "@/components/FilterPanel";
import { useMap } from "@/lib/api";
import { useArchiveStore } from "@/lib/store";
import { SlidersHorizontal } from "lucide-react";

const MapCanvas = dynamic(() => import("@/components/MapCanvas"), {
  ssr: false,
  loading: () => (
    <div className="flex h-full items-center justify-center text-sm text-muted-foreground">
      Loading map...
    </div>
  ),
});

export default function MapPage() {
  const router = useRouter();
  const { filters } = useArchiveStore();
  const [showFilters, setShowFilters] = useState(true);

  const { data, isLoading } = useMap({
    from: filters.dateRange[0]?.toISOString().split("T")[0],
    to: filters.dateRange[1]?.toISOString().split("T")[0],
  });

  const handleLocationClick = useCallback(
    (locationId: string, entityId: string) => {
      router.push(`/place/${entityId}`);
    },
    [router]
  );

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
          className="absolute left-4 top-20 z-[1000] rounded-lg border border-white/[0.06] bg-white/[0.03] backdrop-blur-xl p-2 text-muted-foreground transition-all duration-200 hover:text-foreground hover:border-teal-400/20"
        >
          <SlidersHorizontal className="h-4 w-4" />
        </button>
      )}

      <div className="flex-1">
        <MapCanvas
          data={data ?? null}
          isLoading={isLoading}
          onLocationClick={handleLocationClick}
          className="h-full w-full"
        />
      </div>
    </div>
  );
}
