"use client";

import { useEffect, useRef } from "react";
import { Timeline } from "vis-timeline";
import { DataSet } from "vis-data";
import { cn } from "@/lib/utils";
import type { TimelineData } from "@/lib/types";

interface TimelineViewProps {
  data: TimelineData | null;
  isLoading?: boolean;
  onEventClick?: (eventId: string) => void;
  className?: string;
}

export default function TimelineView({
  data,
  isLoading,
  onEventClick,
  className,
}: TimelineViewProps) {
  const containerRef = useRef<HTMLDivElement>(null);
  const timelineRef = useRef<Timeline | null>(null);

  useEffect(() => {
    if (!containerRef.current || !data) return;

    // Destroy existing
    if (timelineRef.current) {
      try { timelineRef.current.destroy(); } catch {}
      timelineRef.current = null;
    }

    const items = new DataSet(
      data.events.map((event) => ({
        id: event.id,
        content: event.content,
        start: event.start,
        end: event.end,
        group: event.group,
        type: event.type || "box",
        className: event.className,
      }))
    );

    const container = containerRef.current;
    const height = container.offsetHeight || container.parentElement?.offsetHeight || 600;

    const options = {
      height: Math.max(height, 400),
      margin: { item: 10 },
      stack: true,
      verticalScroll: true,
      zoomMin: 1000 * 60 * 60 * 24, // 1 day min zoom
      zoomMax: 1000 * 60 * 60 * 24 * 365 * 50, // 50 years max zoom
      orientation: { axis: "bottom" },
      showCurrentTime: false,
      maxHeight: 800,
      format: {
        minorLabels: {
          millisecond: "SSS",
          second: "s",
          minute: "HH:mm",
          hour: "HH:mm",
          weekday: "ddd D",
          day: "D",
          week: "w",
          month: "MMM",
          year: "YYYY",
        },
        majorLabels: {
          millisecond: "HH:mm:ss",
          second: "D MMMM HH:mm",
          minute: "ddd D MMMM",
          hour: "ddd D MMMM",
          weekday: "MMMM YYYY",
          day: "MMMM YYYY",
          week: "MMMM YYYY",
          month: "YYYY",
          year: "",
        },
      },
    };

    const timeline = new Timeline(containerRef.current, items, options);

    timeline.on("select", (properties: Record<string, unknown>) => {
      const items = properties.items as string[];
      if (items && items.length > 0) {
        onEventClick?.(items[0]);
      }
    });

    timelineRef.current = timeline;

    return () => {
      try { timeline.destroy(); } catch {}
      timelineRef.current = null;
    };
  }, [data, onEventClick]);

  return (
    <div className={cn("relative h-full w-full", className)}>
      {isLoading && (
        <div className="absolute inset-0 z-10 flex items-center justify-center bg-background/80">
          <div className="text-sm text-muted-foreground">Loading timeline...</div>
        </div>
      )}
      <div ref={containerRef} className="h-full w-full" />
    </div>
  );
}
