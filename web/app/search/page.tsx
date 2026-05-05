"use client";

import { Suspense, useState, useCallback } from "react";
import { useSearchParams } from "next/navigation";
import SearchBar from "@/components/SearchBar";
import StreamingAnswer from "@/components/StreamingAnswer";
import { searchLiteral } from "@/lib/api";
import { truncateText } from "@/lib/utils";
import { Skeleton } from "@/components/ui/skeleton";
import { FileText, ExternalLink } from "lucide-react";
import Link from "next/link";
import type { SearchResult } from "@/lib/types";

function SearchPageContent() {
  const searchParams = useSearchParams();
  const initialQuery = searchParams.get("q") || "";
  const initialMode = (searchParams.get("mode") as "literal" | "ask") || "literal";

  const [results, setResults] = useState<SearchResult[]>([]);
  const [askQuery, setAskQuery] = useState<string | null>(null);
  const [isSearching, setIsSearching] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [hasSearched, setHasSearched] = useState(false);

  const handleSearch = useCallback(
    async (query: string, mode: "literal" | "ask") => {
      if (mode === "ask") {
        setAskQuery(query);
        setResults([]);
        setHasSearched(true);
        return;
      }

      setIsSearching(true);
      setError(null);
      setAskQuery(null);
      setHasSearched(true);

      try {
        const res = await searchLiteral(query);
        setResults(res);
      } catch (err) {
        setError(err instanceof Error ? err.message : "Search failed");
      } finally {
        setIsSearching(false);
      }
    },
    []
  );

  return (
    <div className="mx-auto max-w-4xl px-4 py-8">
      <SearchBar
        initialMode={initialMode}
        onSearch={handleSearch}
        onAskStream={(query) => {
          setAskQuery(query);
          setResults([]);
          setHasSearched(true);
        }}
        className="mb-8"
      />

      {isSearching && (
        <div className="space-y-3">
          {Array.from({ length: 5 }).map((_, i) => (
            <Skeleton key={i} className="h-20 rounded-lg" />
          ))}
        </div>
      )}

      {error && (
        <div className="rounded-lg border border-red-500/20 bg-red-600/5 backdrop-blur-xl p-4 text-sm text-red-400">
          {error}
        </div>
      )}

      {results.length > 0 && (
        <div className="space-y-3">
          <h2 className="text-sm font-medium text-muted-foreground">
            {results.length} results
          </h2>
          {results.map((result) => (
            <Link
              key={result.chunk_id}
              href={`/doc/${result.document_id}`}
              className="block rounded-lg border border-white/[0.06] bg-white/[0.03] backdrop-blur-xl p-4 transition-all duration-300 hover:border-teal-400/20 hover:bg-white/[0.05] hover:shadow-[0_0_15px_rgba(45,212,191,0.06)]"
            >
              <div className="flex items-start gap-3">
                <FileText className="mt-0.5 h-4 w-4 shrink-0 text-muted-foreground" />
                <div className="min-w-0 flex-1">
                  <div className="flex items-center gap-2">
                    <span className="text-xs text-muted-foreground">
                      Doc: {result.document_id.slice(0, 8)}...
                    </span>
                    {result.page && (
                      <span className="text-xs text-muted-foreground">
                        p.{result.page}
                      </span>
                    )}
                    <span className="text-xs text-teal-400 font-mono">
                      Score: {result.score.toFixed(3)}
                    </span>
                  </div>
                  <p className="mt-1 text-sm text-foreground leading-relaxed">
                    {result.highlight || truncateText(result.text, 300)}
                  </p>
                </div>
                <ExternalLink className="h-3 w-3 shrink-0 text-muted-foreground" />
              </div>
            </Link>
          ))}
        </div>
      )}

      {results.length === 0 && !isSearching && !askQuery && hasSearched && (
        <div className="rounded-lg border border-dashed border-white/[0.08] bg-white/[0.01] p-8 text-center text-sm text-muted-foreground">
          No results found. Try different search terms.
        </div>
      )}

      {askQuery && (
        <div className="mt-4">
          <StreamingAnswer question={askQuery} />
        </div>
      )}

      {!hasSearched && (
        <div className="mt-16 text-center">
          <h2 className="text-lg font-semibold text-foreground">
            Search the Archive
          </h2>
          <p className="mt-2 text-sm text-muted-foreground">
            Use <strong>Literal</strong> mode for exact text search across
            documents. Use <strong>Ask</strong> mode to ask questions and get
            AI-generated answers with source citations.
          </p>
        </div>
      )}
    </div>
  );
}

export default function SearchPage() {
  return (
    <Suspense
      fallback={
        <div className="mx-auto max-w-4xl px-4 py-8">
          <Skeleton className="mb-8 h-12 rounded-lg" />
        </div>
      }
    >
      <SearchPageContent />
    </Suspense>
  );
}
