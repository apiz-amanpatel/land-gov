"use client";

import { useMemo } from "react";
import DeckGL from "@deck.gl/react";
import { GeoJsonLayer } from "@deck.gl/layers";
import Map from "react-map-gl/mapbox";
import "mapbox-gl/dist/mapbox-gl.css";
import type { ParcelFeature, ParcelFeatureCollection } from "@/lib/types";

interface ParcelMapProps {
  data: ParcelFeatureCollection | null;
  selectedUlpins: string[];
  onToggleSelect: (ulpin: string) => void;
}

const INITIAL_VIEW_STATE = {
  longitude: 75.802,
  latitude: 22.6405,
  zoom: 16,
  pitch: 0,
  bearing: 0,
};

export default function ParcelMap({
  data,
  selectedUlpins,
  onToggleSelect,
}: ParcelMapProps) {
  const mapboxToken = process.env.NEXT_PUBLIC_MAPBOX_TOKEN || "";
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
            return isSelected ? [100, 116, 139, 210] : [148, 163, 184, 150];
          }
          if (props.dispute_flag) {
            return isSelected ? [220, 38, 38, 220] : [239, 68, 68, 160];
          }
          return isSelected ? [22, 163, 74, 220] : [34, 197, 94, 150];
        },
        getLineColor: (feature) => {
          const props = feature.properties as ParcelFeature["properties"];
          return selectedSet.has(props.ulpin) ? [30, 64, 175, 255] : [30, 41, 59, 200];
        },
        onClick: (info) => {
          const obj = info.object as ParcelFeature | undefined;
          if (obj?.properties?.ulpin) {
            onToggleSelect(obj.properties.ulpin);
          }
        },
        updateTriggers: {
          getFillColor: [selectedUlpins.join(",")],
          getLineColor: [selectedUlpins.join(",")],
        },
      }),
    ];
  }, [data, selectedSet, selectedUlpins, onToggleSelect]);

  return (
    <div className="relative h-[520px] w-full overflow-hidden rounded-lg border border-slate-200 bg-slate-100">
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
          return `${p.label ? `Parcel ${p.label} — ` : ""}${p.ulpin}
${p.village} (${p.area_hectares} ha)
${disputeLine}`;
        }}
      >
        {mapboxToken ? (
          <Map
            mapboxAccessToken={mapboxToken}
            mapStyle="mapbox://styles/mapbox/light-v11"
          />
        ) : null}
      </DeckGL>

      {!mapboxToken && (
        <div className="pointer-events-none absolute left-3 top-3 rounded bg-white/90 px-2.5 py-1 text-xs text-slate-600 shadow">
          Basemap disabled (NEXT_PUBLIC_MAPBOX_TOKEN not set) — showing Deck.gl parcels on plain canvas
        </div>
      )}
    </div>
  );
}
