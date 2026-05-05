"use client";

import { useState, useRef, useCallback } from "react";
import { askStream } from "@/lib/api";
import { cn } from "@/lib/utils";
import { Loader2, AlertCircle } from "lucide-react";
import AILabel from "./AILabel";

interface StreamingAnswerProps {
  question: string;
  onCitationClick?: (docId: string, page: number) => void;
  className?: string;
}

interface Citation {
  doc_id: string;
  page: number;
  quote: string;
}

export default function StreamingAnswer({
  question,
  onCitationClick,
  className,
}: StreamingAnswerProps) {
  const [tokens, setTokens] = useState<string[]>([]);
  const [citations, setCitations] = useState<Citation[]>([]);
  const [isStreaming, setIsStreaming] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [isDone, setIsDone] = useState(false);
  const abortRef = useRef<(() => void) | null>(null);

  const startStreaming = useCallback(() => {
    setTokens([]);
    setCitations([]);
    setError(null);
    setIsStreaming(true);
    setIsDone(false);

    const abort = askStream(
      question,
      (token) => {
        // Check if token is a citation
        try {
          const parsed = JSON.parse(token);
          if (Array.isArray(parsed)) {
            setCitations(parsed as Citation[]);
            return;
          }
        } catch {
          // Not JSON, it's a regular token
        }
        setTokens((prev) => [...prev, token]);
      },
      () => {
        setIsStreaming(false);
        setIsDone(true);
      },
      (err) => {
        setIsStreaming(false);
        setError(err.message);
      }
    );

    abortRef.current = abort;
  }, [question]);

  const stopStreaming = useCallback(() => {
    abortRef.current?.();
    setIsStreaming(false);
  }, []);

  // Auto-start on mount if question provided
  if (tokens.length === 0 && !isStreaming && !error && !isDone && question) {
    // Will trigger on first render
    setTimeout(startStreaming, 0);
  }

  return (
    <div className={cn("rounded-lg border border-white/[0.06] bg-white/[0.03] backdrop-blur-xl", className)}>
      <div className="border-b border-white/[0.06] px-4 py-3">
        <div className="flex items-center justify-between">
          <h3 className="text-sm font-medium text-foreground">{question}</h3>
          <AILabel type="generated" reviewed={false} />
        </div>
      </div>

      <div className="px-4 py-4">
        {tokens.length > 0 && (
          <div className="prose prose-invert prose-sm max-w-none">
            <div className="whitespace-pre-wrap text-sm text-foreground leading-relaxed">
              {tokens.join("")}
            </div>
          </div>
        )}

        {isStreaming && (
          <div className="mt-2 flex items-center gap-2 text-xs text-muted-foreground">
            <Loader2 className="h-3 w-3 animate-spin" />
            Streaming...
            <button
              onClick={stopStreaming}
              className="text-red-400 hover:text-red-300"
            >
              Stop
            </button>
          </div>
        )}

        {error && (
          <div className="flex items-center gap-2 text-sm text-red-400">
            <AlertCircle className="h-4 w-4" />
            {error}
          </div>
        )}
      </div>

      {citations.length > 0 && (
        <div className="border-t border-white/[0.06] px-4 py-3">
          <h4 className="mb-2 text-xs font-medium uppercase tracking-wide text-muted-foreground">
            Citations
          </h4>
          <div className="space-y-1">
            {citations.map((cite, i) => (
              <button
                key={i}
                onClick={() => onCitationClick?.(cite.doc_id, cite.page)}
                className="block w-full rounded border border-white/[0.06] bg-white/[0.02] p-2 text-left text-xs text-muted-foreground transition-all duration-200 hover:border-teal-400/20 hover:text-foreground"
              >
                <span className="text-teal-400 font-mono">[{i + 1}]</span>{" "}
                <span className="font-serif italic">&ldquo;{cite.quote}&rdquo;</span>
                <span className="mt-0.5 block text-[10px]">
                  Doc: {cite.doc_id.slice(0, 8)}... p.{cite.page}
                </span>
              </button>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
