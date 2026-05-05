"use client";

import { useEffect, useRef, useCallback, useState } from "react";
import ForceGraph3D from "react-force-graph-3d";
import SpriteText from "three-spritetext";
import { cn } from "@/lib/utils";
import type { GraphData } from "@/lib/types";

interface GraphCanvasProps {
  data: GraphData | null;
  isLoading?: boolean;
  onNodeClick?: (nodeId: string, slug: string, type: string) => void;
  onEdgeClick?: (edgeId: string) => void;
  className?: string;
}

const NODE_COLORS: Record<string, string> = {
  person: "#2dd4bf",
  organization: "#818cf8",
  place: "#fb923c",
  aircraft: "#f472b6",
  shell_company: "#a78bfa",
  event: "#fbbf24",
  document: "#94a3b8",
};

interface ForceNode {
  id: string;
  name: string;
  type: string;
  slug: string;
  color: string;
  val: number;
}

interface ForceLink {
  source: string;
  target: string;
  label: string;
  confidence: number;
  color: string;
}

function transformToForceGraph(data: GraphData): {
  nodes: ForceNode[];
  links: ForceLink[];
} {
  const nodeIds = new Set(data.nodes.map((n) => n.id));

  const links = data.edges
    .filter((e) => nodeIds.has(e.source) && nodeIds.has(e.target))
    .map((e) => ({
      source: e.source,
      target: e.target,
      label: e.label || (e as Record<string, unknown>).edge_type as string || "",
      confidence: e.confidence,
      color:
        e.confidence >= 0.8
          ? "rgba(45, 212, 191, 0.6)"
          : "rgba(64, 64, 64, 0.3)",
    }));

  const edgeCounts = new Map<string, number>();
  for (const e of data.edges) {
    edgeCounts.set(e.source, (edgeCounts.get(e.source) || 0) + 1);
    edgeCounts.set(e.target, (edgeCounts.get(e.target) || 0) + 1);
  }

  const nodes = data.nodes.map((n) => ({
    id: n.id,
    name: n.label,
    type: n.type,
    slug: n.slug || "",
    color: NODE_COLORS[n.type] || "#6b7280",
    val: Math.max(1, Math.log2((edgeCounts.get(n.id) || 1) + 1)),
  }));

  return { nodes, links };
}

export default function GraphCanvas({
  data,
  isLoading,
  onNodeClick,
  className,
}: GraphCanvasProps) {
  const containerRef = useRef<HTMLDivElement>(null);
  const callbacksRef = useRef({ onNodeClick });
  callbacksRef.current = { onNodeClick };

  const graphData = data && data.nodes.length > 0 ? transformToForceGraph(data) : null;

  const handleNodeClick = useCallback((node: ForceNode) => {
    callbacksRef.current.onNodeClick?.(node.id, node.slug, node.type);
  }, []);

  const [dimensions, setDimensions] = useState({ width: 800, height: 600 });

  useEffect(() => {
    const update = () => {
      if (containerRef.current) {
        setDimensions({
          width: containerRef.current.offsetWidth,
          height: containerRef.current.offsetHeight,
        });
      }
    };
    update();
    window.addEventListener("resize", update);
    return () => window.removeEventListener("resize", update);
  }, []);

  return (
    <div ref={containerRef} className={cn("relative h-full w-full", className)}>
      {isLoading && (
        <div className="absolute inset-0 z-10 flex items-center justify-center bg-background/80">
          <div className="text-sm text-muted-foreground">Loading graph...</div>
        </div>
      )}
      <div className="absolute bottom-4 left-4 z-20 rounded-lg border border-border bg-black/70 px-4 py-3 text-xs text-muted-foreground backdrop-blur-sm">
        <div className="mb-1.5 font-medium text-foreground">Controls</div>
        <div className="space-y-0.5">
          <div><span className="font-mono text-teal-400">Left-click + drag</span> Rotate</div>
          <div><span className="font-mono text-teal-400">Right-click + drag</span> Pan</div>
          <div><span className="font-mono text-teal-400">Scroll wheel</span> Zoom / fly through</div>
          <div><span className="font-mono text-teal-400">Click node</span> View entity</div>
        </div>
        <div className="mt-2 mb-1 font-medium text-foreground">Legend</div>
        <div className="space-y-0.5">
          <div><span className="inline-block h-2 w-2 rounded-full bg-[#2dd4bf] mr-1.5" />People</div>
          <div><span className="inline-block h-2 w-2 rounded-full bg-[#818cf8] mr-1.5" />Organizations</div>
          <div><span className="inline-block h-2 w-2 rounded-full bg-[#fb923c] mr-1.5" />Places</div>
          <div><span className="inline-block h-2 w-2 rounded-full bg-[#f472b6] mr-1.5" />Aircraft</div>
          <div><span className="inline-block h-2 w-2 rounded-full bg-[#a78bfa] mr-1.5" />Shell Companies</div>
        </div>
      </div>
      {graphData && (
        <ForceGraph3D
          graphData={graphData}
          width={dimensions.width}
          height={dimensions.height}
          backgroundColor="#0a0a0a"
          nodeThreeObject={(node: ForceNode) => {
            const sprite = new SpriteText(node.name);
            sprite.color = node.color;
            sprite.textHeight = Math.max(2, node.val * 0.8);
            sprite.backgroundColor = "rgba(0,0,0,0.6)";
            sprite.padding = 1.5;
            sprite.borderRadius = 2;
            return sprite;
          }}
          nodeThreeObjectExtend={false}
          linkColor={(link: ForceLink) => link.color}
          linkWidth={(link: ForceLink) => (link.confidence >= 0.8 ? 2 : 0.5)}
          linkOpacity={0.6}
          linkDirectionalArrowLength={3}
          linkDirectionalArrowRelPos={1}
          onNodeClick={handleNodeClick}
          enableNodeDrag
          enableNavigationControls
          showNavInfo={false}
        />
      )}
    </div>
  );
}
