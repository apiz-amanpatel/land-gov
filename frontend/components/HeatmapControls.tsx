"use client";

import { useState } from "react";
import { Flame, Grid3X3, Layers } from "lucide-react";

export type OverlayMode =
  | "none"
  | "litigation_heatmap"
  | "dhi_heatmap"
  | "diversion_heatmap"
  | "cluster";

export type HeatmapMode = OverlayMode;

export default function HeatmapControls({
  mode,
  canSeeLitigation = true,
  onChange,
}: {
  mode?: OverlayMode;
  canSeeLitigation?: boolean;
  onChange?: (next: OverlayMode) => void;
}) {
  const [internalMode, setInternalMode] = useState<OverlayMode>(mode ?? "none");
  const activeMode = mode ?? internalMode;

  const handleSelect = (next: OverlayMode) => {
    setInternalMode(next);
    if (typeof onChange === "function") {
      onChange(next);
    }
  };

  return (
    <div className="space-y-3 text-xs">
      <div>
        <h3 className="flex items-center gap-1.5 font-bold text-slate-900 dark:text-slate-100">
          <Flame className="h-4 w-4 text-amber-500" />
          Spatial Heatmap &amp; Clustering
        </h3>
        <p className="mt-1 text-[11px] text-slate-500 dark:text-slate-400">
          Switch between standard parcel polygons, risk heatmaps, and cluster density views across Indore District.
        </p>
      </div>

      <div className="flex flex-wrap gap-2">
        <button
          type="button"
          onClick={() => handleSelect("none")}
          className={`inline-flex items-center gap-1 rounded-lg border px-2.5 py-1.5 font-medium transition ${
            activeMode === "none"
              ? "border-blue-600 bg-blue-600 text-white"
              : "border-slate-200 bg-white text-slate-700 hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200"
          }`}
        >
          <Layers className="h-3.5 w-3.5" />
          Parcels Only
        </button>

        {canSeeLitigation && (
          <button
            type="button"
            onClick={() => handleSelect("litigation_heatmap")}
            className={`rounded-lg border px-2.5 py-1.5 font-medium transition ${
              activeMode === "litigation_heatmap" || activeMode === "dhi_heatmap"
                ? "border-rose-600 bg-rose-600 text-white"
                : "border-slate-200 bg-white text-slate-700 hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200"
            }`}
          >
            DHI / Litigation Risk
          </button>
        )}

        <button
          type="button"
          onClick={() => handleSelect("diversion_heatmap")}
          className={`rounded-lg border px-2.5 py-1.5 font-medium transition ${
            activeMode === "diversion_heatmap"
              ? "border-amber-600 bg-amber-600 text-white"
              : "border-slate-200 bg-white text-slate-700 hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200"
          }`}
        >
          Diversion Pressure
        </button>

        <button
          type="button"
          onClick={() => handleSelect("cluster")}
          className={`inline-flex items-center gap-1 rounded-lg border px-2.5 py-1.5 font-medium transition ${
            activeMode === "cluster"
              ? "border-indigo-600 bg-indigo-600 text-white"
              : "border-slate-200 bg-white text-slate-700 hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200"
          }`}
        >
          <Grid3X3 className="h-3.5 w-3.5" />
          Cluster Density
        </button>
      </div>

      <div className="rounded-lg border border-slate-200 bg-slate-50 p-2.5 text-[11px] text-slate-600 dark:border-slate-800 dark:bg-slate-950 dark:text-slate-300">
        <strong>Active Overlay:</strong>{" "}
        {activeMode === "none" && "Standard cadastral parcel boundaries (click parcels to inspect or select)."}
        {(activeMode === "litigation_heatmap" || activeMode === "dhi_heatmap") &&
          "Dispute Hazard Index (Eq. 3.2) hotspot weighting."}
        {activeMode === "diversion_heatmap" &&
          "Agricultural Diversion Probability (Eq. 3.1) peri-urban pressure gradient."}
        {activeMode === "cluster" &&
          "Parcel cluster aggregation by Indore village corridor density."}
      </div>
    </div>
  );
}
