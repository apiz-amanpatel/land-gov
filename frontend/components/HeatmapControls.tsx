"use client";

import { Flame, Layers } from "lucide-react";

export type OverlayMode = "none" | "litigation_heatmap" | "diversion_heatmap" | "cluster";

interface HeatmapControlsProps {
  mode: OverlayMode;
  canSeeLitigation: boolean;
  onChange: (mode: OverlayMode) => void;
}

export default function HeatmapControls({
  mode,
  canSeeLitigation,
  onChange,
}: HeatmapControlsProps) {
  return (
    <div className="rounded-xl border border-slate-200 bg-white p-3.5 shadow-xs dark:border-slate-800 dark:bg-slate-900">
      <div className="flex items-center gap-1.5 text-xs font-semibold">
        <Flame className="h-4 w-4 text-orange-500" /> Heatmaps &amp; Clustering
      </div>
      <div className="mt-2.5 flex flex-wrap gap-1.5 text-xs">
        <button
          type="button"
          onClick={() => onChange("none")}
          className={`rounded-lg border px-2.5 py-1 font-medium ${
            mode === "none"
              ? "border-blue-600 bg-blue-600 text-white"
              : "border-slate-300 dark:border-slate-700"
          }`}
        >
          Polygons
        </button>
        {canSeeLitigation && (
          <button
            type="button"
            onClick={() => onChange("litigation_heatmap")}
            className={`rounded-lg border px-2.5 py-1 font-medium ${
              mode === "litigation_heatmap"
                ? "border-orange-600 bg-orange-600 text-white"
                : "border-slate-300 dark:border-slate-700"
            }`}
          >
            Litigation Heatmap
          </button>
        )}
        <button
          type="button"
          onClick={() => onChange("diversion_heatmap")}
          className={`rounded-lg border px-2.5 py-1 font-medium ${
            mode === "diversion_heatmap"
              ? "border-amber-600 bg-amber-600 text-white"
              : "border-slate-300 dark:border-slate-700"
          }`}
        >
          Diversion Heatmap
        </button>
        <button
          type="button"
          onClick={() => onChange("cluster")}
          className={`inline-flex items-center gap-1 rounded-lg border px-2.5 py-1 font-medium ${
            mode === "cluster"
              ? "border-indigo-600 bg-indigo-600 text-white"
              : "border-slate-300 dark:border-slate-700"
          }`}
        >
          <Layers className="h-3 w-3" /> Cluster
        </button>
      </div>
    </div>
  );
}
