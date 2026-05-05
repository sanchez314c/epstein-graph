"use client";

import { useParams } from "next/navigation";
import dynamic from "next/dynamic";
import { Skeleton } from "@/components/ui/skeleton";
import { useDocument, getDocumentDownloadUrl } from "@/lib/api";
import { formatDate } from "@/lib/utils";
import { Download, FileText } from "lucide-react";

const PDFViewer = dynamic(() => import("@/components/PDFViewer"), { ssr: false });

export default function DocPage() {
  const params = useParams();
  const id = params.id as string;

  const { data: doc, error, isLoading } = useDocument(id);

  if (isLoading) {
    return (
      <div className="mx-auto max-w-6xl px-4 py-8">
        <Skeleton className="mb-6 h-8 w-64" />
        <Skeleton className="h-[600px] rounded-lg" />
      </div>
    );
  }

  if (error || !doc) {
    return (
      <div className="mx-auto max-w-6xl px-4 py-8 text-center">
        <h1 className="text-2xl font-bold text-foreground">Document not found</h1>
      </div>
    );
  }

  return (
    <div className="mx-auto max-w-6xl px-4 py-8">
      {/* Header */}
      <div className="mb-6 flex items-start justify-between">
        <div>
          <div className="flex items-center gap-2 text-xs text-muted-foreground">
            <FileText className="h-3.5 w-3.5" />
            {doc.source_category && <span>{doc.source_category}</span>}
            {doc.doc_type && <span className="rounded bg-muted px-1.5 py-0.5">{doc.doc_type}</span>}
            {doc.page_count && <span>{doc.page_count} pages</span>}
          </div>
          <h1 className="mt-2 text-2xl font-bold text-foreground">
            {doc.title || "Untitled Document"}
          </h1>
          {doc.entry_date_filed && (
            <p className="mt-1 text-sm text-muted-foreground">
              Filed: {formatDate(doc.entry_date_filed)}
            </p>
          )}
        </div>
        <div className="flex items-center gap-2">
          <a
            href={getDocumentDownloadUrl(id)}
            className="flex items-center gap-1.5 rounded border border-white/[0.06] bg-white/[0.02] px-3 py-1.5 text-xs text-muted-foreground transition-all duration-200 hover:border-teal-400/20 hover:text-foreground hover:bg-white/[0.04]"
          >
            <Download className="h-3.5 w-3.5" />
            Download
          </a>
        </div>
      </div>

      {/* PDF Viewer */}
      <div className="h-[calc(100vh-12rem)] rounded-lg border border-white/[0.06] overflow-hidden">
        <PDFViewer documentId={id} />
      </div>
    </div>
  );
}
