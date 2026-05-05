"use client";

import { useState } from "react";
import Link from "next/link";
import { cn } from "@/lib/utils";

interface CitationFootnoteProps {
  index: number;
  docId: string;
  page?: number;
  charStart?: number;
  quote?: string;
  className?: string;
}

export default function CitationFootnote({
  index,
  docId,
  page,
  charStart,
  quote,
  className,
}: CitationFootnoteProps) {
  const [showPreview, setShowPreview] = useState(false);

  const docLink = page
    ? `/doc/${docId}#page-${page}${charStart ? `-char-${charStart}` : ""}`
    : `/doc/${docId}`;

  return (
    <span className="relative inline">
      <sup>
        <Link
          href={docLink}
          onMouseEnter={() => setShowPreview(true)}
          onMouseLeave={() => setShowPreview(false)}
          className={cn(
            "cursor-pointer text-teal-400 hover:text-teal-300 transition-colors font-mono text-[10px]",
            className
          )}
        >
          [{index}]
        </Link>
      </sup>

      {showPreview && quote && (
        <div className="absolute bottom-full left-0 z-50 mb-2 w-72 rounded-lg border border-white/[0.08] bg-black/80 backdrop-blur-2xl p-3 shadow-[0_0_30px_rgba(0,0,0,0.5)]">
          <div className="text-xs font-serif italic text-muted-foreground leading-relaxed">
            &ldquo;{quote}&rdquo;
          </div>
          <div className="mt-2 flex items-center justify-between">
            <span className="text-[10px] text-muted-foreground/60">
              Doc: {docId.slice(0, 8)}...
              {page ? `, p.${page}` : ""}
            </span>
            <Link
              href={docLink}
              className="text-[10px] text-teal-400 hover:text-teal-300"
            >
              View document &rarr;
            </Link>
          </div>
        </div>
      )}
    </span>
  );
}
