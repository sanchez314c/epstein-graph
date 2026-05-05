"use client";

import Link from "next/link";
import { cn, entityTypeName, entityTypePath, truncateText } from "@/lib/utils";
import type { Entity } from "@/lib/types";

interface EntityCardProps {
  entity: Entity;
  compact?: boolean;
  className?: string;
}

const TYPE_COLORS: Record<string, string> = {
  person: "bg-teal-600/20 text-teal-400 border-teal-500/30",
  organization: "bg-indigo-600/20 text-indigo-400 border-indigo-500/30",
  place: "bg-orange-600/20 text-orange-400 border-orange-500/30",
  aircraft: "bg-pink-600/20 text-pink-400 border-pink-500/30",
  shell_company: "bg-violet-600/20 text-violet-400 border-violet-500/30",
  event: "bg-amber-600/20 text-amber-400 border-amber-500/30",
  document: "bg-slate-600/20 text-slate-400 border-slate-500/30",
};

export default function EntityCard({ entity, compact, className }: EntityCardProps) {
  const href = `${entityTypePath(entity.type)}/${entity.slug}`;
  const typeColor = TYPE_COLORS[entity.type] || TYPE_COLORS.document;

  return (
    <Link
      href={href}
      className={cn(
        "block rounded-lg border border-white/[0.06] bg-white/[0.03] backdrop-blur-xl p-4",
        "transition-all duration-300 ease-out",
        "hover:bg-white/[0.06] hover:border-teal-400/20 hover:shadow-[0_0_20px_rgba(45,212,191,0.08)]",
        "hover:scale-[1.01] active:scale-[0.995]",
        compact && "p-3",
        className
      )}
    >
      <div className="flex items-start justify-between gap-2">
        <div className="min-w-0 flex-1">
          <h3
            className={cn(
              "font-semibold text-foreground truncate",
              compact ? "text-sm" : "text-base"
            )}
          >
            {entity.canonical_name}
          </h3>

          {!compact && entity.aliases.length > 0 && (
            <p className="mt-0.5 text-xs text-muted-foreground truncate">
              {entity.aliases.slice(0, 3).join(", ")}
              {entity.aliases.length > 3 && ` +${entity.aliases.length - 3} more`}
            </p>
          )}
        </div>

        <span
          className={cn(
            "shrink-0 rounded border px-2 py-0.5 text-[10px] font-medium uppercase tracking-wide",
            typeColor
          )}
        >
          {entityTypeName(entity.type)}
        </span>
      </div>

      {!compact && entity.metadata && (
        <div className="mt-2 flex flex-wrap gap-1">
          {entity.metadata.role_classifications?.map((role) => (
            <span
              key={role}
              className="rounded bg-muted px-1.5 py-0.5 text-[10px] text-muted-foreground"
            >
              {role}
            </span>
          ))}
          {entity.metadata.nationality && (
            <span className="rounded bg-muted px-1.5 py-0.5 text-[10px] text-muted-foreground">
              {entity.metadata.nationality}
            </span>
          )}
        </div>
      )}
    </Link>
  );
}
