"use client";

import dynamic from "next/dynamic";
import { useCallback, useEffect, useState } from "react";
import {
  CalendarRange,
  Eye,
  EyeOff,
  FileJson,
  Flame,
  Layers,
  Route,
  Sliders,
  Upload,
} from "lucide-react";
import AuthGuard from "@/components/AuthGuard";
import CadastralImporterModal from "@/components/CadastralImporterModal";
import CorridorPlannerPanel from "@/components/CorridorPlannerPanel";
import DrawMeasureTools, {
  polygonAreaHectares,
  polylineLengthKm,
} from "@/components/DrawMeasureTools";
import GeoJsonImportExportPanel from "@/components/GeoJsonImportExportPanel";
import HeatmapControls, { type OverlayMode } from "@/components/HeatmapControls";
import ParcelDossierDrawer from "@/components/ParcelDossierDrawer";
import ParcelSearchBar from "@/components/ParcelSearchBar";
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
type InspectorTab = "inspector" | "dossier";

const INDORE_BBOX = "75.75,22.58,75.95,22.80";

function MapWorkspace({ user }: { user: UserProfile }) {
  const [parcelsFc, setParcelsFc] = useState<ParcelFeatureCollection | null>(null);
  const [showPredefinedParcels, setShowPredefinedParcels] = useState(true);
  const [selectedParcel, setSelectedParcel] = useState<ParcelFeature | null>(null);
  const [selectedUlpins, setSelectedUlpins] = useState<string[]>([]);
  const [activeTool, setActiveTool] = useState<ActiveTool>("simulate");
  const [inspectorTab, setInspectorTab] = useState<InspectorTab>("inspector");
  const [overlayMode, setOverlayMode] = useState<OverlayMode>("none");
  const [showImporter, setShowImporter] = useState(false);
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

  const handleMapClick = (lngLat: [number, number]) => {
    if (drawMode === "none") return;
    setDraftPoints((prev) => {
      const next = [...prev, lngLat];
      if (drawMode === "rectangle" && next.length === 2) {
        const [a, b] = [next[0], next[1]];
        const rectPts: [number, number][] = [a, [b[0], a[1]], b, [a[0], b[1]]];
        setDrawnShapes((shapes) => [
          ...shapes,
          {
            id: `shape-${Date.now()}`,
            mode: "rectangle",
            coordinates: rectPts,
            lengthKm: polylineLengthKm(rectPts),
            areaHectares: polygonAreaHectares(rectPts),
          },
        ]);
        setDrawMode("none");
        return [];
      }
      return next;
    });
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

  const handleSearchSelect = (feature: ParcelFeature) => {
    setSelectedParcel(feature);
    setInspectorTab("dossier");
    const ulpin = feature.properties.ulpin;
    if (ulpin) {
      setSelectedUlpins([ulpin]);
      setParcelsFc((prev) => {
        if (!prev) return { type: "FeatureCollection", features: [feature] };
        const exists = prev.features.some((f) => f.properties.ulpin === ulpin);
        return exists ? prev : { ...prev, features: [...prev.features, feature] };
      });
    }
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
    overlayMode === "litigation_heatmap" || overlayMode === "dhi_heatmap"
      ? "dispute"
      : overlayMode === "diversion_heatmap"
      ? "diversion"
      : "land_use";

  const parcelCount = parcelsFc?.features.length ?? 0;
  const visibleData: ParcelFeatureCollection | null = showPredefinedParcels
    ? parcelsFc
    : { type: "FeatureCollection", features: [] };

  return (
    <div className="relative flex h-[calc(100vh-3.5rem)] w-full overflow-hidden bg-slate-50 dark:bg-slate-950">
      <aside className="z-20 flex w-80 shrink-0 flex-col border-r border-slate-200 bg-white dark:border-slate-800 dark:bg-slate-900">
        <div className="space-y-2.5 border-b border-slate-200 p-3 dark:border-slate-800">
          <div className="flex items-center justify-between gap-2">
            <h1 className="flex items-center gap-1.5 text-sm font-bold text-slate-900 dark:text-slate-100">
              <Layers className="h-4 w-4 text-blue-600 dark:text-blue-400" />
              Indore GIS Workspace
            </h1>
            <span className="rounded bg-slate-100 px-2 py-0.5 text-[11px] font-medium text-slate-600 dark:bg-slate-800 dark:text-slate-300">
              {loading ? "..." : `${parcelCount} parcels`}
            </span>
          </div>

          <div className="flex gap-1.5">
            <button
              type="button"
              onClick={() => setShowPredefinedParcels((v) => !v)}
              className="inline-flex flex-1 items-center justify-center gap-1 rounded-lg border border-slate-200 bg-slate-50 px-2 py-1.5 text-[11px] font-semibold text-slate-700 hover:bg-slate-100 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200"
            >
              {showPredefinedParcels ? (
                <>
                  <EyeOff className="h-3.5 w-3.5" /> Hide Demo Patches
                </>
              ) : (
                <>
                  <Eye className="h-3.5 w-3.5" /> Show Demo Patches
                </>
              )}
            </button>
            {user.role !== "PUBLIC" && (
              <button
                type="button"
                onClick={() => setShowImporter(true)}
                className="inline-flex items-center justify-center gap-1 rounded-lg border border-blue-200 bg-blue-50 px-2.5 py-1.5 text-[11px] font-semibold text-blue-700 hover:bg-blue-100 dark:border-blue-800 dark:bg-blue-950/60 dark:text-blue-300"
                title="Import Digitized Village Map"
              >
                <Upload className="h-3.5 w-3.5" /> Import
              </button>
            )}
          </div>

          <ParcelSearchBar onSelectParcel={handleSearchSelect} />

          {isDisputeMasked && (
            <p className="rounded bg-amber-50 px-2 py-1 text-[11px] text-amber-800 dark:bg-amber-950/60 dark:text-amber-300">
              Court case details: hidden for your role ({user.role}).
            </p>
          )}

          <div className="grid grid-cols-5 gap-1">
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

      <div className="relative flex-1">
        <div className="absolute left-3 top-3 z-20 flex max-w-xl flex-col gap-1.5">
          <DrawMeasureTools
            mode={drawMode}
            onModeChange={(next) => {
              setDrawMode(next);
              setDraftPoints([]);
            }}
            draftPoints={draftPoints}
            shapes={drawnShapes}
            onFinishShape={handleFinishShape}
            onClearAll={handleClearShapes}
          />
          {drawMode !== "none" && (
            <div className="w-fit rounded-lg border border-blue-200 bg-blue-50/95 px-2.5 py-1 text-[11px] font-medium text-blue-800 shadow-xs dark:border-blue-800 dark:bg-blue-950/90 dark:text-blue-200">
              Click on the map to place vertices ({draftPoints.length} placed)
              {drawMode === "rectangle"
                ? " — click 2 opposite corners"
                : " — click Finish when done"}
            </div>
          )}
        </div>

        <ParcelMap
          data={visibleData}
          colorMetric={colorMetric}
          selectedUlpins={selectedUlpins}
          onToggleSelect={handleToggleSelect}
          onInspect={(feature: ParcelFeature) => setSelectedParcel(feature)}
          drawMode={drawMode}
          draftPoints={draftPoints}
          drawnShapes={drawnShapes}
          onMapClick={handleMapClick}
          focusFeature={selectedParcel}
        />
      </div>

      {selectedParcel && (
        <div className="z-20 flex w-96 shrink-0 flex-col border-l border-slate-200 bg-white dark:border-slate-800 dark:bg-slate-900">
          <div className="grid grid-cols-2 border-b border-slate-200 p-1.5 text-xs dark:border-slate-800">
            <button
              type="button"
              onClick={() => setInspectorTab("inspector")}
              className={`rounded-md py-1.5 font-semibold ${
                inspectorTab === "inspector"
                  ? "bg-blue-600 text-white"
                  : "text-slate-600 hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-slate-800"
              }`}
            >
              Inspector
            </button>
            <button
              type="button"
              onClick={() => setInspectorTab("dossier")}
              className={`rounded-md py-1.5 font-semibold ${
                inspectorTab === "dossier"
                  ? "bg-blue-600 text-white"
                  : "text-slate-600 hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-slate-800"
              }`}
            >
              Dossier &amp; Evidence
            </button>
          </div>

          <div className="min-h-0 flex-1 overflow-hidden">
            {inspectorTab === "inspector" ? (
              <ParcelSidePanel
                feature={selectedParcel}
                selected={selectedUlpins.includes(selectedParcel.properties.ulpin)}
                onToggleSelect={handleToggleSelect}
                onClose={() => setSelectedParcel(null)}
              />
            ) : (
              <ParcelDossierDrawer
                ulpin={selectedParcel.properties.ulpin}
                onClose={() => setSelectedParcel(null)}
              />
            )}
          </div>
        </div>
      )}

      {showImporter && (
        <CadastralImporterModal
          onClose={() => setShowImporter(false)}
          onImported={loadParcels}
        />
      )}
    </div>
  );
}

export default function MapPage() {
  return <AuthGuard>{(user) => <MapWorkspace user={user} />}</AuthGuard>;
}
