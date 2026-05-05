"use client";

import { useState } from "react";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { useInsights, useCommunities } from "@/lib/api";
import { cn, truncateText, formatDate } from "@/lib/utils";
import AILabel from "@/components/AILabel";
import { Skeleton } from "@/components/ui/skeleton";
import Link from "next/link";
import {
  AlertTriangle,
  Layers,
  GitBranch,
  Users,
  DollarSign,
} from "lucide-react";

const INSIGHT_TABS = [
  { value: "contradictions", label: "Contradictions", icon: AlertTriangle, insightType: "contradiction" },
  { value: "gaps", label: "Gaps", icon: Layers, insightType: "gap" },
  { value: "links", label: "Link Predictions", icon: GitBranch, insightType: "link_prediction" },
  { value: "communities", label: "Communities", icon: Users, insightType: "community" },
  { value: "financial", label: "Financial Flow", icon: DollarSign, insightType: "financial_flow" },
] as const;

export default function InsightsPage() {
  const [activeTab, setActiveTab] = useState("contradictions");

  return (
    <div className="mx-auto max-w-6xl px-4 py-8">
      <h1 className="mb-6 text-2xl font-bold text-foreground">AI Insights</h1>

      <Tabs value={activeTab} onValueChange={setActiveTab}>
        <TabsList className="mb-6 flex-wrap gap-1">
          {INSIGHT_TABS.map((tab) => {
            const Icon = tab.icon;
            return (
              <TabsTrigger
                key={tab.value}
                value={tab.value}
                className="flex items-center gap-1.5"
              >
                <Icon className="h-3.5 w-3.5" />
                {tab.label}
              </TabsTrigger>
            );
          })}
        </TabsList>

        <TabsContent value="contradictions">
          <InsightTabContent type="contradiction" />
        </TabsContent>
        <TabsContent value="gaps">
          <InsightTabContent type="gap" />
        </TabsContent>
        <TabsContent value="links">
          <InsightTabContent type="link_prediction" />
        </TabsContent>
        <TabsContent value="communities">
          <CommunitiesTab />
        </TabsContent>
        <TabsContent value="financial">
          <InsightTabContent type="financial_flow" />
        </TabsContent>
      </Tabs>
    </div>
  );
}

function InsightTabContent({ type }: { type: string }) {
  const { data: insights, isLoading } = useInsights({ type, limit: 50 });

  if (isLoading) {
    return (
      <div className="space-y-3">
        {Array.from({ length: 5 }).map((_, i) => (
          <Skeleton key={i} className="h-32 rounded-lg" />
        ))}
      </div>
    );
  }

  if (!insights || insights.length === 0) {
    return (
      <div className="rounded-lg border border-dashed border-white/[0.08] bg-white/[0.01] p-8 text-center text-sm text-muted-foreground">
        No insights of this type yet. They will populate as the AI pipeline runs.
      </div>
    );
  }

  return (
    <div className="space-y-4">
      {insights.map((insight) => (
        <div
          key={insight.id}
          className="rounded-lg border border-white/[0.06] bg-white/[0.03] backdrop-blur-xl p-5"
        >
          <div className="mb-3 flex items-start justify-between gap-4">
            <div className="flex-1">
              <AILabel
                type="generated"
                confidence={insight.confidence}
                model={insight.model}
                evidence={insight.evidence_refs}
                reviewed={insight.reviewed_by_human}
              />
            </div>
            <span className="text-xs text-muted-foreground">
              {formatDate(insight.generated_at)}
            </span>
          </div>
          <div className="prose prose-invert prose-sm max-w-none">
            <div
              className="text-sm text-foreground leading-relaxed whitespace-pre-wrap"
              dangerouslySetInnerHTML={{
                __html: (insight.content ?? "").replace(
                  /\[\^(\d+)\]/g,
                  '<sup class="text-teal-400 cursor-pointer">[$1]</sup>'
                ),
              }}
            />
          </div>
        </div>
      ))}
    </div>
  );
}

function CommunitiesTab() {
  const { data: communities, isLoading } = useCommunities();

  if (isLoading) {
    return (
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
        {Array.from({ length: 6 }).map((_, i) => (
          <Skeleton key={i} className="h-40 rounded-lg" />
        ))}
      </div>
    );
  }

  if (!communities || communities.length === 0) {
    return (
      <div className="rounded-lg border border-dashed border-white/[0.08] bg-white/[0.01] p-8 text-center text-sm text-muted-foreground">
        No communities detected yet. Run the community detection pipeline.
      </div>
    );
  }

  return (
    <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
      {communities.map((community) => (
        <div
          key={community.id}
          className="rounded-lg border border-white/[0.06] bg-white/[0.03] backdrop-blur-xl p-5"
        >
          <AILabel type="generated" reviewed={false} />
          <h3 className="mt-2 text-base font-semibold text-foreground">
            {community.label || `Community ${community.id}`}
          </h3>
          <p className="mt-1 text-xs text-muted-foreground">
            Algorithm: {community.algorithm} | Members: {community.members.length}
          </p>
          {community.cohesion != null && (
            <div className="mt-2">
              <div className="flex items-center justify-between text-xs">
                <span className="text-muted-foreground">Cohesion</span>
                <span className="font-mono text-teal-400">
                  {community.cohesion.toFixed(3)}
                </span>
              </div>
              <div className="mt-1 h-1.5 rounded-full bg-muted">
                <div
                  className="h-full rounded-full bg-teal-400"
                  style={{ width: `${community.cohesion * 100}%` }}
                />
              </div>
            </div>
          )}
        </div>
      ))}
    </div>
  );
}
