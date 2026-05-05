"use client";

import { useState } from "react";
import { cn } from "@/lib/utils";
import { AlertTriangle, Brain, Eye, ChevronDown } from "lucide-react";
import type { EvidenceRef } from "@/lib/types";

interface AILabelProps {
  type: "generated" | "hypothesis";
  confidence?: number | null;
  model?: string;
  evidence?: EvidenceRef[] | null;
  reviewed?: boolean;
  className?: string;
}

export default function AILabel({
  type,
  confidence,
  model,
  evidence,
  reviewed = false,
  className,
}: AILabelProps) {
  const [showEvidence, setShowEvidence] = useState(false);

  const badgeConfig = {
    generated: {
      label: "AI-GENERATED",
      icon: Brain,
      color: "bg-purple-600/20 text-purple-400 border-purple-500/30",
    },
    hypothesis: {
      label: "HYPOTHESIS",
      icon: AlertTriangle,
      color: "bg-yellow-600/20 text-yellow-400 border-yellow-500/30",
    },
  };

  const config = badgeConfig[type];
  const Icon = config.icon;

  return (
    <div className={cn("inline-flex flex-col gap-1", className)}>
      <div className="flex items-center gap-2">
        <span
          className={cn(
            "inline-flex items-center gap-1 rounded border px-2 py-0.5 text-xs font-medium",
            config.color
          )}
        >
          <Icon className="h-3 w-3" />
          {config.label}
        </span>

        {confidence != null && (
          <span
            className={cn(
              "text-xs font-mono",
              confidence >= 0.8
                ? "text-teal-400"
                : confidence >= 0.5
                ? "text-yellow-400"
                : "text-red-400"
            )}
          >
            {Math.round(confidence * 100)}% confidence
          </span>
        )}

        {!reviewed && (
          <span className="inline-flex items-center gap-1 rounded bg-red-600/20 border border-red-500/30 px-2 py-0.5 text-xs font-medium text-red-400">
            <Eye className="h-3 w-3" />
            UNREVIEWED AI OUTPUT
          </span>
        )}

        {evidence && evidence.length > 0 && (
          <button
            onClick={() => setShowEvidence(!showEvidence)}
            className="flex items-center gap-1 text-xs text-muted-foreground hover:text-foreground transition-colors"
          >
            See evidence
            <ChevronDown
              className={cn(
                "h-3 w-3 transition-transform",
                showEvidence && "rotate-180"
              )}
            />
          </button>
        )}
      </div>

      {showEvidence && evidence && evidence.length > 0 && (
        <div className="mt-1 rounded border border-white/[0.06] bg-white/[0.03] p-2 text-xs text-muted-foreground">
          <ul className="space-y-1">
            {evidence.map((ref, i) => (
              <li key={i} className="flex items-start gap-2">
                <span className="text-teal-400">[{i + 1}]</span>
                <span className="font-serif italic">
                  {ref.quote || ref.claim_id}
                </span>
              </li>
            ))}
          </ul>
        </div>
      )}

      {model && (
        <span className="text-[10px] text-muted-foreground/50">
          Model: {model}
        </span>
      )}
    </div>
  );
}
