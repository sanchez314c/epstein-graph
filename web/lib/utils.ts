import { clsx, type ClassValue } from "clsx";
import { twMerge } from "tailwind-merge";
import type { GraphData, GraphNode, GraphEdge, Edge } from "./types";

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}

export function slugify(text: string): string {
  return text
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-|-$/g, "");
}

export function formatDate(date: string | null | undefined): string {
  if (!date) return "Unknown date";
  return new Date(date).toLocaleDateString("en-US", {
    year: "numeric",
    month: "long",
    day: "numeric",
  });
}

export function formatShortDate(date: string | null | undefined): string {
  if (!date) return "";
  return new Date(date).toLocaleDateString("en-US", {
    year: "numeric",
    month: "short",
    day: "numeric",
  });
}

export function confidenceLabel(confidence: number): string {
  if (confidence >= 0.9) return "High";
  if (confidence >= 0.6) return "Medium";
  return "Low";
}

export function confidenceColor(confidence: number): string {
  if (confidence >= 0.9) return "text-teal-400";
  if (confidence >= 0.6) return "text-yellow-400";
  return "text-red-400";
}

export function derivationLabel(derivation: string): string {
  const labels: Record<string, string> = {
    direct_quote: "Direct Quote",
    co_occurrence_inferred: "Co-occurrence Inferred",
    gnn_predicted: "GNN Predicted",
    ai_hypothesis: "AI Hypothesis",
  };
  return labels[derivation] || derivation;
}

export function derivationBadgeColor(derivation: string): string {
  const colors: Record<string, string> = {
    direct_quote: "bg-teal-600/20 text-teal-400",
    co_occurrence_inferred: "bg-yellow-600/20 text-yellow-400",
    gnn_predicted: "bg-purple-600/20 text-purple-400",
    ai_hypothesis: "bg-blue-600/20 text-blue-400",
  };
  return colors[derivation] || "bg-neutral-600/20 text-neutral-400";
}

export function entityTypePath(type: string): string {
  const paths: Record<string, string> = {
    person: "/person",
    organization: "/org",
    place: "/place",
    event: "/event",
  };
  return paths[type] || "/person";
}

export function entityTypeName(type: string): string {
  const names: Record<string, string> = {
    person: "Person",
    organization: "Organization",
    place: "Place",
    aircraft: "Aircraft",
    shell_company: "Shell Company",
    event: "Event",
    document: "Document",
  };
  return names[type] || type;
}

export function transformGraphForCytoscape(
  data: GraphData
): { nodes: cytoscape.ElementDefinition[]; edges: cytoscape.ElementDefinition[] } {
  const nodeColors: Record<string, string> = {
    person: "#2dd4bf",
    organization: "#818cf8",
    place: "#fb923c",
    aircraft: "#f472b6",
    shell_company: "#a78bfa",
    event: "#fbbf24",
    document: "#94a3b8",
  };

  const nodes = data.nodes.map((n: GraphNode) => ({
    data: {
      id: n.id,
      label: n.label,
      type: n.type,
      slug: n.slug,
    },
    style: {
      "background-color": nodeColors[n.type] || "#6b7280",
    },
  }));

  const edges = data.edges.map((e: GraphEdge) => ({
    data: {
      id: e.id,
      source: e.source,
      target: e.target,
      label: e.label || e.edge_type || "",
      confidence: e.confidence,
      derivation: e.derivation,
    },
  }));

  return { nodes, edges };
}

export function edgeToGraphEdge(
  edge: Edge,
  srcEntity: { id: string; canonical_name: string; slug: string; type: string },
  dstEntity: { id: string; canonical_name: string; slug: string; type: string }
): GraphData {
  return {
    nodes: [
      {
        id: srcEntity.id,
        label: srcEntity.canonical_name,
        type: srcEntity.type as GraphData["nodes"][0]["type"],
        slug: srcEntity.slug,
      },
      {
        id: dstEntity.id,
        label: dstEntity.canonical_name,
        type: dstEntity.type as GraphData["nodes"][0]["type"],
        slug: dstEntity.slug,
      },
    ],
    edges: [
      {
        id: edge.id,
        source: edge.src,
        target: edge.dst,
        edge_type: edge.edge_type,
        label: edge.edge_type,
        confidence: edge.confidence,
        derivation: edge.derivation as GraphData["edges"][0]["derivation"],
      },
    ],
  };
}

export function truncateText(text: string, maxLength: number): string {
  if (text.length <= maxLength) return text;
  return text.slice(0, maxLength - 3) + "...";
}

export function formatNumber(num: number): string {
  return new Intl.NumberFormat("en-US").format(num);
}
