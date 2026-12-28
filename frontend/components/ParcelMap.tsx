"use client";

import { useEffect, useRef, useState } from "react";
import maplibregl from "maplibre-gl";
import "maplibre-gl/dist/maplibre-gl.css";
import type {
  ColorMetric,
  DrawMode,
  DrawnShape,
  ParcelFeature,
  ParcelFeatureCollection,
} from "@/lib/types";

export interface ParcelMapProps {
  data: ParcelFeatureCollection | null;
  layersData?: Record<string, GeoJSON.FeatureCollection | null | undefined>;
  visibleLayers?: Record<string, boolean>;
  layerOpacity?: number;
  colorMetric?: ColorMetric;
  extrude3D?: boolean;
  selectedUlpins?: string[];
  onToggleSelect?: (ulpin: string) => void;
  onInspect?: (feature: ParcelFeature) => void;
  onHoverCoords?: (coords: { lon: number; lat: number } | null) => void;
  drawMode?: DrawMode;
  draftPoints?: [number, number][];
  drawnShapes?: DrawnShape[];
  onMapClick?: (lngLat: [number, number]) => void;
  focusFeature?: ParcelFeature | null;
}

type BasemapId = "street" | "light" | "dark" | "satellite";

const BASEMAPS: Record<BasemapId, { label: string; tiles: string[]; attribution: string }> = {
  street: {
    label: "Street",
    tiles: ["https://tile.openstreetmap.org/{z}/{x}/{y}.png"],
    attribution: "© OpenStreetMap contributors",
  },
  light: {
    label: "Light",
    tiles: ["https://a.basemaps.cartocdn.com/light_all/{z}/{x}/{y}.png"],
    attribution: "© OpenStreetMap contributors © CARTO",
  },
  dark: {
    label: "Dark",
    tiles: ["https://a.basemaps.cartocdn.com/dark_all/{z}/{x}/{y}.png"],
    attribution: "© OpenStreetMap contributors © CARTO",
  },
  satellite: {
    label: "Satellite",
    tiles: [
      "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}",
    ],
    attribution: "Tiles © Esri — World Imagery",
  },
};

const EMPTY_FC: GeoJSON.FeatureCollection = {
  type: "FeatureCollection",
  features: [],
};

function buildOverlayGeoJson(
  layersData?: Record<string, GeoJSON.FeatureCollection | null | undefined>,
  visibleLayers?: Record<string, boolean>
): GeoJSON.FeatureCollection {
  if (!layersData) return EMPTY_FC;
  const features: GeoJSON.Feature[] = [];
  for (const [key, fc] of Object.entries(layersData)) {
    if (!fc || !Array.isArray(fc.features)) continue;
    if (visibleLayers && visibleLayers[key] === false) continue;
    for (const f of fc.features) {
      if (!f || !f.geometry) continue;
      features.push({
        ...f,
        properties: { ...(f.properties || {}), _layerKey: key },
      });
    }
  }
  return { type: "FeatureCollection", features };
}

function buildDrawGeoJson(
  drawMode: DrawMode,
  draftPoints: [number, number][],
  drawnShapes: DrawnShape[]
): GeoJSON.FeatureCollection {
  const features: GeoJSON.Feature[] = [];

  for (const sh of drawnShapes) {
    if (sh.coordinates.length < 2) continue;
    const isPoly =
      sh.mode === "polygon" || sh.mode === "rectangle" || sh.mode === "measure";
    if (isPoly && sh.coordinates.length >= 3) {
      const ring = [...sh.coordinates, sh.coordinates[0]];
      features.push({
        type: "Feature",
        properties: { kind: "saved", mode: sh.mode },
        geometry: { type: "Polygon", coordinates: [ring] },
      });
    } else {
      features.push({
        type: "Feature",
        properties: { kind: "saved", mode: sh.mode },
        geometry: { type: "LineString", coordinates: sh.coordinates },
      });
    }
  }

  if (draftPoints.length > 0) {
    for (const pt of draftPoints) {
      features.push({
        type: "Feature",
        properties: { kind: "vertex" },
        geometry: { type: "Point", coordinates: pt },
      });
    }
    if (drawMode === "rectangle" && draftPoints.length >= 2) {
      const [a, b] = [draftPoints[0], draftPoints[1]];
      const ring = [a, [b[0], a[1]], b, [a[0], b[1]], a];
      features.push({
        type: "Feature",
        properties: { kind: "draft" },
        geometry: { type: "Polygon", coordinates: [ring] },
      });
    } else if (draftPoints.length >= 3 && (drawMode === "polygon" || drawMode === "measure")) {
      features.push({
        type: "Feature",
        properties: { kind: "draft" },
        geometry: { type: "Polygon", coordinates: [[...draftPoints, draftPoints[0]]] },
      });
    } else if (draftPoints.length >= 2) {
      features.push({
        type: "Feature",
        properties: { kind: "draft" },
        geometry: { type: "LineString", coordinates: draftPoints },
      });
    }
  }

  return { type: "FeatureCollection", features };
}

