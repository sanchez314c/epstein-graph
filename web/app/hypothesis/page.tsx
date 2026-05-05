"use client";

import { useState, useCallback, useRef } from "react";
import { hypothesizeStream } from "@/lib/api";
import { useArchiveStore } from "@/lib/store";
import { useEntities } from "@/lib/api";
import { cn } from "@/lib/utils";
import AILabel from "@/components/AILabel";
import { Sparkles, Plus, X, Loader2, AlertTriangle } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import type { Hypothesis } from "@/lib/types";

export default function HypothesisPage() {
  const { hypothesisDraft, setHypothesisEntities, setHypothesisResults } =
    useArchiveStore();
  const [searchQuery, setSearchQuery] = useState("");
  const [isStreaming, setIsStreaming] = useState(false);
  const [streamingHypotheses, setStreamingHypotheses] = useState<Hypothesis[]>([]);
  const [error, setError] = useState<string | null>(null);
  const abortRef = useRef<(() => void) | null>(null);

  const { data: searchResults } = useEntities(
    searchQuery ? { q: searchQuery, limit: 10 } : undefined
  );

  const handleRunHypothesis = useCallback(() => {
    const entityIds = hypothesisDraft.entities;
    if (entityIds.length < 2) return;

    setIsStreaming(true);
    setError(null);
    setStreamingHypotheses([]);

    const abort = hypothesizeStream(
      entityIds,
      (hypothesis) => {
        setStreamingHypotheses((prev) => [...prev, hypothesis]);
      },
      () => {
        setIsStreaming(false);
      },
      (err) => {
        setIsStreaming(false);
        setError(err.message);
      }
    );

    abortRef.current = abort;
  }, [hypothesisDraft.entities]);

  const handleStopStream = useCallback(() => {
    abortRef.current?.();
    setIsStreaming(false);
  }, []);

  const addEntity = useCallback(
    (id: string) => {
      if (!hypothesisDraft.entities.includes(id)) {
        setHypothesisEntities([...hypothesisDraft.entities, id]);
      }
      setSearchQuery("");
    },
    [hypothesisDraft.entities, setHypothesisEntities]
  );

  const removeEntity = useCallback(
    (id: string) => {
      setHypothesisEntities(hypothesisDraft.entities.filter((e) => e !== id));
    },
    [hypothesisDraft.entities, setHypothesisEntities]
  );

  const hypotheses = hypothesisDraft.results || streamingHypotheses;

  return (
    <div className="mx-auto max-w-5xl px-4 py-8">
      <h1 className="mb-2 text-2xl font-bold text-foreground">
        Hypothesis Engine
      </h1>
      <p className="mb-8 text-sm text-muted-foreground">
        Select 2+ entities, then generate AI-powered hypotheses about their
        relationships. Each hypothesis includes evidence, counter-evidence, and
        falsifiable tests.
      </p>

      {/* Entity Picker */}
      <div className="mb-8 rounded-lg border border-white/[0.06] bg-white/[0.03] backdrop-blur-xl p-6">
        <h2 className="mb-3 text-sm font-semibold text-foreground">
          Select Entities ({hypothesisDraft.entities.length})
        </h2>

        {/* Selected entities chips */}
        {hypothesisDraft.entities.length > 0 && (
          <div className="mb-3 flex flex-wrap gap-2">
            {hypothesisDraft.entities.map((id) => (
              <EntityChip key={id} entityId={id} onRemove={removeEntity} />
            ))}
          </div>
        )}

        {/* Search input */}
        <div className="flex gap-2">
          <input
            type="text"
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            placeholder="Search entities to add..."
            className="flex-1 rounded-md border border-white/[0.06] bg-white/[0.02] px-3 py-2 text-sm text-foreground outline-none placeholder:text-muted-foreground transition-all duration-200 focus:border-teal-400/40 focus:shadow-[0_0_15px_rgba(45,212,191,0.08)]"
          />
        </div>

        {/* Search results */}
        {searchQuery && searchResults && searchResults.length > 0 && (
          <div className="mt-2 max-h-48 overflow-y-auto rounded border border-white/[0.06] bg-white/[0.02] backdrop-blur-xl">
            {searchResults
              .filter((e) => !hypothesisDraft.entities.includes(e.id))
              .slice(0, 8)
              .map((entity) => (
                <button
                  key={entity.id}
                  onClick={() => addEntity(entity.id)}
                  className="flex w-full items-center gap-2 px-3 py-2 text-left text-sm transition-colors hover:bg-teal-400/5"
                >
                  <Plus className="h-3 w-3 text-teal-400" />
                  <span className="text-foreground">{entity.canonical_name}</span>
                  <span className="text-xs text-muted-foreground">
                    ({entity.type})
                  </span>
                </button>
              ))}
          </div>
        )}

        {/* Run button */}
        <div className="mt-4 flex items-center gap-3">
          <Button
            onClick={handleRunHypothesis}
            disabled={hypothesisDraft.entities.length < 2 || isStreaming}
          >
            {isStreaming ? (
              <>
                <Loader2 className="mr-2 h-4 w-4 animate-spin" />
                Generating...
              </>
            ) : (
              <>
                <Sparkles className="mr-2 h-4 w-4" />
                Generate Hypotheses
              </>
            )}
          </Button>
          {isStreaming && (
            <button
              onClick={handleStopStream}
              className="text-xs text-red-400 hover:text-red-300"
            >
              Stop
            </button>
          )}
        </div>

        {error && (
          <div className="mt-3 flex items-center gap-2 text-sm text-red-400">
            <AlertTriangle className="h-4 w-4" />
            {error}
          </div>
        )}
      </div>

      {/* Results */}
      {hypotheses.length > 0 && (
        <div className="space-y-4">
          <h2 className="text-sm font-semibold text-foreground">
            Hypotheses ({hypotheses.length})
          </h2>
          {hypotheses.map((h, i) => (
            <div
              key={i}
              className="rounded-lg border border-white/[0.06] bg-white/[0.03] backdrop-blur-xl p-6"
            >
              <AILabel type="hypothesis" reviewed={false} />
              <h3 className="mt-3 text-lg font-semibold text-foreground">
                {h.label}
              </h3>
              <div className="mt-2 flex items-center gap-2">
                <span
                  className={cn(
                    "rounded px-2 py-0.5 text-xs font-medium",
                    h.plausibility === "strong" &&
                      "bg-teal-600/20 text-teal-400",
                    h.plausibility === "medium" &&
                      "bg-yellow-600/20 text-yellow-400",
                    h.plausibility === "weak" && "bg-red-600/20 text-red-400"
                  )}
                >
                  {h.plausibility.toUpperCase()} plausibility
                </span>
              </div>

              {h.evidence.length > 0 && (
                <div className="mt-4">
                  <h4 className="text-xs font-medium uppercase tracking-wide text-muted-foreground">
                    Supporting Evidence
                  </h4>
                  <ul className="mt-2 space-y-1">
                    {h.evidence.map((e, j) => (
                      <li
                        key={j}
                        className="flex items-start gap-2 text-sm text-muted-foreground"
                      >
                        <span className="text-teal-400">+</span>
                        <span className="font-serif italic">
                          {e.quote || e.claim_id}
                        </span>
                      </li>
                    ))}
                  </ul>
                </div>
              )}

              {h.counter_evidence.length > 0 && (
                <div className="mt-4">
                  <h4 className="text-xs font-medium uppercase tracking-wide text-muted-foreground">
                    Counter-Evidence
                  </h4>
                  <ul className="mt-2 space-y-1">
                    {h.counter_evidence.map((e, j) => (
                      <li
                        key={j}
                        className="flex items-start gap-2 text-sm text-muted-foreground"
                      >
                        <span className="text-red-400">-</span>
                        <span className="font-serif italic">
                          {e.quote || e.claim_id}
                        </span>
                      </li>
                    ))}
                  </ul>
                </div>
              )}

              {h.falsifiable_test && (
                <div className="mt-4 rounded border border-white/[0.06] bg-white/[0.02] p-3">
                  <h4 className="text-xs font-medium uppercase tracking-wide text-muted-foreground">
                    Falsifiable Test
                  </h4>
                  <p className="mt-1 text-sm text-foreground">
                    {h.falsifiable_test}
                  </p>
                </div>
              )}
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

function EntityChip({
  entityId,
  onRemove,
}: {
  entityId: string;
  onRemove: (id: string) => void;
}) {
  const { data: entities } = useEntities({ limit: 100 });
  const entity = entities?.find((e) => e.id === entityId);

  return (
    <span className="inline-flex items-center gap-1.5 rounded-full border border-teal-500/30 bg-teal-400/10 px-3 py-1 text-sm text-teal-400">
      {entity?.canonical_name || entityId.slice(0, 8)}
      <button
        onClick={() => onRemove(entityId)}
        className="ml-0.5 hover:text-teal-300"
      >
        <X className="h-3 w-3" />
      </button>
    </span>
  );
}
