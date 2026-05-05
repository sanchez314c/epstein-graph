"use client";

import { useState, useCallback, useRef, useEffect } from "react";
import { useRouter } from "next/navigation";
import { Search, Sparkles, Loader2 } from "lucide-react";
import { cn } from "@/lib/utils";

interface SearchBarProps {
  initialMode?: "literal" | "ask";
  onSearch?: (query: string, mode: "literal" | "ask") => void;
  onAskStream?: (query: string) => void;
  placeholder?: string;
  className?: string;
  compact?: boolean;
}

export default function SearchBar({
  initialMode = "literal",
  onSearch,
  onAskStream,
  placeholder = "Search entities, documents, events...",
  className,
  compact = false,
}: SearchBarProps) {
  const [query, setQuery] = useState("");
  const [mode, setMode] = useState<"literal" | "ask">(initialMode);
  const [isStreaming, setIsStreaming] = useState(false);
  const inputRef = useRef<HTMLInputElement>(null);
  const router = useRouter();

  const handleSubmit = useCallback(
    (e: React.FormEvent) => {
      e.preventDefault();
      if (!query.trim()) return;

      if (mode === "ask" && onAskStream) {
        setIsStreaming(true);
        onAskStream(query.trim());
      } else if (onSearch) {
        onSearch(query.trim(), mode);
      } else {
        router.push(`/search?q=${encodeURIComponent(query.trim())}&mode=${mode}`);
      }
    },
    [query, mode, onSearch, onAskStream, router]
  );

  useEffect(() => {
    if (!isStreaming) return;
    // Streaming will be managed by parent via onAskStream
  }, [isStreaming]);

  return (
    <form onSubmit={handleSubmit} className={cn("relative", className)}>
      <div className="flex items-center rounded-lg border border-white/[0.06] bg-white/[0.03] backdrop-blur-xl transition-all duration-300 focus-within:border-teal-400/30 focus-within:shadow-[0_0_20px_rgba(45,212,191,0.08)]">
        <div className="flex items-center gap-1 border-r border-white/[0.06] px-3">
          <button
            type="button"
            onClick={() => setMode("literal")}
            className={cn(
              "rounded px-2 py-1 text-xs font-medium transition-colors",
              mode === "literal"
                ? "bg-teal-400/10 text-teal-400"
                : "text-muted-foreground hover:text-foreground"
            )}
          >
            Literal
          </button>
          <button
            type="button"
            onClick={() => setMode("ask")}
            className={cn(
              "flex items-center gap-1 rounded px-2 py-1 text-xs font-medium transition-colors",
              mode === "ask"
                ? "bg-purple-400/10 text-purple-400"
                : "text-muted-foreground hover:text-foreground"
            )}
          >
            <Sparkles className="h-3 w-3" />
            Ask
          </button>
        </div>

        <div className="flex flex-1 items-center px-3">
          {isStreaming ? (
            <Loader2 className="mr-2 h-4 w-4 animate-spin text-teal-400" />
          ) : (
            <Search className="mr-2 h-4 w-4 text-muted-foreground" />
          )}
          <input
            ref={inputRef}
            type="text"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder={
              mode === "ask"
                ? "Ask a question about the archive..."
                : placeholder
            }
            className={cn(
              "flex-1 bg-transparent py-2.5 text-sm text-foreground outline-none placeholder:text-muted-foreground",
              compact && "py-1.5"
            )}
          />
        </div>

        <button
          type="submit"
          className="rounded-r-lg bg-teal-400/10 px-4 py-2.5 text-sm font-medium text-teal-400 transition-colors hover:bg-teal-400/20"
        >
          {mode === "ask" ? "Ask" : "Search"}
        </button>
      </div>
    </form>
  );
}
