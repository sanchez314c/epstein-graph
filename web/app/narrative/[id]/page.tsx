"use client";

import { useParams } from "next/navigation";
import { Skeleton } from "@/components/ui/skeleton";
import { useInsight } from "@/lib/api";
import { formatDate } from "@/lib/utils";
import AILabel from "@/components/AILabel";
import Link from "next/link";

export default function NarrativePage() {
  const params = useParams();
  const id = params.id as string;

  const { data: insight, error, isLoading } = useInsight(id);

  if (isLoading) {
    return (
      <div className="mx-auto max-w-3xl px-4 py-8">
        <Skeleton className="mb-6 h-8 w-48" />
        <Skeleton className="h-96 rounded-lg" />
      </div>
    );
  }

  if (error || !insight) {
    return (
      <div className="mx-auto max-w-3xl px-4 py-8 text-center">
        <h1 className="text-2xl font-bold text-foreground">Narrative not found</h1>
      </div>
    );
  }

  // Process footnote references into renderable content
  const content = insight.content;
  const footnotes = insight.evidence_refs || [];

  return (
    <div className="mx-auto max-w-3xl px-4 py-8">
      {/* Header */}
      <div className="mb-8 border-b border-white/[0.06] pb-6">
        <AILabel
          type="generated"
          confidence={insight.confidence}
          model={insight.model}
          evidence={insight.evidence_refs}
          reviewed={insight.reviewed_by_human}
          className="mb-4"
        />
        <h1 className="text-3xl font-bold text-foreground">
          {insight.insight_type === "narrative"
            ? "Entity Narrative"
            : insight.insight_type}
        </h1>
        <p className="mt-2 text-sm text-muted-foreground">
          Generated {formatDate(insight.generated_at)} by {insight.model}
        </p>
      </div>

      {/* Longform content */}
      <article className="font-serif text-lg text-foreground leading-relaxed">
        <div
          className="prose prose-invert prose-lg max-w-none"
          dangerouslySetInnerHTML={{
            __html: content
              .replace(
                /\[\^(\d+)\]/g,
                '<sup><a class="text-teal-400 no-underline hover:text-teal-300" href="#footnote-$1">[$1]</a></sup>'
              )
              .replace(/\n\n/g, "</p><p>")
              .replace(/\n/g, "<br/>"),
          }}
        />
      </article>

      {/* Footnotes */}
      {footnotes.length > 0 && (
        <div className="mt-12 border-t border-white/[0.06] pt-8">
          <h2 className="mb-4 text-sm font-medium uppercase tracking-wide text-muted-foreground">
            Footnotes
          </h2>
          <ol className="space-y-3">
            {footnotes.map((ref, i) => (
              <li key={i} id={`footnote-${i + 1}`} className="flex items-start gap-3 text-sm">
                <span className="shrink-0 font-mono text-teal-400">[{i + 1}]</span>
                <div>
                  {ref.quote && (
                    <span className="font-serif italic text-muted-foreground">
                      &ldquo;{ref.quote}&rdquo;
                    </span>
                  )}
                  <span className="ml-2 text-xs text-muted-foreground/60">
                    Claim: {ref.claim_id.slice(0, 8)}...
                  </span>
                </div>
              </li>
            ))}
          </ol>
        </div>
      )}
    </div>
  );
}
