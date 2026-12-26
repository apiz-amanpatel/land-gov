"use client";

import { useMemo, useState } from "react";
import DeckGL from "@deck.gl/react";
import { GeoJsonLayer } from "@deck.gl/layers";
import Map from "react-map-gl/mapbox";
import "mapbox-gl/dist/mapbox-gl.css";
import type { ParcelFeature, ParcelFeatureCollection } from "@/lib/types";

interface ParcelMapProps {
  data: ParcelFeatureCollection | null;
  selectedUlpins: string[];
  onToggleSelect: (ulpin: string) => void;
  onInspect?: (feature: ParcelFeature) => void;
}

const INITIAL_VIEW_STATE = {
  longitude: 75.802,
  latitude: 22.641,
  zoom: 15.2,
  pitch: 0,
  bearing: 0,
};

const FREE_OSM_STYLE = {
  version: 8,
  sources: {
    "carto-voyager": {
      type: "raster",
      tiles: [
        "https://a.basemaps.cartocdn.com/rastertiles/voyager/{z}/{x}/{y}@2x.png",
        "https://b.basemaps.cartocdn.com/rastertiles/voyager/{z}/{x}/{y}@2x.png",
        "https://c.basemaps.cartocdn.com/rastertiles/voyager/{z}/{x}/{y}@2x.png",
      ],
      tileSize: 256,
      attribution: "&copy; OpenStreetMap contributors &copy; CARTO",
    },
  },
  layers: [
    {
      id: "carto-voyager-layer",
      type: "raster",
      source: "carto-voyager",
      minzoom: 0,
      maxzoom: 20,
    },
  ],
};

export default function ParcelMap({
  data,
  selectedUlpins,
  onToggleSelect,
  onInspect,
}: ParcelMapProps) {
  const mapboxToken = process.env.NEXT_PUBLIC_MAPBOX_TOKEN || "";
  const [mapFailed, setMapFailed] = useState(false);
  const selectedSet = useMemo(() => new Set(selectedUlpins), [selectedUlpins]);

  const layers = useMemo(() => {
    if (!data) return [];
    return [
      new GeoJsonLayer<ParcelFeature["properties"]>({
        id: "parcels-layer",
        data: data as unknown as GeoJSON.FeatureCollection,
        pickable: true,
        stroked: true,
        filled: true,
        lineWidthMinPixels: 2,
        getFillColor: (feature) => {
          const props = feature.properties as ParcelFeature["properties"];
          const isSelected = selectedSet.has(props.ulpin);
          if (props.dispute_flag === undefined) {
            return isSelected ? [71, 85, 105, 220] : [148, 163, 184, 165];
          }
          if (props.dispute_flag) {
            return isSelected ? [220, 38, 38, 225] : [239, 68, 68, 170];
          }
          return isSelected ? [22, 163, 74, 225] : [34, 197, 94, 165];
        },
        getLineColor: (feature) => {
          const props = feature.properties as ParcelFeature["properties"];
          return selectedSet.has(props.ulpin) ? [30, 64, 175, 255] : [15, 23, 42, 210];
        },
        onClick: (info) => {
          const obj = info.object as ParcelFeature | undefined;
          if (obj?.properties?.ulpin) {
            onToggleSelect(obj.properties.ulpin);
            onInspect?.(obj);
          }
        },
        updateTriggers: {
          getFillColor: [selectedUlpins.join(",")],
          getLineColor: [selectedUlpins.join(",")],
        },
      }),
    ];
  }, [data, selectedSet, selectedUlpins, onToggleSelect, onInspect]);

  return (
    <div className="relative h-[540px] w-full overflow-hidden rounded-lg border border-slate-200 bg-slate-100">
      <DeckGL
        initialViewState={INITIAL_VIEW_STATE}
        controller={true}
        layers={layers}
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
        {!mapFailed && (
          <Map
            mapboxAccessToken={mapboxToken || "pk.free-carto-raster-fallback"}
            mapStyle={
              mapboxToken
                ? "mapbox://styles/mapbox/light-v11"
                : (FREE_OSM_STYLE as unknown as string)
            }
            onError={() => setMapFailed(true)}
          />
        )}
      </DeckGL>

      <div className="pointer-events-none absolute bottom-3 left-3 flex gap-3 rounded-lg bg-white/95 px-3 py-1.5 text-xs text-slate-700 shadow">
        <span className="flex items-center gap-1.5">
          <span className="h-2.5 w-2.5 rounded-sm bg-red-500" /> Disputed
        </span>
        <span className="flex items-center gap-1.5">
          <span className="h-2.5 w-2.5 rounded-sm bg-green-500" /> Clear
        </span>
        <span className="flex items-center gap-1.5">
          <span className="h-2.5 w-2.5 rounded-sm bg-slate-400" /> Role-Masked
        </span>
      </div>
    </div>
  );
}
