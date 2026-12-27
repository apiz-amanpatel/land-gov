"use client";

import { useEffect, useMemo, useState } from "react";
import { useTheme } from "@/components/ThemeProvider";
import DeckGL from "@deck.gl/react";
import { GeoJsonLayer } from "@deck.gl/layers";
import Map, { AttributionControl } from "react-map-gl/maplibre";
import type { StyleSpecification } from "maplibre-gl";
import "maplibre-gl/dist/maplibre-gl.css";
import type {
  ColorMetric,
  ParcelFeature,
  ParcelFeatureCollection,
} from "@/lib/types";

export type BasemapId = "street" | "light" | "dark" | "satellite";

interface ParcelMapProps {
  data: ParcelFeatureCollection | null;
  layersData?: Record<string, GeoJSON.FeatureCollection | null>;
  visibleLayers?: Record<string, boolean>;
  layerOpacity?: number;
  colorMetric?: ColorMetric;
  extrude3D?: boolean;
  selectedUlpins: string[];
  onToggleSelect: (ulpin: string) => void;
  onInspect?: (feature: ParcelFeature) => void;
  onHoverCoords?: (coords: { lon: number; lat: number } | null) => void;
}

const INITIAL_VIEW_STATE = {
  longitude: 75.802,
  latitude: 22.641,
  zoom: 14.2,
  pitch: 0,
  bearing: 0,
};

const STREET_STYLE: StyleSpecification = {
  version: 8,
  sources: {
    osm: {
      type: "raster",
      tiles: ["https://tile.openstreetmap.org/{z}/{x}/{y}.png"],
      tileSize: 256,
      attribution: "&copy; OpenStreetMap contributors",
    },
  },
  layers: [{ id: "osm-street", type: "raster", source: "osm", minzoom: 0, maxzoom: 19 }],
};

const LIGHT_STYLE: StyleSpecification = {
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
      id: "osm-light",
      type: "raster",
      source: "osm",
      minzoom: 0,
      maxzoom: 19,
      paint: { "raster-saturation": -0.85, "raster-brightness-min": 0.25, "raster-contrast": -0.1 },
    },
  ],
};

const DARK_STYLE: StyleSpecification = {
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
      id: "osm-dark",
      type: "raster",
      source: "osm",
      minzoom: 0,
      maxzoom: 19,
      paint: { "raster-saturation": -0.9, "raster-brightness-max": 0.35, "raster-contrast": 0.25 },
    },
  ],
};

const SATELLITE_STYLE: StyleSpecification = {
  version: 8,
  sources: {
    esri: {
      type: "raster",
      tiles: [
        "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}",
      ],
      tileSize: 256,
      attribution: "Tiles &copy; Esri &mdash; Source: Esri, Maxar, Earthstar Geographics",
    },
  },
  layers: [{ id: "esri-satellite", type: "raster", source: "esri", minzoom: 0, maxzoom: 19 }],
};

const BASEMAPS: Record<BasemapId, { label: string; style: StyleSpecification }> = {
  street: { label: "Street", style: STREET_STYLE },
  light: { label: "Light", style: LIGHT_STYLE },
  dark: { label: "Dark", style: DARK_STYLE },
  satellite: { label: "Satellite", style: SATELLITE_STYLE },
};

const LAND_USE_COLORS: Record<string, [number, number, number]> = {
  AGRICULTURAL: [74, 124, 89],
  PERI_URBAN: [166, 138, 100],
  RESIDENTIAL: [120, 130, 145],
  COMMERCIAL: [138, 120, 125],
  FOREST_BUFFER: [58, 95, 74],
};

function viridisRGBA(t: number, alpha: number): [number, number, number, number] {
  const clamped = Math.max(0, Math.min(1, t));
  const r = Math.round(68 + clamped * 185);
  const g = Math.round(1 + clamped * 210);
  const b = Math.round(84 + (1 - Math.abs(clamped - 0.5) * 2) * 110);
  return [r, g, b, alpha];
}

