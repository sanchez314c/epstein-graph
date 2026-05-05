"use client";

import { cn } from "@/lib/utils";
import { useArchiveStore } from "@/lib/store";
import type { EntityType } from "@/lib/types";

const ENTITY_TYPES: { value: EntityType; label: string; color: string }[] = [
  { value: "person", label: "People", color: "bg-teal-500" },
  { value: "organization", label: "Orgs", color: "bg-indigo-500" },
  { value: "place", label: "Places", color: "bg-orange-500" },
  { value: "aircraft", label: "Aircraft", color: "bg-pink-500" },
  { value: "shell_company", label: "Shell Co.", color: "bg-violet-500" },
  { value: "event", label: "Events", color: "bg-amber-500" },
];

const EDGE_TYPES = [
  "traveled_with",
  "owned_by",
  "communicated_with",
  "victim_of",
  "employed_by",
  "met_at",
  "paid_by",
  "recruited_by",
  "represented_by",
  "funded_by",
  "related_to",
  "attended_with",
];

const CONFIDENCE_LEVELS = [
  { value: 0, label: "All" },
  { value: 0.3, label: "30%+" },
  { value: 0.5, label: "50%+" },
  { value: 0.7, label: "70%+" },
  { value: 0.9, label: "90%+" },
];

interface FilterPanelProps {
  className?: string;
  showEdgeTypes?: boolean;
  showDateRange?: boolean;
  showConfidence?: boolean;
}

export default function FilterPanel({
  className,
  showEdgeTypes = true,
  showDateRange = true,
  showConfidence = true,
}: FilterPanelProps) {
  const { filters, setFilters, toggleEntityTypeFilter, resetFilters } =
    useArchiveStore();

  return (
    <div className={cn("space-y-4", className)}>
      {/* Entity Types */}
      <div>
        <h3 className="mb-2 text-xs font-medium uppercase tracking-wide text-muted-foreground">
          Entity Types
        </h3>
        <div className="flex flex-wrap gap-1.5">
          {ENTITY_TYPES.map((type) => (
            <button
              key={type.value}
              onClick={() => toggleEntityTypeFilter(type.value)}
              className={cn(
                "flex items-center gap-1.5 rounded border px-2.5 py-1 text-xs transition-colors",
                filters.types.includes(type.value)
                  ? "border-teal-500/30 bg-teal-400/10 text-teal-400"
                  : "border-white/[0.08] text-muted-foreground hover:text-foreground"
              )}
            >
              <span
                className={cn(
                  "h-2 w-2 rounded-full",
                  type.color,
                  !filters.types.includes(type.value) && "opacity-30"
                )}
              />
              {type.label}
            </button>
          ))}
        </div>
      </div>

      {/* Date Range */}
      {showDateRange && (
        <div>
          <h3 className="mb-2 text-xs font-medium uppercase tracking-wide text-muted-foreground">
            Date Range
          </h3>
          <div className="flex items-center gap-2">
            <input
              type="date"
              value={
                filters.dateRange[0]
                  ? filters.dateRange[0].toISOString().split("T")[0]
                  : ""
              }
              onChange={(e) =>
                setFilters({
                  dateRange: [
                    e.target.value ? new Date(e.target.value) : null,
                    filters.dateRange[1],
                  ],
                })
              }
              className="rounded border border-white/[0.06] bg-white/[0.02] px-2 py-1 text-xs text-foreground focus-glow"
            />
            <span className="text-xs text-muted-foreground">to</span>
            <input
              type="date"
              value={
                filters.dateRange[1]
                  ? filters.dateRange[1].toISOString().split("T")[0]
                  : ""
              }
              onChange={(e) =>
                setFilters({
                  dateRange: [
                    filters.dateRange[0],
                    e.target.value ? new Date(e.target.value) : null,
                  ],
                })
              }
              className="rounded border border-white/[0.06] bg-white/[0.02] px-2 py-1 text-xs text-foreground focus-glow"
            />
          </div>
        </div>
      )}

      {/* Edge Types */}
      {showEdgeTypes && (
        <div>
          <h3 className="mb-2 text-xs font-medium uppercase tracking-wide text-muted-foreground">
            Relationship Types
          </h3>
          <div className="flex flex-wrap gap-1">
            {EDGE_TYPES.map((type) => (
              <button
                key={type}
                onClick={() => {
                  const current = filters.edgeTypes;
                  setFilters({
                    edgeTypes: current.includes(type)
                      ? current.filter((t) => t !== type)
                      : [...current, type],
                  });
                }}
                className={cn(
                  "rounded border px-2 py-0.5 text-[10px] transition-colors",
                  filters.edgeTypes.includes(type)
                    ? "border-teal-500/30 bg-teal-400/10 text-teal-400"
                    : "border-white/[0.08] text-muted-foreground hover:text-foreground"
                )}
              >
                {type.replace(/_/g, " ")}
              </button>
            ))}
          </div>
        </div>
      )}

      {/* Confidence */}
      {showConfidence && (
        <div>
          <h3 className="mb-2 text-xs font-medium uppercase tracking-wide text-muted-foreground">
            Min Confidence
          </h3>
          <div className="flex gap-1">
            {CONFIDENCE_LEVELS.map((level) => (
              <button
                key={level.value}
                onClick={() => setFilters({ confidence: level.value })}
                className={cn(
                  "rounded border px-3 py-1 text-xs transition-colors",
                  filters.confidence === level.value
                    ? "border-teal-500/30 bg-teal-400/10 text-teal-400"
                    : "border-white/[0.08] text-muted-foreground hover:text-foreground"
                )}
              >
                {level.label}
              </button>
            ))}
          </div>
        </div>
      )}

      {/* Reset */}
      <button
        onClick={resetFilters}
        className="w-full rounded border border-white/[0.06] bg-white/[0.02] px-3 py-2 text-xs text-muted-foreground transition-all duration-200 hover:border-teal-400/20 hover:text-foreground hover:bg-white/[0.04]"
      >
        Reset Filters
      </button>
    </div>
  );
}
