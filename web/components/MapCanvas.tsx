"use client";

import { useEffect, useRef } from "react";
import L from "leaflet";
import "leaflet/dist/leaflet.css";
import "leaflet.markercluster";
import "leaflet.markercluster/dist/MarkerCluster.css";
import "leaflet.markercluster/dist/MarkerCluster.Default.css";
import { cn } from "@/lib/utils";
import type { MapData } from "@/lib/types";
import { MarkerClusterGroup } from "leaflet.markercluster";

interface MapCanvasProps {
  data: MapData | null;
  isLoading?: boolean;
  onLocationClick?: (locationId: string, entityId: string) => void;
  className?: string;
}

// Fix leaflet default icon paths
const DefaultIcon = L.icon({
  iconUrl: "https://unpkg.com/leaflet@1.9.4/dist/images/marker-icon.png",
  iconRetinaUrl: "https://unpkg.com/leaflet@1.9.4/dist/images/marker-icon-2x.png",
  shadowUrl: "https://unpkg.com/leaflet@1.9.4/dist/images/marker-shadow.png",
  iconSize: [25, 41],
  iconAnchor: [12, 41],
  popupAnchor: [1, -34],
  shadowSize: [41, 41],
});

L.Marker.prototype.options.icon = DefaultIcon;

export default function MapCanvas({
  data,
  isLoading,
  onLocationClick,
  className,
}: MapCanvasProps) {
  const containerRef = useRef<HTMLDivElement>(null);
  const mapRef = useRef<L.Map | null>(null);
  const clusterRef = useRef<MarkerClusterGroup | null>(null);

  useEffect(() => {
    if (!containerRef.current) return;

    if (!mapRef.current) {
      const map = L.map(containerRef.current, {
        center: [25, -70], // Caribbean center
        zoom: 4,
        zoomControl: true,
      });

      L.tileLayer("https://{s}.basemaps.cartocdn.com/dark_all/{z}/{x}/{y}{r}.png", {
        attribution: '&copy; <a href="https://carto.com/">CARTO</a>',
        maxZoom: 18,
      }).addTo(map);

      const cluster = new MarkerClusterGroup({
        spiderfyOnMaxZoom: true,
        showCoverageOnHover: false,
        maxClusterRadius: 50,
        iconCreateFunction: (cluster: { getChildCount: () => number }) => {
          const count = cluster.getChildCount();
          return L.divIcon({
            html: `<div class="flex items-center justify-center rounded-full bg-teal-400/20 border border-teal-400/50 text-teal-400 font-mono text-xs" style="width:36px;height:36px">${count}</div>`,
            className: "",
            iconSize: [36, 36],
          });
        },
      });

      cluster.addTo(map);
      clusterRef.current = cluster;
      mapRef.current = map;
    }

    // Update markers when data changes
    if (data && clusterRef.current) {
      clusterRef.current.clearLayers();

      data.locations.forEach((location) => {
        const marker = L.marker([location.lat, location.lng]);
        marker.bindPopup(`
          <div class="text-xs">
            <strong>${location.name}</strong><br/>
            ${location.event_count} event${location.event_count !== 1 ? "s" : ""}
          </div>
        `);
        marker.on("click", () => {
          onLocationClick?.(location.id, location.entity_id);
        });
        clusterRef.current!.addLayer(marker);
      });

      if (data.locations.length > 0) {
        const bounds = L.latLngBounds(
          data.locations.map((l) => [l.lat, l.lng])
        );
        mapRef.current.fitBounds(bounds, { padding: [40, 40] });
      }
    }

    return () => {
      // Cleanup only on unmount
    };
  }, [data, onLocationClick]);

  // Invalidate size on visibility changes
  useEffect(() => {
    const observer = new ResizeObserver(() => {
      mapRef.current?.invalidateSize();
    });
    if (containerRef.current) {
      observer.observe(containerRef.current);
    }
    return () => observer.disconnect();
  }, []);

  return (
    <div className={cn("relative h-full w-full", className)}>
      {isLoading && (
        <div className="absolute inset-0 z-[1000] flex items-center justify-center bg-background/80">
          <div className="text-sm text-muted-foreground">Loading map...</div>
        </div>
      )}
      <div ref={containerRef} className="h-full w-full" />
    </div>
  );
}