export default function ParcelMap({
  data,
  layersData,
  visibleLayers,
  layerOpacity = 0.34,
  colorMetric = "dispute",
  extrude3D = false,
  selectedUlpins,
  onToggleSelect,
  onInspect,
  onHoverCoords,
}: ParcelMapProps) {
  const { theme } = useTheme();
  const [basemap, setBasemap] = useState<BasemapId>(
    theme === "dark" ? "dark" : "street"
  );
  const [basemapOverride, setBasemapOverride] = useState(false);

  useEffect(() => {
    if (!basemapOverride) {
      setBasemap(theme === "dark" ? "dark" : "street");
    }
  }, [theme, basemapOverride]);
  const selectedSet = useMemo(() => new Set(selectedUlpins), [selectedUlpins]);
  const alpha = Math.round(Math.max(0.15, Math.min(0.98, layerOpacity)) * 255);

  const layers = useMemo(() => {
    const out = [];

    if (layersData && visibleLayers) {
      if (visibleLayers.VILLAGE_BOUNDARY && layersData.VILLAGE_BOUNDARY) {
        out.push(
          new GeoJsonLayer({
            id: "layer-village",
            data: layersData.VILLAGE_BOUNDARY,
            stroked: true,
            filled: false,
            lineWidthMinPixels: 2,
            getLineColor: [37, 99, 235, 220],
          })
        );
      }
      if (visibleLayers.ROAD && layersData.ROAD) {
        out.push(
          new GeoJsonLayer({
            id: "layer-road",
            data: layersData.ROAD,
            stroked: true,
            filled: false,
            lineWidthMinPixels: 2,
            getLineColor: [245, 158, 11, 210],
          })
        );
      }
      if (visibleLayers.CANAL && layersData.CANAL) {
        out.push(
          new GeoJsonLayer({
            id: "layer-canal",
            data: layersData.CANAL,
            stroked: true,
            filled: false,
            lineWidthMinPixels: 2,
            getLineColor: [6, 182, 212, 220],
          })
        );
      }
      if (visibleLayers.WATER_BODY && layersData.WATER_BODY) {
        out.push(
          new GeoJsonLayer({
            id: "layer-water",
            data: layersData.WATER_BODY,
            stroked: true,
            filled: true,
            getFillColor: [14, 165, 233, 120],
            getLineColor: [2, 132, 199, 220],
          })
        );
      }
      if (visibleLayers.PUBLIC_FACILITY && layersData.PUBLIC_FACILITY) {
        out.push(
          new GeoJsonLayer({
            id: "layer-facility",
            data: layersData.PUBLIC_FACILITY,
            pointRadiusMinPixels: 5,
            filled: true,
            getFillColor: [147, 51, 234, 220],
          })
        );
      }
    }

    if (data) {
      out.push(
        new GeoJsonLayer<ParcelFeature["properties"]>({
          id: "parcels-layer",
          data: data as unknown as GeoJSON.FeatureCollection,
          pickable: true,
          stroked: true,
          filled: true,
          extruded: extrude3D,
          wireframe: extrude3D,
          lineWidthMinPixels: 1,
          getElevation: (feature) => {
            if (!extrude3D) return 0;
            const props = feature.properties as ParcelFeature["properties"];
            if (props.dispute_flag === undefined) return 10;
            const pending = props.pending_cases ?? 0;
            const area = Math.max(Number(props.area_hectares) || 0.1, 0.01);
            const dhi =
              props.dhi_score ??
              0.5 * (pending / area) +
                0.3 * (props.cadastral_verified ? 0 : 1) +
                0.2 * Math.log(1 + (props.owner_count || 1));
            return Math.min(280, Math.max(15, dhi * 95));
          },
          getFillColor: (feature) => {
            const props = feature.properties as ParcelFeature["properties"];
            if (colorMetric === "land_use") {
              const rgb = LAND_USE_COLORS[props.land_use] ?? [100, 116, 139];
              return [rgb[0], rgb[1], rgb[2], alpha];
            }
            if (colorMetric === "verification") {
              return props.cadastral_verified
                ? [0, 158, 115, alpha]
                : [213, 94, 0, alpha];
            }
            if (colorMetric === "circle_rate") {
              const v = (props.circle_rate_var_pct ?? 15) / 70;
              return viridisRGBA(v, alpha);
            }
            if (colorMetric === "diversion") {
              const v = props.diversion_prob ?? (props.ndvi_degradation ?? 0.2) * 2.1;
              return viridisRGBA(v, alpha);
            }
            if (colorMetric === "dhi") {
              if (props.dispute_flag === undefined) return [148, 163, 184, alpha];
              const pending = props.pending_cases ?? 0;
              const area = Math.max(Number(props.area_hectares) || 0.1, 0.01);
              const dhi =
                props.dhi_score ??
                0.5 * (pending / area) +
                  0.3 * (props.cadastral_verified ? 0 : 1) +
                  0.2 * Math.log(1 + (props.owner_count || 1));
              return viridisRGBA(Math.min(1, dhi / 1.8), alpha);
            }
            // Default: dispute (role-masked)
            if (props.dispute_flag === undefined) return [148, 163, 184, alpha];
            return props.dispute_flag ? [213, 94, 0, alpha] : [0, 158, 115, alpha];
          },
          getLineColor: (feature) => {
            const props = feature.properties as ParcelFeature["properties"];
            return selectedSet.has(props.ulpin)
              ? [37, 99, 235, 255]
              : [71, 85, 105, 175];
          },
          onClick: (info) => {
            const obj = info.object as ParcelFeature | undefined;
            if (obj?.properties?.ulpin) {
              onToggleSelect(obj.properties.ulpin);
              onInspect?.(obj);
            }
          },
          updateTriggers: {
            getFillColor: [colorMetric, alpha, selectedUlpins.join(",")],
            getLineColor: [selectedUlpins.join(",")],
            getElevation: [extrude3D],
          },
        })
      );
    }

    return out;
  }, [
    data,
    layersData,
    visibleLayers,
    alpha,
    colorMetric,
    extrude3D,
    selectedSet,
    selectedUlpins,
    onToggleSelect,
    onInspect,
  ]);

  return (
    <div className="relative h-full min-h-[560px] w-full overflow-hidden rounded-xl border border-slate-200 bg-slate-100 dark:border-slate-800 dark:bg-slate-900">
      <DeckGL
        initialViewState={INITIAL_VIEW_STATE}
        controller={true}
        layers={layers}
        onHover={(info) => {
          if (info.coordinate) {
            onHoverCoords?.({
              lon: Number(info.coordinate[0].toFixed(5)),
              lat: Number(info.coordinate[1].toFixed(5)),
            });
          } else {
            onHoverCoords?.(null);
          }
        }}
        getTooltip={({ object }) => {
          const feat = object as ParcelFeature | undefined;
          if (!feat?.properties) return null;
          const p = feat.properties;
          const disputeLine =
            p.dispute_flag === undefined
              ? "Dispute data: hidden for your role"
              : `Disputed: ${p.dispute_flag ? "Yes" : "No"} (Pending: ${p.pending_cases ?? 0})`;
          return `${p.label ? `Parcel ${p.label} — ` : ""}${p.ulpin}\n${p.village} • ${p.land_use} (${p.area_hectares} ha)\n${disputeLine}`;
        }}
      >
        <Map reuseMaps mapStyle={BASEMAPS[basemap].style} attributionControl={false}>
          <AttributionControl position="bottom-right" compact={false} />
        </Map>
      </DeckGL>

      {/* Basemap Switcher */}
      <div className="absolute right-3 top-3 flex overflow-hidden rounded-lg border border-slate-200 bg-white/95 text-xs shadow dark:border-slate-700 dark:bg-slate-900/95">
        {(Object.keys(BASEMAPS) as BasemapId[]).map((id) => (
          <button
            key={id}
            type="button"
            onClick={() => {
              setBasemapOverride(true);
              setBasemap(id);
            }}
            className={`px-2.5 py-1.5 font-medium transition-colors ${
              basemap === id
                ? "bg-blue-600 text-white"
                : "text-slate-700 hover:bg-slate-50 dark:text-slate-200 dark:hover:bg-slate-800"
            }`}
          >
            {BASEMAPS[id].label}
          </button>
        ))}
      </div>

      {/* Legend */}
      <div className="pointer-events-none absolute bottom-3 left-3 flex flex-wrap gap-3 rounded-lg bg-white/95 px-3 py-1.5 text-xs text-slate-700 shadow dark:bg-slate-900/95 dark:text-slate-200">
        {colorMetric === "land_use" ? (
          Object.entries(LAND_USE_COLORS).map(([k, rgb]) => (
            <span key={k} className="flex items-center gap-1.5">
              <span
                className="h-2.5 w-2.5 rounded-sm"
                style={{ backgroundColor: `rgb(${rgb.join(",")})` }}
              />
              {k}
            </span>
          ))
        ) : colorMetric === "verification" ? (
          <>
            <span className="flex items-center gap-1.5">
              <span className="h-2.5 w-2.5 rounded-sm bg-[#009e73]" /> Verified
            </span>
            <span className="flex items-center gap-1.5">
              <span className="h-2.5 w-2.5 rounded-sm bg-[#d55e00]" /> Unverified
            </span>
          </>
        ) : colorMetric === "dhi" || colorMetric === "diversion" || colorMetric === "circle_rate" ? (
          <span className="flex items-center gap-2">
            <span>Low</span>
            <span className="h-2.5 w-24 rounded-sm bg-gradient-to-r from-[#440154] via-[#21918c] to-[#fde725]" />
            <span>High ({colorMetric.replace("_", " ")})</span>
          </span>
        ) : (
          <>
            <span className="flex items-center gap-1.5">
              <span className="h-2.5 w-2.5 rounded-sm bg-[#d55e00]" /> Disputed
            </span>
            <span className="flex items-center gap-1.5">
              <span className="h-2.5 w-2.5 rounded-sm bg-[#009e73]" /> Clear
            </span>
            <span className="flex items-center gap-1.5">
              <span className="h-2.5 w-2.5 rounded-sm bg-slate-400" /> Role-Masked
            </span>
          </>
        )}
      </div>
    </div>
  );
}