function getFillColorExpression(colorMetric: ColorMetric): maplibregl.ExpressionSpecification {
  if (colorMetric === "dispute" || colorMetric === "dhi") {
    return [
      "case",
      ["boolean", ["get", "dispute_flag"], false],
      "#e11d48",
      "#10b981",
    ];
  }
  if (colorMetric === "verification") {
    return [
      "case",
      ["boolean", ["get", "cadastral_verified"], false],
      "#10b981",
      "#f59e0b",
    ];
  }
  if (colorMetric === "diversion" || colorMetric === "circle_rate") {
    return [
      "match",
      ["get", "land_use"],
      "PERI_URBAN",
      "#f59e0b",
      "COMMERCIAL",
      "#ef4444",
      "RESIDENTIAL",
      "#6366f1",
      "#22c55e",
    ];
  }
  return [
    "match",
    ["get", "land_use"],
    "AGRICULTURAL",
    "#22c55e",
    "PERI_URBAN",
    "#f59e0b",
    "RESIDENTIAL",
    "#3b82f6",
    "COMMERCIAL",
    "#a855f7",
    "FOREST_BUFFER",
    "#0f766e",
    "#64748b",
  ];
}

export default function ParcelMap({
  data,
  layersData,
  visibleLayers,
  layerOpacity = 0.45,
  colorMetric = "land_use",
  selectedUlpins = [],
  onToggleSelect,
  onInspect,
  onHoverCoords,
  drawMode = "none",
  draftPoints = [],
  drawnShapes = [],
  onMapClick,
  focusFeature = null,
}: ParcelMapProps) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const mapRef = useRef<maplibregl.Map | null>(null);
  const [basemap, setBasemap] = useState<BasemapId>("street");
  const [showWorldCover, setShowWorldCover] = useState(false);
  const [showBhuvan, setShowBhuvan] = useState(false);
  const [mapReady, setMapReady] = useState(false);

  const drawModeRef = useRef(drawMode);
  const onMapClickRef = useRef(onMapClick);
  const onToggleSelectRef = useRef(onToggleSelect);
  const onInspectRef = useRef(onInspect);
  const onHoverCoordsRef = useRef(onHoverCoords);
  const dataRef = useRef(data);
  const layersDataRef = useRef(layersData);
  const visibleLayersRef = useRef(visibleLayers);

  drawModeRef.current = drawMode;
  onMapClickRef.current = onMapClick;
  onToggleSelectRef.current = onToggleSelect;
  onInspectRef.current = onInspect;
  onHoverCoordsRef.current = onHoverCoords;
  dataRef.current = data;
  layersDataRef.current = layersData;
  visibleLayersRef.current = visibleLayers;

  const clampedOpacity = Math.max(0.1, Math.min(0.95, layerOpacity));

  useEffect(() => {
    if (!containerRef.current) return;

    const bm = BASEMAPS[basemap];
    const map = new maplibregl.Map({
      container: containerRef.current,
      style: {
        version: 8,
        sources: {
          basemap: {
            type: "raster",
            tiles: bm.tiles,
            tileSize: 256,
            attribution: bm.attribution,
          },
        },
        layers: [{ id: "basemap-layer", type: "raster", source: "basemap" }],
      },
      center: [75.804, 22.642],
      zoom: 13.0,
    });

    map.addControl(new maplibregl.NavigationControl(), "bottom-right");

    map.on("load", () => {
      map.addSource("wms-worldcover", {
        type: "raster",
        tileSize: 256,
        attribution: "© ESA WorldCover 10m",
        tiles: [
          "https://services.terrascope.be/wms/v2?SERVICE=WMS&VERSION=1.1.1&REQUEST=GetMap&LAYERS=WORLDCOVER_2021_MAP&STYLES=&FORMAT=image/png&TRANSPARENT=true&SRS=EPSG:3857&WIDTH=256&HEIGHT=256&BBOX={bbox-epsg-3857}",
        ],
      });
      map.addLayer({
        id: "wms-worldcover-layer",
        type: "raster",
        source: "wms-worldcover",
        layout: { visibility: showWorldCover ? "visible" : "none" },
        paint: { "raster-opacity": 0.55 },
      });

      map.addSource("wms-bhuvan", {
        type: "raster",
        tileSize: 256,
        attribution: "© ISRO / NRSC Bhuvan",
        tiles: [
          "https://bhuvan-vec2.nrsc.gov.in/bhuvan/wms?SERVICE=WMS&VERSION=1.1.1&REQUEST=GetMap&LAYERS=lulc:MP_LULC50K_1516&STYLES=&FORMAT=image/png&TRANSPARENT=true&SRS=EPSG:3857&WIDTH=256&HEIGHT=256&BBOX={bbox-epsg-3857}",
        ],
      });
      map.addLayer({
        id: "wms-bhuvan-layer",
        type: "raster",
        source: "wms-bhuvan",
        layout: { visibility: showBhuvan ? "visible" : "none" },
        paint: { "raster-opacity": 0.55 },
      });

      map.addSource("parcels", {
        type: "geojson",
        data: (dataRef.current as unknown as GeoJSON.FeatureCollection) || EMPTY_FC,
      });

      map.addLayer({
        id: "parcels-fill",
        type: "fill",
        source: "parcels",
        paint: {
          "fill-color": getFillColorExpression(colorMetric),
          "fill-opacity": clampedOpacity,
        },
      });

      map.addLayer({
        id: "parcels-outline",
        type: "line",
        source: "parcels",
        paint: {
          "line-color": "#1e293b",
          "line-width": 1.25,
        },
      });

      map.addLayer({
        id: "parcels-selected",
        type: "line",
        source: "parcels",
        filter: ["in", ["get", "ulpin"], ["literal", selectedUlpins]],
        paint: {
          "line-color": "#2563eb",
          "line-width": 3.5,
        },
      });

      // Overlay context layers (OSM roads, canals, PARIVESH projects, analysis GeoJSON)
      map.addSource("context-overlays", {
        type: "geojson",
        data: buildOverlayGeoJson(layersDataRef.current, visibleLayersRef.current),
      });

      map.addLayer({
        id: "context-overlays-fill",
        type: "fill",
        source: "context-overlays",
        filter: ["==", ["geometry-type"], "Polygon"],
        paint: {
          "fill-color": "#0ea5e9",
          "fill-opacity": 0.25,
        },
      });

      map.addLayer({
        id: "context-overlays-line",
        type: "line",
        source: "context-overlays",
        filter: ["in", ["geometry-type"], ["literal", ["LineString", "MultiLineString", "Polygon"]]],
        paint: {
          "line-color": "#f59e0b",
          "line-width": 2,
        },
      });

      map.addLayer({
        id: "context-overlays-points",
        type: "circle",
        source: "context-overlays",
        filter: ["==", ["geometry-type"], "Point"],
        paint: {
          "circle-radius": 6,
          "circle-color": "#9333ea",
          "circle-stroke-color": "#ffffff",
          "circle-stroke-width": 1.5,
        },
      });

      // User interactive draw & measure layer
      map.addSource("user-draw", {
        type: "geojson",
        data: buildDrawGeoJson(drawModeRef.current, draftPoints, drawnShapes),
      });

      map.addLayer({
        id: "user-draw-fill",
        type: "fill",
        source: "user-draw",
        filter: ["==", ["geometry-type"], "Polygon"],
        paint: {
          "fill-color": "#2563eb",
          "fill-opacity": 0.25,
        },
      });

      map.addLayer({
        id: "user-draw-line",
        type: "line",
        source: "user-draw",
        paint: {
          "line-color": "#1d4ed8",
          "line-width": 2.5,
          "line-dasharray": [2, 1],
        },
      });

      map.addLayer({
        id: "user-draw-points",
        type: "circle",
        source: "user-draw",
        filter: ["==", ["geometry-type"], "Point"],
        paint: {
          "circle-radius": 5,
          "circle-color": "#2563eb",
          "circle-stroke-color": "#ffffff",
          "circle-stroke-width": 2,
        },
      });

      map.on("mousemove", (e) => {
        if (typeof onHoverCoordsRef.current === "function") {
          onHoverCoordsRef.current({
            lon: Number(e.lngLat.lng.toFixed(5)),
            lat: Number(e.lngLat.lat.toFixed(5)),
          });
        }
      });

      map.on("mouseleave", () => {
        if (typeof onHoverCoordsRef.current === "function") {
          onHoverCoordsRef.current(null);
        }
      });

      map.on("click", (e) => {
        if (drawModeRef.current !== "none") {
          if (typeof onMapClickRef.current === "function") {
            onMapClickRef.current([
              Number(e.lngLat.lng.toFixed(6)),
              Number(e.lngLat.lat.toFixed(6)),
            ]);
          }
          return;
        }

        const hits = map.queryRenderedFeatures(e.point, { layers: ["parcels-fill"] });
        if (hits.length > 0) {
          const hitUlpin = String(hits[0].properties?.ulpin || "");
          const matched = dataRef.current?.features.find(
            (f) => f.properties.ulpin === hitUlpin
          );
          if (matched) {
            if (hitUlpin && typeof onToggleSelectRef.current === "function") {
              onToggleSelectRef.current(hitUlpin);
            }
            if (typeof onInspectRef.current === "function") {
              onInspectRef.current(matched);
            }
          }
        }
      });

      map.on("mouseenter", "parcels-fill", () => {
        if (drawModeRef.current === "none") {
          map.getCanvas().style.cursor = "pointer";
        }
      });
      map.on("mouseleave", "parcels-fill", () => {
        map.getCanvas().style.cursor = drawModeRef.current !== "none" ? "crosshair" : "";
      });

      setMapReady(true);
    });

    mapRef.current = map;
    return () => {
      setMapReady(false);
      map.remove();
      mapRef.current = null;
    };
  }, [basemap]);

  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;
    map.getCanvas().style.cursor = drawMode !== "none" ? "crosshair" : "";
  }, [drawMode]);

  useEffect(() => {
    const map = mapRef.current;
    if (!map || !mapReady) return;
    const src = map.getSource("parcels") as maplibregl.GeoJSONSource | undefined;
    if (src) {
      src.setData((data as unknown as GeoJSON.FeatureCollection) || EMPTY_FC);
    }
  }, [data, mapReady]);

  useEffect(() => {
    const map = mapRef.current;
    if (!map || !mapReady) return;
    const src = map.getSource("context-overlays") as maplibregl.GeoJSONSource | undefined;
    if (src) {
      src.setData(buildOverlayGeoJson(layersData, visibleLayers));
    }
  }, [layersData, visibleLayers, mapReady]);

  useEffect(() => {
    const map = mapRef.current;
    if (!map || !mapReady) return;
    if (map.getLayer("parcels-fill")) {
      map.setPaintProperty("parcels-fill", "fill-color", getFillColorExpression(colorMetric));
      map.setPaintProperty("parcels-fill", "fill-opacity", clampedOpacity);
    }
    if (map.getLayer("parcels-selected")) {
      map.setFilter("parcels-selected", ["in", ["get", "ulpin"], ["literal", selectedUlpins]]);
    }
  }, [colorMetric, clampedOpacity, selectedUlpins, mapReady]);

  useEffect(() => {
    const map = mapRef.current;
    if (!map || !mapReady) return;
    const src = map.getSource("user-draw") as maplibregl.GeoJSONSource | undefined;
    if (src) {
      src.setData(buildDrawGeoJson(drawMode, draftPoints, drawnShapes));
    }
  }, [drawMode, draftPoints, drawnShapes, mapReady]);

  useEffect(() => {
    const map = mapRef.current;
    if (!map || !mapReady) return;
    if (map.getLayer("wms-worldcover-layer")) {
      map.setLayoutProperty("wms-worldcover-layer", "visibility", showWorldCover ? "visible" : "none");
    }
    if (map.getLayer("wms-bhuvan-layer")) {
      map.setLayoutProperty("wms-bhuvan-layer", "visibility", showBhuvan ? "visible" : "none");
    }
  }, [showWorldCover, showBhuvan, mapReady]);

  useEffect(() => {
    const map = mapRef.current;
    if (!map || !mapReady || !focusFeature?.geometry) return;
    const bounds = new maplibregl.LngLatBounds();
    const pairs = JSON.stringify(focusFeature.geometry).match(/\[-?\d+\.?\d*,-?\d+\.?\d*\]/g);
    if (!pairs || pairs.length === 0) return;
    for (const pair of pairs) {
      try {
        const [lng, lat] = JSON.parse(pair) as [number, number];
        bounds.extend([lng, lat]);
      } catch {
        // ignore malformed coordinate
      }
    }
    if (!bounds.isEmpty()) {
      map.fitBounds(bounds, { padding: 60, maxZoom: 18, duration: 500 });
    }
  }, [focusFeature, mapReady]);

  return (
    <div className="relative h-full min-h-[420px] w-full">
      <div ref={containerRef} className="h-full w-full" />

      <div className="absolute bottom-14 right-3 z-20 flex flex-col items-end gap-1.5">
        <div className="flex items-center gap-1 rounded-xl border border-slate-200 bg-white/95 p-1 text-[11px] shadow-sm backdrop-blur dark:border-slate-700 dark:bg-slate-900/95">
          <button
            type="button"
            onClick={() => setShowWorldCover((v) => !v)}
            className={`rounded-lg px-2 py-1 font-semibold transition ${
              showWorldCover
                ? "bg-emerald-600 text-white"
                : "text-slate-700 hover:bg-slate-100 dark:text-slate-200 dark:hover:bg-slate-800"
            }`}
          >
            ESA WorldCover 10m
          </button>
          <button
            type="button"
            onClick={() => setShowBhuvan((v) => !v)}
            className={`rounded-lg px-2 py-1 font-semibold transition ${
              showBhuvan
                ? "bg-teal-600 text-white"
                : "text-slate-700 hover:bg-slate-100 dark:text-slate-200 dark:hover:bg-slate-800"
            }`}
          >
            ISRO Bhuvan LULC
          </button>
        </div>
        <div className="flex items-center gap-1 rounded-xl border border-slate-200 bg-white/95 p-1 text-xs shadow-sm backdrop-blur dark:border-slate-700 dark:bg-slate-900/95">
          {(Object.keys(BASEMAPS) as BasemapId[]).map((id) => (
            <button
              key={id}
              type="button"
              onClick={() => setBasemap(id)}
              className={`rounded-lg px-2.5 py-1 font-semibold transition ${
                basemap === id
                  ? "bg-blue-600 text-white"
                  : "text-slate-700 hover:bg-slate-100 dark:text-slate-200 dark:hover:bg-slate-800"
              }`}
            >
              {BASEMAPS[id].label}
            </button>
          ))}
        </div>
      </div>

      <div className="absolute bottom-3 left-3 z-20 flex flex-wrap items-center gap-3 rounded-xl border border-slate-200 bg-white/95 px-3 py-1.5 text-[11px] font-medium text-slate-700 shadow-sm backdrop-blur dark:border-slate-700 dark:bg-slate-900/95 dark:text-slate-200">
        <span className="inline-flex items-center gap-1"><span className="h-2.5 w-2.5 rounded-full bg-green-500" /> AGRICULTURAL</span>
        <span className="inline-flex items-center gap-1"><span className="h-2.5 w-2.5 rounded-full bg-amber-500" /> PERI_URBAN</span>
        <span className="inline-flex items-center gap-1"><span className="h-2.5 w-2.5 rounded-full bg-blue-500" /> RESIDENTIAL</span>
        <span className="inline-flex items-center gap-1"><span className="h-2.5 w-2.5 rounded-full bg-purple-500" /> COMMERCIAL</span>
        <span className="inline-flex items-center gap-1"><span className="h-2.5 w-2.5 rounded-full bg-teal-700" /> FOREST_BUFFER</span>
      </div>
    </div>
  );
}
