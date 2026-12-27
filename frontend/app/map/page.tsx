"use client";

import dynamic from "next/dynamic";
import { useCallback, useEffect, useState } from "react";
import { Layers, Route, Flame, CalendarRange, FileJson, Sliders } from "lucide-react";
import AuthGuard from "@/components/AuthGuard";
import CorridorPlannerPanel from "@/components/CorridorPlannerPanel";
import DrawMeasureTools, {
  polygonAreaHectares,
  polylineLengthKm,
} from "@/components/DrawMeasureTools";
import GeoJsonImportExportPanel from "@/components/GeoJsonImportExportPanel";
import HeatmapControls, { type OverlayMode } from "@/components/HeatmapControls";
import ParcelSidePanel from "@/components/ParcelSidePanel";
import SimulationPanel from "@/components/SimulationPanel";
import TemporalSwipePanel from "@/components/TemporalSwipePanel";
import { apiFetch, ApiError } from "@/lib/api";
import type {
  ColorMetric,
  DrawMode,
  DrawnShape,
  ParcelFeature,
  ParcelFeatureCollection,
  UserProfile,
} from "@/lib/types";

const ParcelMap = dynamic(() => import("@/components/ParcelMap"), {
  ssr: false,
  loading: () => (
    <div className="flex h-full w-full items-center justify-center bg-slate-100 text-sm text-slate-500 dark:bg-slate-950 dark:text-slate-400">
      Loading Indore District GIS Map...
    </div>
  ),
});

type ActiveTool = "simulate" | "corridor" | "heatmap" | "temporal" | "geojson";

const INDORE_BBOX = "75.75,22.58,75.95,22.80";

