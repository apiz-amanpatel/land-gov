"use client";

import { useEffect, useRef } from "react";
import Map, { AttributionControl, type MapRef } from "react-map-gl/maplibre";
import type { StyleSpecification } from "maplibre-gl";
import "maplibre-gl/dist/maplibre-gl.css";
import { useLanguage } from "@/components/LanguageProvider";

const PREVIEW_STYLE: StyleSpecification = {
  version: 8,
  sources: {
    osm: {
      type: "raster",
      tiles: ["https://tile.openstreetmap.org/{z}/{x}/{y}.png"],
      tileSize: 256,
      attribution: "&copy; OpenStreetMap contributors",
    },
  },
  layers: [
    {
      id: "osm-preview",
      type: "raster",
      source: "osm",
      minzoom: 0,
      maxzoom: 19,
    },
  ],
};

export default function LivePreviewMap() {
  const { t } = useLanguage();
  const containerRef = useRef<HTMLDivElement | null>(null);
  const mapRef = useRef<MapRef | null>(null);

  useEffect(() => {
    const el = containerRef.current;
    if (!el || typeof ResizeObserver === "undefined") return;
    const ro = new ResizeObserver(() => {
      mapRef.current?.resize();
    });
    ro.observe(el);
    return () => ro.disconnect();
  }, []);

  return (
    <div
      ref={containerRef}
      className="relative h-72 w-full overflow-hidden rounded-xl border border-slate-200 shadow-inner dark:border-slate-800 sm:h-80"
    >
      <Map
        ref={mapRef}
        onLoad={() => {
          mapRef.current?.resize();
        }}
        style={{ width: "100%", height: "100%" }}
        initialViewState={{
          longitude: 75.802,
          latitude: 22.641,
          zoom: 13.4,
        }}
        mapStyle={PREVIEW_STYLE}
        attributionControl={false}
      >
        <AttributionControl position="bottom-right" compact={true} />
      </Map>
      <div className="pointer-events-none absolute left-3 top-3 rounded-lg bg-white/95 px-2.5 py-1 text-xs font-medium text-slate-800 shadow dark:bg-[#1a1b1e]/95 dark:text-neutral-100">
        {t("Rau, Indore Corridor — Live Map Preview", "राऊ, इंदौर कॉरिडोर — लाइव मानचित्र")}
      </div>
    </div>
  );
}
