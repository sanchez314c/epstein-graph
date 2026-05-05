"use client";

import { useEffect, useRef, useState } from "react";
import { cn } from "@/lib/utils";
import { ChevronLeft, ChevronRight, ZoomIn, ZoomOut } from "lucide-react";

interface PDFViewerProps {
  documentId: string;
  initialPage?: number;
  highlightSpans?: {
    page: number;
    charStart: number;
    charEnd: number;
  }[];
  className?: string;
}

export default function PDFViewer({
  documentId,
  initialPage = 1,
  highlightSpans,
  className,
}: PDFViewerProps) {
  const containerRef = useRef<HTMLDivElement>(null);
  const [currentPage, setCurrentPage] = useState(initialPage);
  const [totalPages, setTotalPages] = useState(0);
  const [scale, setScale] = useState(1.2);
  const [pageText, setPageText] = useState<string>("");
  const [entities, setEntities] = useState<{ id: string; canonical_name: string; type: string }[]>([]);

  const apiBase = process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:59917";

  useEffect(() => {
    async function loadPage() {
      try {
        const res = await fetch(`${apiBase}/api/doc/${documentId}/page/${currentPage}`);
        if (res.ok) {
          const data = await res.json();
          setPageText(data.text || "");
          setEntities(data.entities || []);
        }
      } catch {
        setPageText("Failed to load page content.");
      }
    }
    loadPage();
  }, [documentId, currentPage, apiBase]);

  // Load PDF.js for rendering
  useEffect(() => {
    let cancelled = false;

    async function renderPdf() {
      if (!containerRef.current) return;

      try {
        const pdfjsLib = await import("pdfjs-dist");
        pdfjsLib.GlobalWorkerOptions.workerSrc = `//cdnjs.cloudflare.com/ajax/libs/pdf.js/${pdfjsLib.version}/pdf.worker.min.js`;

        const res = await fetch(`${apiBase}/api/doc/${documentId}/pdf`);
        if (!res.ok) return;

        const arrayBuffer = await res.arrayBuffer();
        const pdf = await pdfjsLib.getDocument({ data: arrayBuffer }).promise;
        if (cancelled) return;

        setTotalPages(pdf.numPages);

        const page = await pdf.getPage(currentPage);
        const viewport = page.getViewport({ scale });
        const canvas = document.createElement("canvas");
        canvas.height = viewport.height;
        canvas.width = viewport.width;

        const container = containerRef.current;
        container.innerHTML = "";
        container.appendChild(canvas);

        const context = canvas.getContext("2d");
        if (!context) return;

        await page.render({
          canvasContext: context,
          viewport,
        }).promise;
      } catch {
        // PDF rendering failed, text fallback handled by pageText
      }
    }

    renderPdf();
    return () => { cancelled = true; };
  }, [documentId, currentPage, scale, apiBase]);

  return (
    <div className={cn("flex flex-col h-full", className)}>
      {/* Controls */}
      <div className="flex items-center justify-between border-b border-white/[0.06] px-4 py-2">
        <div className="flex items-center gap-2">
          <button
            onClick={() => setCurrentPage((p) => Math.max(1, p - 1))}
            disabled={currentPage <= 1}
            className="rounded p-1 text-muted-foreground hover:text-foreground disabled:opacity-30"
          >
            <ChevronLeft className="h-4 w-4" />
          </button>
          <span className="text-xs text-muted-foreground font-mono">
            {currentPage} / {totalPages || "?"}
          </span>
          <button
            onClick={() => setCurrentPage((p) => Math.min(totalPages || p + 1, p + 1))}
            disabled={currentPage >= totalPages}
            className="rounded p-1 text-muted-foreground hover:text-foreground disabled:opacity-30"
          >
            <ChevronRight className="h-4 w-4" />
          </button>
        </div>
        <div className="flex items-center gap-2">
          <button
            onClick={() => setScale((s) => Math.max(0.5, s - 0.2))}
            className="rounded p-1 text-muted-foreground hover:text-foreground"
          >
            <ZoomOut className="h-4 w-4" />
          </button>
          <span className="text-xs text-muted-foreground font-mono">
            {Math.round(scale * 100)}%
          </span>
          <button
            onClick={() => setScale((s) => Math.min(3, s + 0.2))}
            className="rounded p-1 text-muted-foreground hover:text-foreground"
          >
            <ZoomIn className="h-4 w-4" />
          </button>
        </div>
      </div>

      {/* PDF canvas */}
      <div className="flex-1 overflow-auto bg-neutral-950 p-4">
        <div ref={containerRef} className="mx-auto" />

        {/* Text fallback + entity chips */}
        {pageText && (
          <div className="mt-4 rounded-lg border border-white/[0.06] bg-white/[0.03] backdrop-blur-xl p-4">
            <div className="mb-2 text-xs font-medium uppercase tracking-wide text-muted-foreground">
              Page Text
            </div>
            <div className="whitespace-pre-wrap text-sm text-foreground leading-relaxed">
              {pageText}
            </div>
          </div>
        )}
      </div>

      {/* Entity chips on this page */}
      {entities.length > 0 && (
        <div className="border-t border-white/[0.06] px-4 py-2">
          <div className="flex flex-wrap gap-1">
            {entities.map((entity) => (
              <span
                key={entity.id}
                className="rounded bg-teal-400/10 border border-teal-500/30 px-2 py-0.5 text-xs text-teal-400"
              >
                {entity.canonical_name}
              </span>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