function MapWorkspace({ user }: { user: UserProfile }) {
  const [parcelsFc, setParcelsFc] = useState<ParcelFeatureCollection | null>(null);
  const [selectedParcel, setSelectedParcel] = useState<ParcelFeature | null>(null);
  const [selectedUlpins, setSelectedUlpins] = useState<string[]>([]);
  const [activeTool, setActiveTool] = useState<ActiveTool>("simulate");
  const [overlayMode, setOverlayMode] = useState<OverlayMode>("none");
  const [drawMode, setDrawMode] = useState<DrawMode>("none");
  const [draftPoints, setDraftPoints] = useState<[number, number][]>([]);
  const [drawnShapes, setDrawnShapes] = useState<DrawnShape[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadParcels = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const fc = await apiFetch<ParcelFeatureCollection>(
        `/api/v1/parcels?bbox=${INDORE_BBOX}&limit=500`
      );
      setParcelsFc(fc);
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : "Failed to load parcels");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadParcels();
  }, [loadParcels]);

  const handleToggleSelect = (ulpin: string) => {
    setSelectedUlpins((prev) =>
      prev.includes(ulpin) ? prev.filter((u) => u !== ulpin) : [...prev, ulpin]
    );
  };

  const handleFinishShape = () => {
    if (drawMode === "none" || draftPoints.length < 2) return;
    let pts = draftPoints;
    if (drawMode === "rectangle" && draftPoints.length >= 2) {
      const [a, b] = [draftPoints[0], draftPoints[1]];
      pts = [a, [b[0], a[1]], b, [a[0], b[1]]];
    }
    const shape: DrawnShape = {
      id: `shape-${Date.now()}`,
      mode: drawMode,
      coordinates: pts,
      lengthKm: polylineLengthKm(pts),
      areaHectares:
        drawMode === "polygon" || drawMode === "rectangle" || drawMode === "measure"
          ? polygonAreaHectares(pts)
          : undefined,
    };
    setDrawnShapes((prev) => [...prev, shape]);
    setDraftPoints([]);
    setDrawMode("none");
  };

  const handleClearShapes = () => {
    setDraftPoints([]);
    setDrawnShapes([]);
    setDrawMode("none");
  };

  const toolButtons: { id: ActiveTool; label: string; icon: typeof Sliders }[] = [
    { id: "simulate", label: "Simulate", icon: Sliders },
    { id: "corridor", label: "Corridor", icon: Route },
    { id: "heatmap", label: "Heatmap", icon: Flame },
    { id: "temporal", label: "Time/Swipe", icon: CalendarRange },
    { id: "geojson", label: "GeoJSON", icon: FileJson },
  ];

  const isDisputeMasked = user.role === "PUBLIC" || user.role === "INDUSTRY_EXPERT";
  const colorMetric: ColorMetric =
    overlayMode === "litigation_heatmap"
      ? "dispute"
      : overlayMode === "diversion_heatmap"
      ? "diversion"
      : "land_use";

  const parcelCount = parcelsFc?.features.length ?? 0;

  return (
    <div className="relative flex h-[calc(100vh-3.5rem)] w-full overflow-hidden bg-slate-50 dark:bg-slate-950">
      {/* Left Docked Tool Rail */}
      <aside className="z-20 flex w-80 shrink-0 flex-col border-r border-slate-200 bg-white dark:border-slate-800 dark:bg-slate-900">
        <div className="border-b border-slate-200 p-3 dark:border-slate-800">
          <div className="flex items-center justify-between">
            <h1 className="flex items-center gap-1.5 text-sm font-bold text-slate-900 dark:text-slate-100">
              <Layers className="h-4 w-4 text-blue-600 dark:text-blue-400" />
              Indore GIS Workspace
            </h1>
            <span className="rounded bg-slate-100 px-2 py-0.5 text-[11px] font-medium text-slate-600 dark:bg-slate-800 dark:text-slate-300">
              {loading ? "..." : `${parcelCount} parcels`}
            </span>
          </div>
          {isDisputeMasked && (
            <p className="mt-1.5 rounded bg-amber-50 px-2 py-1 text-[11px] text-amber-800 dark:bg-amber-950/60 dark:text-amber-300">
              Court case details: hidden for your role ({user.role}).
            </p>
          )}
          <div className="mt-2.5 grid grid-cols-5 gap-1">
            {toolButtons.map((t) => {
              const Icon = t.icon;
              const active = activeTool === t.id;
              return (
                <button
                  key={t.id}
                  type="button"
                  onClick={() => setActiveTool(t.id)}
                  className={`flex flex-col items-center gap-0.5 rounded-lg py-1.5 text-[10px] font-medium transition ${
                    active
                      ? "bg-blue-600 text-white"
                      : "bg-slate-100 text-slate-700 hover:bg-slate-200 dark:bg-slate-800 dark:text-slate-300 dark:hover:bg-slate-700"
                  }`}
                >
                  <Icon className="h-3.5 w-3.5" />
                  {t.label}
                </button>
              );
            })}
          </div>
        </div>

        <div className="flex-1 overflow-y-auto p-3">
          {error && (
            <div className="mb-3 rounded-lg border border-red-300 bg-red-50 p-2 text-xs text-red-700 dark:border-red-800 dark:bg-red-950/50 dark:text-red-300">
              {error}
            </div>
          )}

          {activeTool === "simulate" && (
            <div className="space-y-2">
              <SimulationPanel selectedUlpins={selectedUlpins} />
              {selectedUlpins.length > 0 && (
                <button
                  type="button"
                  onClick={() => setSelectedUlpins([])}
                  className="w-full rounded-lg border border-slate-300 px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50 dark:border-slate-700 dark:text-slate-300 dark:hover:bg-slate-800"
                >
                  Clear selection ({selectedUlpins.length})
                </button>
              )}
            </div>
          )}
          {activeTool === "corridor" && <CorridorPlannerPanel />}
          {activeTool === "heatmap" && (
            <HeatmapControls
              mode={overlayMode}
              canSeeLitigation={!isDisputeMasked}
              onChange={setOverlayMode}
            />
          )}
          {activeTool === "temporal" && <TemporalSwipePanel />}
          {activeTool === "geojson" && (
            <GeoJsonImportExportPanel
              selectedUlpins={selectedUlpins}
              onPreviewGeoJson={() => {
                loadParcels();
              }}
            />
          )}
        </div>
      </aside>

      {/* Center Map Canvas */}
      <div className="relative flex-1">
        <div className="absolute left-3 top-3 z-20 max-w-xl">
          <DrawMeasureTools
            mode={drawMode}
            onModeChange={setDrawMode}
            draftPoints={draftPoints}
            shapes={drawnShapes}
            onFinishShape={handleFinishShape}
            onClearAll={handleClearShapes}
          />
        </div>

        <ParcelMap
          data={parcelsFc}
          colorMetric={colorMetric}
          selectedUlpins={selectedUlpins}
          onToggleSelect={handleToggleSelect}
          onInspect={(feature: ParcelFeature) => setSelectedParcel(feature)}
        />
      </div>

      {/* Right Parcel Side Panel */}
      {selectedParcel && (
        <div className="z-20 w-96 shrink-0 border-l border-slate-200 bg-white dark:border-slate-800 dark:bg-slate-900">
          <ParcelSidePanel
            feature={selectedParcel}
            selected={selectedUlpins.includes(selectedParcel.properties.ulpin)}
            onToggleSelect={handleToggleSelect}
            onClose={() => setSelectedParcel(null)}
          />
        </div>
      )}
    </div>
  );
}

export default function MapPage() {
  return <AuthGuard>{(user) => <MapWorkspace user={user} />}</AuthGuard>;
}
