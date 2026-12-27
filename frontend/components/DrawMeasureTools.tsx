"use client";

import { Pentagon, Square, Minus, Ruler, Trash2, Check } from "lucide-react";
import type { DrawMode, DrawnShape } from "@/lib/types";

interface DrawMeasureToolsProps {
  mode: DrawMode;
  onModeChange: (mode: DrawMode) => void;
  draftPoints: [number, number][];
  shapes: DrawnShape[];
  onFinishShape: () => void;
  onClearAll: () => void;
}

export function haversineKm(a: [number, number], b: [number, number]): number {
  const R = 6371.0088;
  const toRad = (d: number) => (d * Math.PI) / 180;
  const dLat = toRad(b[1] - a[1]);
  const dLon = toRad(b[0] - a[0]);
  const lat1 = toRad(a[1]);
  const lat2 = toRad(b[1]);
  const h =
    Math.sin(dLat / 2) ** 2 +
    Math.cos(lat1) * Math.cos(lat2) * Math.sin(dLon / 2) ** 2;
  return 2 * R * Math.asin(Math.sqrt(h));
}

export function polylineLengthKm(pts: [number, number][]): number {
  let total = 0;
  for (let i = 1; i < pts.length; i++) {
    total += haversineKm(pts[i - 1], pts[i]);
  }
  return Number(total.toFixed(3));
}

export function polygonAreaHectares(pts: [number, number][]): number {
  if (pts.length < 3) return 0;
  const ring = [...pts, pts[0]];
  const R = 6378137;
  const toRad = (d: number) => (d * Math.PI) / 180;
  let area = 0;
  for (let i = 0; i < ring.length - 1; i++) {
    const [lon1, lat1] = ring[i];
    const [lon2, lat2] = ring[i + 1];
    area += toRad(lon2 - lon1) * (2 + Math.sin(toRad(lat1)) + Math.sin(toRad(lat2)));
  }
  const sqMeters = Math.abs((area * R * R) / 2);
  return Number((sqMeters / 10000).toFixed(3));
}

export default function DrawMeasureTools({
  mode,
  onModeChange,
  draftPoints,
  shapes,
  onFinishShape,
  onClearAll,
}: DrawMeasureToolsProps) {
  const tools: { id: Exclude<DrawMode, "none">; label: string; icon: typeof Pentagon }[] = [
    { id: "polygon", label: "Polygon", icon: Pentagon },
    { id: "rectangle", label: "Rectangle", icon: Square },
    { id: "line", label: "Line", icon: Minus },
    { id: "measure", label: "Measure", icon: Ruler },
  ];

  const liveLength = draftPoints.length >= 2 ? polylineLengthKm(draftPoints) : 0;
  const liveArea = draftPoints.length >= 3 ? polygonAreaHectares(draftPoints) : 0;

  return (
    <div className="rounded-xl border border-slate-200 bg-white/95 p-2.5 shadow-md backdrop-blur-xs dark:border-slate-700 dark:bg-slate-900/95">
      <div className="flex flex-wrap items-center gap-1.5">
        {tools.map((t) => {
          const Icon = t.icon;
          const active = mode === t.id;
          return (
            <button
              key={t.id}
              type="button"
              onClick={() => onModeChange(active ? "none" : t.id)}
              className={`inline-flex items-center gap-1 rounded-lg px-2.5 py-1.5 text-xs font-medium transition-colors ${
                active
                  ? "bg-blue-600 text-white"
                  : "bg-slate-100 text-slate-700 hover:bg-slate-200 dark:bg-slate-800 dark:text-slate-200 dark:hover:bg-slate-700"
              }`}
            >
              <Icon className="h-3.5 w-3.5" />
              {t.label}
            </button>
          );
        })}

        {mode !== "none" && draftPoints.length >= 2 && (
          <button
            type="button"
            onClick={onFinishShape}
            className="inline-flex items-center gap-1 rounded-lg bg-emerald-600 px-2.5 py-1.5 text-xs font-medium text-white hover:bg-emerald-700"
          >
            <Check className="h-3.5 w-3.5" /> Finish ({draftPoints.length} pts)
          </button>
        )}

        {(draftPoints.length > 0 || shapes.length > 0) && (
          <button
            type="button"
            onClick={onClearAll}
            className="inline-flex items-center gap-1 rounded-lg border border-slate-300 px-2 py-1.5 text-xs font-medium text-slate-600 hover:bg-slate-100 dark:border-slate-700 dark:text-slate-300 dark:hover:bg-slate-800"
          >
            <Trash2 className="h-3.5 w-3.5" /> Clear
          </button>
        )}
      </div>

      {mode !== "none" && (
        <div className="mt-2 flex flex-wrap items-center gap-3 text-[11px] text-slate-600 dark:text-slate-300">
          <span>
            Click map to add vertices ({mode === "rectangle" ? "2 corners" : "multi-point"}).
          </span>
          {liveLength > 0 && (
            <span className="font-semibold text-blue-600 dark:text-blue-400">
              Length: {liveLength} km
            </span>
          )}
          {liveArea > 0 && (mode === "polygon" || mode === "rectangle" || mode === "measure") && (
            <span className="font-semibold text-emerald-600 dark:text-emerald-400">
              Area: {liveArea} ha
            </span>
          )}
        </div>
      )}

      {shapes.length > 0 && (
        <div className="mt-2 border-t border-slate-200 pt-1.5 text-[11px] text-slate-600 dark:border-slate-700 dark:text-slate-300">
          {shapes.length} drawn shape{shapes.length > 1 ? "s" : ""} • Last:{" "}
          {shapes[shapes.length - 1].lengthKm ? `${shapes[shapes.length - 1].lengthKm} km` : ""}
          {shapes[shapes.length - 1].areaHectares
            ? ` / ${shapes[shapes.length - 1].areaHectares} ha`
            : ""}
        </div>
      )}
    </div>
  );
}
