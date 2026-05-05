"use client";

import Link from "next/link";
import { Network, Clock, Map, FileText, Sparkles, Brain } from "lucide-react";
import SearchBar from "@/components/SearchBar";
import StatsBadge from "@/components/StatsBadge";
import EntityCard from "@/components/EntityCard";
import { useEntities } from "@/lib/api";
import { cn } from "@/lib/utils";
import { Skeleton } from "@/components/ui/skeleton";

const NAV_BUTTONS = [
  {
    href: "/graph",
    label: "GRAPH",
    description: "Interactive network visualization",
    icon: Network,
    color: "border-teal-500/30 hover:bg-teal-400/5",
    iconColor: "text-teal-400",
  },
  {
    href: "/timeline",
    label: "TIMELINE",
    description: "Chronological event flow",
    icon: Clock,
    color: "border-indigo-500/30 hover:bg-indigo-400/5",
    iconColor: "text-indigo-400",
  },
  {
    href: "/map",
    label: "MAP",
    description: "Geographic event mapping",
    icon: Map,
    color: "border-orange-500/30 hover:bg-orange-400/5",
    iconColor: "text-orange-400",
  },
  {
    href: "/search",
    label: "DOCS",
    description: "Document search & AI Q&A",
    icon: FileText,
    color: "border-pink-500/30 hover:bg-pink-400/5",
    iconColor: "text-pink-400",
  },
];

export default function HomePage() {
  const { data: featuredEntities, isLoading } = useEntities({ limit: 8, sort: "centrality" });

  return (
    <div className="mx-auto max-w-7xl px-4 py-12">
      {/* Hero */}
      <div className="mb-16 text-center">
        <h1 className="text-5xl font-bold tracking-tight text-foreground sm:text-6xl">
          The Epstein Archive
        </h1>
        <p className="mx-auto mt-4 max-w-2xl text-lg text-muted-foreground">
          A public investigative knowledge graph over every publicly-released
          document. Every claim cited. Every connection mapped.
        </p>

        {/* Search */}
        <div className="mx-auto mt-8 max-w-2xl">
          <SearchBar />
        </div>

        {/* Stats */}
        <div className="mt-6 flex justify-center">
          <StatsBadge />
        </div>
      </div>

      {/* Nav Buttons */}
      <div className="mb-16 grid grid-cols-2 gap-4 sm:grid-cols-4">
        {NAV_BUTTONS.map((btn) => {
          const Icon = btn.icon;
          return (
            <Link
              key={btn.href}
              href={btn.href}
              className={cn(
                "group flex flex-col items-center gap-3 rounded-xl border bg-white/[0.03] backdrop-blur-xl p-6",
                "transition-all duration-300 ease-out hover:scale-[1.03] active:scale-[0.98]",
                "hover:shadow-[0_0_30px_rgba(45,212,191,0.1)]",
                btn.color
              )}
            >
              <Icon className={cn("h-8 w-8", btn.iconColor)} />
              <span className="text-sm font-bold tracking-widest text-foreground">
                {btn.label}
              </span>
              <span className="text-xs text-muted-foreground">
                {btn.description}
              </span>
            </Link>
          );
        })}
      </div>

      {/* Two extra links */}
      <div className="mb-16 grid grid-cols-2 gap-4">
        <Link
          href="/insights"
          className="group flex items-center gap-4 rounded-xl border border-white/[0.06] bg-white/[0.03] backdrop-blur-xl p-5 transition-all duration-300 hover:border-teal-400/20 hover:bg-white/[0.05] hover:shadow-[0_0_20px_rgba(45,212,191,0.08)]"
        >
          <Brain className="h-6 w-6 text-purple-400" />
          <div>
            <div className="text-sm font-semibold text-foreground">AI Insights</div>
            <div className="text-xs text-muted-foreground">
              Contradictions, gaps, link predictions, communities
            </div>
          </div>
        </Link>
        <Link
          href="/hypothesis"
          className="group flex items-center gap-4 rounded-xl border border-white/[0.06] bg-white/[0.03] backdrop-blur-xl p-5 transition-all duration-300 hover:border-teal-400/20 hover:bg-white/[0.05] hover:shadow-[0_0_20px_rgba(45,212,191,0.08)]"
        >
          <Sparkles className="h-6 w-6 text-yellow-400" />
          <div>
            <div className="text-sm font-semibold text-foreground">Hypothesize</div>
            <div className="text-xs text-muted-foreground">
              Select entities, generate AI-powered hypotheses
            </div>
          </div>
        </Link>
      </div>

      {/* Featured Entities */}
      <div>
        <h2 className="mb-4 text-sm font-medium uppercase tracking-widest text-muted-foreground">
          Featured Entities
        </h2>
        {isLoading ? (
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
            {Array.from({ length: 8 }).map((_, i) => (
              <Skeleton key={i} className="h-24 rounded-lg" />
            ))}
          </div>
        ) : featuredEntities && featuredEntities.length > 0 ? (
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
            {featuredEntities.map((entity) => (
              <EntityCard key={entity.id} entity={entity} compact />
            ))}
          </div>
        ) : (
          <div className="rounded-lg border border-dashed border-white/[0.08] bg-white/[0.01] p-8 text-center text-sm text-muted-foreground">
            No entities loaded yet. Start the backend to populate data.
          </div>
        )}
      </div>

      {/* Ethics notice */}
      <div className="mt-16 rounded-lg border border-white/[0.06] bg-white/[0.02] backdrop-blur-xl p-6 text-center text-xs text-muted-foreground">
        <p>
          Every claim in this archive cites its source document, page, and
          character span. &ldquo;Named in documents&rdquo;, &ldquo;accused&rdquo;,
          and &ldquo;convicted&rdquo; are three distinct properties. Redactions are
          preserved. Victims and minors are never de-anonymized.
        </p>
      </div>
    </div>
  );
}
