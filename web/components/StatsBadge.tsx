"use client";

import { useStats } from "@/lib/api";
import { formatNumber } from "@/lib/utils";
import { cn } from "@/lib/utils";

interface StatsBadgeProps {
  className?: string;
}

export default function StatsBadge({ className }: StatsBadgeProps) {
  const { data: stats, isLoading } = useStats();

  if (isLoading || !stats) {
    return (
      <div className={cn("flex items-center gap-4 text-xs text-muted-foreground", className)}>
        {["Entities", "Connections", "Claims", "Documents"].map((label) => (
          <span key={label} className="flex items-center gap-1">
            <span className="inline-block h-4 w-8 animate-pulse rounded bg-muted" />
            <span>{label}</span>
          </span>
        ))}
      </div>
    );
  }

  const items = [
    { value: stats.entity_count, label: "Entities" },
    { value: stats.edge_count, label: "Connections" },
    { value: stats.claim_count, label: "Claims" },
    { value: stats.document_count, label: "Documents" },
  ];

  return (
    <div className={cn("flex items-center gap-4 text-xs", className)}>
      {items.map((item) => (
        <span key={item.label} className="flex items-center gap-1">
          <span className="font-mono font-semibold text-teal-400">
            {formatNumber(item.value)}
          </span>
          <span className="text-muted-foreground">{item.label}</span>
        </span>
      ))}
    </div>
  );
}
